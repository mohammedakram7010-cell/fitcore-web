from datetime import datetime, timezone
import uuid

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class Role(db.Model):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(32), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255), nullable=True)

    users = db.relationship("User", back_populates="role", lazy="dynamic")

    def __repr__(self) -> str:
        return f"<Role {self.name}>"


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(32), nullable=True)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False, index=True)
    qr_token = db.Column(
        db.String(64),
        unique=True,
        nullable=False,
        index=True,
        default=lambda: f"FC-{uuid.uuid4().hex[:16].upper()}",
    )
    is_active_account = db.Column("is_active", db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    role = db.relationship("Role", back_populates="users")
    subscriptions = db.relationship(
        "Subscription",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="Subscription.end_date.desc()",
    )
    payments = db.relationship(
        "Payment",
        foreign_keys="Payment.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="Payment.paid_at.desc()",
    )
    bookings = db.relationship(
        "Booking",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="Booking.created_at.desc()",
    )
    trainer_bookings = db.relationship(
        "TrainerBooking",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="TrainerBooking.session_at.desc()",
    )
    attendances = db.relationship(
        "Attendance",
        foreign_keys="Attendance.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="Attendance.checked_in_at.desc()",
    )
    workout_logs = db.relationship(
        "WorkoutLog",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="WorkoutLog.logged_at.desc()",
    )
    diet_plans = db.relationship(
        "DietPlan",
        foreign_keys="DietPlan.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="DietPlan.updated_at.desc()",
    )
    notifications = db.relationship(
        "NotificationLog",
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="NotificationLog.sent_at.desc()",
    )

    @property
    def is_active(self) -> bool:
        return self.is_active_account

    @property
    def role_name(self) -> str:
        return self.role.name if self.role else "member"

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def has_role(self, *roles: str) -> bool:
        return self.role_name in roles

    @property
    def latest_subscription(self):
        return self.subscriptions[0] if self.subscriptions else None

    @property
    def has_active_membership(self) -> bool:
        from datetime import date

        today = date.today()
        for sub in self.subscriptions:
            if sub.status == "active" and sub.end_date >= today:
                return True
        return False

    def __repr__(self) -> str:
        return f"<User {self.email} ({self.role_name})>"
