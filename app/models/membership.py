from datetime import date, datetime, timezone

from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class MembershipPlan(db.Model):
    __tablename__ = "membership_plans"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    slug = db.Column(db.String(80), unique=True, nullable=False, index=True)
    duration_days = db.Column(db.Integer, nullable=False)
    price_inr = db.Column(db.Numeric(10, 2), nullable=False)
    description = db.Column(db.Text, nullable=True)
    features = db.Column(db.JSON, nullable=False, default=list)
    is_popular = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    subscriptions = db.relationship("Subscription", back_populates="plan")
    payments = db.relationship("Payment", back_populates="plan")

    def __repr__(self) -> str:
        return f"<MembershipPlan {self.name} (INR {self.price_inr})>"


class Subscription(db.Model):
    __tablename__ = "subscriptions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("membership_plans.id", ondelete="RESTRICT"), nullable=False, index=True)
    status = db.Column(db.String(24), nullable=False, default="pending", index=True)  # active | expired | pending
    start_date = db.Column(db.Date, nullable=False, default=date.today)
    end_date = db.Column(db.Date, nullable=False, index=True)
    renewal_requested = db.Column(db.Boolean, default=False, nullable=False)
    renewal_requested_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", back_populates="subscriptions")
    plan = db.relationship("MembershipPlan", back_populates="subscriptions")
    payments = db.relationship("Payment", back_populates="subscription")

    @property
    def days_remaining(self) -> int:
        if self.status != "active":
            return 0
        delta = (self.end_date - date.today()).days
        return max(0, delta)

    @property
    def effective_status(self) -> str:
        if self.status == "active" and self.end_date < date.today():
            return "expired"
        return self.status

    def __repr__(self) -> str:
        return f"<Subscription user={self.user_id} status={self.status} end={self.end_date}>"


class Payment(db.Model):
    __tablename__ = "payments"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subscription_id = db.Column(db.Integer, db.ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True, index=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("membership_plans.id", ondelete="RESTRICT"), nullable=False)
    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    amount_inr = db.Column(db.Numeric(10, 2), nullable=False)
    method = db.Column(db.String(32), nullable=False)  # Cash | UPI at desk | Card at desk
    receipt_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    notes = db.Column(db.Text, nullable=True)
    paid_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    user = db.relationship("User", foreign_keys=[user_id], back_populates="payments")
    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])
    subscription = db.relationship("Subscription", back_populates="payments")
    plan = db.relationship("MembershipPlan", back_populates="payments")

    def __repr__(self) -> str:
        return f"<Payment {self.receipt_number} INR {self.amount_inr}>"
