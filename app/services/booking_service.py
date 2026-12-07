from datetime import datetime, timezone

from app.extensions import db
from app.models import Booking, ClassSession, Trainer, TrainerBooking, User


class BookingError(Exception):
    """Domain exception for booking rules."""


def book_class_session(user: User, session_id: int) -> Booking:
    """
    Atomically reserve a spot in a ClassSession using SELECT ... FOR UPDATE
    to prevent overbooking under concurrent requests.
    """
    if not user.has_active_membership:
        raise BookingError("Active membership required to book classes. Please pay at the front desk to activate.")

    session = (
        db.session.query(ClassSession)
        .filter(ClassSession.id == session_id)
        .with_for_update()
        .one_or_none()
    )
    if not session or session.is_cancelled:
        raise BookingError("This class session is no longer available.")

    existing = (
        db.session.query(Booking)
        .filter(
            Booking.user_id == user.id,
            Booking.session_id == session.id,
            Booking.status.in_(["confirmed", "waitlisted"]),
        )
        .first()
    )
    if existing:
        raise BookingError("You already have a reservation or waitlist spot for this session.")

    confirmed_count = (
        db.session.query(Booking)
        .filter(Booking.session_id == session.id, Booking.status == "confirmed")
        .count()
    )

    if confirmed_count < session.capacity:
        booking = Booking(
            user_id=user.id,
            session_id=session.id,
            status="confirmed",
            waitlist_position=None,
        )
    else:
        max_pos = (
            db.session.query(db.func.max(Booking.waitlist_position))
            .filter(Booking.session_id == session.id, Booking.status == "waitlisted")
            .scalar()
        ) or 0
        booking = Booking(
            user_id=user.id,
            session_id=session.id,
            status="waitlisted",
            waitlist_position=max_pos + 1,
        )

    db.session.add(booking)
    db.session.commit()
    return booking


def cancel_class_booking(user: User, booking_id: int) -> tuple[Booking, Booking | None]:
    """
    Cancel a member's class booking and automatically promote the next waitlisted
    member inside the same row-locked transaction.
    """
    booking = db.session.get(Booking, booking_id)
    if not booking or booking.user_id != user.id:
        raise BookingError("Booking not found.")
    if booking.status == "cancelled":
        raise BookingError("Booking is already cancelled.")

    # Lock parent ClassSession row before mutating confirmed/waitlist slots
    session = (
        db.session.query(ClassSession)
        .filter(ClassSession.id == booking.session_id)
        .with_for_update()
        .one()
    )

    was_confirmed = booking.status == "confirmed"
    booking.status = "cancelled"
    booking.waitlist_position = None

    promoted: Booking | None = None
    if was_confirmed:
        confirmed_count = (
            db.session.query(Booking)
            .filter(
                Booking.session_id == session.id,
                Booking.status == "confirmed",
                Booking.id != booking.id,
            )
            .count()
        )
        if confirmed_count < session.capacity:
            promoted = (
                db.session.query(Booking)
                .filter(Booking.session_id == session.id, Booking.status == "waitlisted")
                .order_by(Booking.waitlist_position.asc(), Booking.created_at.asc())
                .with_for_update()
                .first()
            )
            if promoted:
                promoted.status = "confirmed"
                promoted.waitlist_position = None

    # Re-sequence remaining waitlisted positions cleanly
    remaining_waitlist = (
        db.session.query(Booking)
        .filter(Booking.session_id == session.id, Booking.status == "waitlisted")
        .order_by(Booking.waitlist_position.asc(), Booking.created_at.asc())
        .all()
    )
    for idx, wb in enumerate(remaining_waitlist, start=1):
        wb.waitlist_position = idx

    db.session.commit()
    return booking, promoted


def reschedule_class_booking(user: User, booking_id: int, new_session_id: int) -> Booking:
    """Cancel an existing booking (promoting any waitlisted member) and book a new session."""
    if not user.has_active_membership:
        raise BookingError("Active membership required to reschedule classes.")
    existing = db.session.get(Booking, booking_id)
    if not existing or existing.user_id != user.id:
        raise BookingError("Original booking not found.")
    if existing.session_id == new_session_id:
        raise BookingError("Please select a different session to reschedule to.")

    cancel_class_booking(user, booking_id)
    return book_class_session(user, new_session_id)


def book_trainer_session(user: User, trainer_id: int, session_at: datetime, goal_notes: str = "") -> TrainerBooking:
    """Book a 1-on-1 personal trainer session for an active member."""
    if not user.has_active_membership:
        raise BookingError("Active membership required to book 1-on-1 trainer sessions.")

    trainer = db.session.get(Trainer, trainer_id)
    if not trainer or not trainer.is_active:
        raise BookingError("Selected trainer is unavailable.")

    if session_at.tzinfo is None:
        session_at = session_at.replace(tzinfo=timezone.utc)

    conflict = (
        db.session.query(TrainerBooking)
        .filter(
            TrainerBooking.trainer_id == trainer_id,
            TrainerBooking.session_at == session_at,
            TrainerBooking.status == "confirmed",
        )
        .first()
    )
    if conflict:
        raise BookingError("Trainer is already booked at that time. Please pick another slot.")

    tb = TrainerBooking(
        user_id=user.id,
        trainer_id=trainer_id,
        session_at=session_at,
        goal_notes=goal_notes[:255] if goal_notes else None,
        status="confirmed",
    )
    db.session.add(tb)
    db.session.commit()
    return tb
