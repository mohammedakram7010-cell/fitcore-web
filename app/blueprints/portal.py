from datetime import date, datetime, timezone
from html import escape

from flask import Blueprint, Response, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import (
    Booking,
    ClassSession,
    DietPlan,
    Payment,
    Trainer,
    TrainerBooking,
    WorkoutLog,
)
from app.services.booking_service import (
    BookingError,
    book_class_session,
    book_trainer_session,
    cancel_class_booking,
    reschedule_class_booking,
)
from app.services.email_service import send_email
from app.services.pdf_service import generate_payment_receipt_pdf
from app.services.qr_service import generate_qr_png

portal_bp = Blueprint("portal", __name__, url_prefix="/portal")


@portal_bp.get("/")
@login_required
def dashboard():
    sub = current_user.latest_subscription
    payments = current_user.payments
    attendances = current_user.attendances[:10]
    upcoming_bookings = (
        Booking.query.options(
            joinedload(Booking.session).joinedload(ClassSession.gym_class),
            joinedload(Booking.session).joinedload(ClassSession.trainer),
        )
        .filter(
            Booking.user_id == current_user.id,
            Booking.status.in_(["confirmed", "waitlisted"]),
        )
        .order_by(Booking.created_at.desc())
        .all()
    )
    trainer_bookings = (
        TrainerBooking.query.options(joinedload(TrainerBooking.trainer))
        .filter(
            TrainerBooking.user_id == current_user.id,
            TrainerBooking.status == "confirmed",
        )
        .order_by(TrainerBooking.session_at.asc())
        .all()
    )

    return render_template(
        "portal/dashboard.html",
        subscription=sub,
        payments=payments,
        attendances=attendances,
        upcoming_bookings=upcoming_bookings,
        trainer_bookings=trainer_bookings,
    )


@portal_bp.get("/qr-pass.png")
@login_required
def qr_pass():
    png_bytes = generate_qr_png(current_user.qr_token)
    return Response(png_bytes, mimetype="image/png")


@portal_bp.post("/request-renewal")
@login_required
def request_renewal():
    sub = current_user.latest_subscription
    if not sub:
        flash("No membership plan found. Visit the front desk to enroll.", "warning")
        return redirect(url_for("portal.dashboard"))

    sub.renewal_requested = True
    sub.renewal_requested_at = datetime.now(timezone.utc)
    db.session.commit()

    admin_email = current_app.config.get("ADMIN_ALERT_EMAIL", "admin@fitcore.local")
    send_email(
        recipient_email=admin_email,
        subject=f"FITCORE Renewal Request: {current_user.full_name}",
        html_body=(
            f"<h3>Member Renewal Request</h3>"
            f"<p><strong>Member:</strong> {escape(current_user.full_name)} ({escape(current_user.email)})<br>"
            f"<strong>Current Plan:</strong> {escape(sub.plan.name)}<br>"
            f"<strong>Current Expiry:</strong> {sub.end_date.strftime('%d %b %Y')}</p>"
            f"<p>Record payment at the front desk in Admin &rarr; Record Payment to extend.</p>"
        ),
        text_body=(
            f"Renewal Request from {current_user.full_name} ({current_user.email})\n"
            f"Plan: {sub.plan.name} | Expiry: {sub.end_date}"
        ),
        reminder_type="renewal_request",
        user_id=current_user.id,
        subscription_id=sub.id,
    )

    flash("Renewal request sent to the FITCORE front desk! Pay at the desk on your next visit to activate.", "success")
    return redirect(url_for("portal.dashboard"))


@portal_bp.get("/receipt/<int:payment_id>.pdf")
@login_required
def download_receipt(payment_id: int):
    payment = db.session.get(Payment, payment_id)
    if not payment:
        abort(404)
    if payment.user_id != current_user.id and not current_user.has_role("admin", "staff"):
        abort(403)

    pdf_bytes = generate_payment_receipt_pdf(payment)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{payment.receipt_number}.pdf"'},
    )


@portal_bp.get("/bookings")
@login_required
def bookings():
    now = datetime.now(timezone.utc)
    sessions = (
        ClassSession.query.options(
            joinedload(ClassSession.gym_class),
            joinedload(ClassSession.trainer),
            joinedload(ClassSession.bookings),
        )
        .filter(ClassSession.is_cancelled.is_(False), ClassSession.start_time >= now)
        .order_by(ClassSession.start_time.asc())
        .all()
    )
    my_bookings = (
        Booking.query.options(
            joinedload(Booking.session).joinedload(ClassSession.gym_class),
            joinedload(Booking.session).joinedload(ClassSession.trainer),
        )
        .filter(Booking.user_id == current_user.id)
        .order_by(Booking.created_at.desc())
        .all()
    )
    trainers = Trainer.query.filter_by(is_active=True).order_by(Trainer.name.asc()).all()
    my_trainer_bookings = (
        TrainerBooking.query.options(joinedload(TrainerBooking.trainer))
        .filter(TrainerBooking.user_id == current_user.id)
        .order_by(TrainerBooking.session_at.desc())
        .all()
    )
    return render_template(
        "portal/bookings.html",
        sessions=sessions,
        my_bookings=my_bookings,
        trainers=trainers,
        my_trainer_bookings=my_trainer_bookings,
    )


