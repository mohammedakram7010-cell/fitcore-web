from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.extensions import db
from app.models import (
    Booking,
    ClassSession,
    EmailTemplate,
    GymClass,
    MembershipPlan,
    NotificationLog,
    Role,
    Subscription,
    Trainer,
    User,
)
from app.services.booking_service import (
    BookingError,
    book_class_session,
    cancel_class_booking,
)
from app.services.payment_service import PaymentError, record_offline_payment
from app.services.scheduler_service import run_renewal_reminders


def _make_user(email: str, role_name: str = "member") -> User:
    role = Role.query.filter_by(name=role_name).first()
    if not role:
        role = Role(name=role_name)
        db.session.add(role)
        db.session.flush()
    user = User(email=email, full_name=email.split("@")[0].title(), role_id=role.id)
    user.set_password("TestPass@123")
    db.session.add(user)
    db.session.flush()
    return user


def _make_plan(slug: str = "monthly", days: int = 30, price: str = "2499.00") -> MembershipPlan:
    plan = MembershipPlan(
        name=slug.title(),
        slug=slug,
        duration_days=days,
        price_inr=Decimal(price),
        features=["Full Gym"],
    )
    db.session.add(plan)
    db.session.flush()
    return plan


def _activate_member(user: User, plan: MembershipPlan, days_remaining: int = 20) -> Subscription:
    today = date.today()
    sub = Subscription(
        user_id=user.id,
        plan_id=plan.id,
        status="active",
        start_date=today - timedelta(days=5),
        end_date=today + timedelta(days=days_remaining),
    )
    db.session.add(sub)
    db.session.flush()
    return sub


def test_booking_capacity_and_waitlist_promotion(app):
    with app.app_context():
        plan = _make_plan()
        u1 = _make_user("m1@test.local")
        u2 = _make_user("m2@test.local")
        u3 = _make_user("m3@test.local")
        u4 = _make_user("m4@test.local")
        u_pending = _make_user("pending@test.local")

        _activate_member(u1, plan)
        _activate_member(u2, plan)
        _activate_member(u3, plan)
        _activate_member(u4, plan)
        db.session.add(
            Subscription(
                user_id=u_pending.id,
                plan_id=plan.id,
                status="pending",
                start_date=date.today(),
                end_date=date.today() + timedelta(days=30),
            )
        )

        trainer = Trainer(name="Coach Test")
        gc = GymClass(name="Test HIIT", category="HIIT", duration_minutes=45, default_capacity=2)
        db.session.add_all([trainer, gc])
        db.session.flush()

        start = datetime.now(timezone.utc) + timedelta(days=1)
        session = ClassSession(
            gym_class_id=gc.id,
            trainer_id=trainer.id,
            day_of_week=start.weekday(),
            start_time=start,
            end_time=start + timedelta(minutes=45),
            capacity=2,
        )
        db.session.add(session)
        db.session.commit()

        # Pending member cannot book
        with pytest.raises(BookingError):
            book_class_session(u_pending, session.id)

        b1 = book_class_session(u1, session.id)
        b2 = book_class_session(u2, session.id)
        b3 = book_class_session(u3, session.id)
        b4 = book_class_session(u4, session.id)

        assert b1.status == "confirmed"
        assert b2.status == "confirmed"
        assert b3.status == "waitlisted" and b3.waitlist_position == 1
        assert b4.status == "waitlisted" and b4.waitlist_position == 2

        # Cancelling b1 promotes b3 and shifts b4 to waitlist position 1
        _, promoted = cancel_class_booking(u1, b1.id)
        db.session.refresh(b3)
        db.session.refresh(b4)
        assert promoted is not None and promoted.id == b3.id
        assert b3.status == "confirmed" and b3.waitlist_position is None
        assert b4.status == "waitlisted" and b4.waitlist_position == 1


def test_offline_payment_activates_extends_and_prevents_duplicate_receipt(app):
    with app.app_context():
        staff = _make_user("staff@test.local", role_name="staff")
        member = _make_user("payer@test.local")
        plan = _make_plan("quarterly", days=90, price="6499.00")

        pending_sub = Subscription(
            user_id=member.id,
            plan_id=plan.id,
            status="pending",
            start_date=date.today(),
            end_date=date.today() + timedelta(days=90),
        )
        db.session.add(pending_sub)
        db.session.commit()

        p1, sub = record_offline_payment(
            member=member,
            plan=plan,
            recorded_by=staff,
            amount_inr=Decimal("6499.00"),
            method="UPI at desk",
            receipt_number="FC-TEST-0001",
        )
        assert sub.status == "active"
        first_end = date.today() + timedelta(days=90)
        assert sub.end_date == first_end

        # Duplicate receipt number rejected
        with pytest.raises(PaymentError):
            record_offline_payment(
                member=member,
                plan=plan,
                recorded_by=staff,
                amount_inr=Decimal("6499.00"),
                method="Cash",
                receipt_number="FC-TEST-0001",
            )

        # Second payment extends from current end_date
        p2, sub2 = record_offline_payment(
            member=member,
            plan=plan,
            recorded_by=staff,
            amount_inr=Decimal("6499.00"),
            method="Card at desk",
            receipt_number="FC-TEST-0002",
        )
        assert sub2.id == sub.id
        assert sub2.end_date == first_end + timedelta(days=90)
        assert p1.id != p2.id


def test_renewal_reminders_at_7_3_1_0_days_and_deduplication(app):
    with app.app_context():
        plan = _make_plan()
        for key, days in [("reminder_7d", 7), ("reminder_3d", 3), ("reminder_1d", 1), ("reminder_0d", 0)]:
            db.session.add(
                EmailTemplate(
                    template_key=key,
                    name=key,
                    subject=f"Alert {days}d for {{{{member_name}}}}",
                    body_html="<p>Hi {{member_name}}, expires {{end_date}}</p>",
                )
            )

        today = date.today()
        for idx, offset in enumerate([7, 3, 1, 0, 5], start=1):
            u = _make_user(f"rem{idx}@test.local")
            _activate_member(u, plan, days_remaining=offset)
        db.session.commit()

        sent_first = run_renewal_reminders(app, reference_date=today)
        assert sent_first == 4

        types = {log.reminder_type for log in NotificationLog.query.all()}
        assert types == {"7d", "3d", "1d", "0d"}

        # Re-running on same day must not send duplicates
        sent_second = run_renewal_reminders(app, reference_date=today)
        assert sent_second == 0