@portal_bp.post("/book/<int:session_id>")
@login_required
def book_class(session_id: int):
    try:
        booking = book_class_session(current_user, session_id)
        if booking.status == "confirmed":
            flash("Spot reserved! See you on the floor.", "success")
        else:
            flash(f"Session full — you are #{booking.waitlist_position} on the waitlist.", "warning")
    except BookingError as exc:
        flash(str(exc), "error")
    return redirect(request.referrer or url_for("portal.bookings"))


@portal_bp.post("/cancel-booking/<int:booking_id>")
@login_required
def cancel_booking(booking_id: int):
    try:
        _, promoted = cancel_class_booking(current_user, booking_id)
        if promoted:
            flash("Booking cancelled. The next member on the waitlist was automatically promoted.", "success")
        else:
            flash("Booking cancelled.", "success")
    except BookingError as exc:
        flash(str(exc), "error")
    return redirect(request.referrer or url_for("portal.bookings"))


@portal_bp.post("/reschedule-booking/<int:booking_id>")
@login_required
def reschedule_booking(booking_id: int):
    new_session_id = request.form.get("new_session_id", type=int)
    if not new_session_id:
        flash("Please choose a target session.", "error")
        return redirect(url_for("portal.bookings"))

    try:
        booking = reschedule_class_booking(current_user, booking_id, new_session_id)
        if booking.status == "confirmed":
            flash("Class rescheduled and confirmed!", "success")
        else:
            flash(f"Rescheduled to waitlist (#{booking.waitlist_position}).", "warning")
    except BookingError as exc:
        flash(str(exc), "error")
    return redirect(url_for("portal.bookings"))


@portal_bp.route("/trainer-book/<int:trainer_id>", methods=["GET", "POST"])
@login_required
def book_trainer(trainer_id: int):
    trainer = db.session.get(Trainer, trainer_id)
    if not trainer or not trainer.is_active:
        abort(404)

    if request.method == "POST":
        dt_str = request.form.get("session_at", "").strip()
        goal_notes = request.form.get("goal_notes", "").strip()
        try:
            session_at = datetime.fromisoformat(dt_str)
        except ValueError:
            flash("Please choose a valid date and time.", "error")
            return render_template("portal/book_trainer.html", trainer=trainer)

        try:
            book_trainer_session(current_user, trainer.id, session_at, goal_notes)
            flash(f"1-on-1 session booked with {trainer.name}!", "success")
            return redirect(url_for("portal.bookings"))
        except BookingError as exc:
            flash(str(exc), "error")

    return render_template("portal/book_trainer.html", trainer=trainer)


@portal_bp.post("/cancel-trainer-booking/<int:booking_id>")
@login_required
def cancel_trainer_booking(booking_id: int):
    tb = db.session.get(TrainerBooking, booking_id)
    if not tb or tb.user_id != current_user.id:
        flash("Session booking not found.", "error")
        return redirect(url_for("portal.bookings"))
    tb.status = "cancelled"
    db.session.commit()
    flash("1-on-1 trainer session cancelled.", "success")
    return redirect(url_for("portal.bookings"))


@portal_bp.route("/fitness-tools", methods=["GET", "POST"])
@login_required
def fitness_tools():
    if request.method == "POST":
        exercise_name = request.form.get("exercise_name", "").strip()
        sets = request.form.get("sets", type=int)
        reps = request.form.get("reps", type=int)
        weight_kg = request.form.get("weight_kg", type=float) or 0.0
        logged_str = request.form.get("logged_at", "").strip()
        notes = request.form.get("notes", "").strip()

        if not exercise_name or not sets or not reps or sets < 1 or reps < 1:
            flash("Please provide exercise name, sets, and reps.", "error")
            return redirect(url_for("portal.fitness_tools"))

        try:
            logged_at = date.fromisoformat(logged_str) if logged_str else date.today()
        except ValueError:
            logged_at = date.today()

        db.session.add(
            WorkoutLog(
                user_id=current_user.id,
                logged_at=logged_at,
                exercise_name=exercise_name[:100],
                sets=sets,
                reps=reps,
                weight_kg=max(0.0, weight_kg),
                notes=notes[:255] if notes else None,
            )
        )
        db.session.commit()
        flash("Workout set logged!", "success")
        return redirect(url_for("portal.fitness_tools"))

    logs = (
        WorkoutLog.query.filter_by(user_id=current_user.id)
        .order_by(WorkoutLog.logged_at.asc(), WorkoutLog.id.asc())
        .all()
    )
    exercises = sorted({log.exercise_name for log in logs})
    diet_plans = (
        DietPlan.query.filter_by(user_id=current_user.id)
        .order_by(DietPlan.updated_at.desc())
        .all()
    )

    chart_series: dict[str, list[dict]] = {}
    for log in logs:
        chart_series.setdefault(log.exercise_name, []).append(
            {"date": log.logged_at.isoformat(), "weight": log.weight_kg, "volume": round(log.sets * log.reps * log.weight_kg, 1)}
        )

    return render_template(
        "portal/fitness_tools.html",
        logs=list(reversed(logs)),
        exercises=exercises,
        chart_series=chart_series,
        diet_plans=diet_plans,
        today_iso=date.today().isoformat(),
    )
