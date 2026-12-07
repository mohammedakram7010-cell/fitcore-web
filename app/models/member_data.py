from datetime import date, datetime, timezone

from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class Attendance(db.Model):
    __tablename__ = "attendances"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    checked_in_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    method = db.Column(db.String(24), nullable=False, default="manual")  # manual | qr
    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    notes = db.Column(db.String(255), nullable=True)

    user = db.relationship("User", foreign_keys=[user_id], back_populates="attendances")
    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])

    def __repr__(self) -> str:
        return f"<Attendance user={self.user_id} method={self.method} at={self.checked_in_at}>"


class WorkoutLog(db.Model):
    __tablename__ = "workout_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    logged_at = db.Column(db.Date, default=date.today, nullable=False, index=True)
    exercise_name = db.Column(db.String(100), nullable=False, index=True)
    sets = db.Column(db.Integer, nullable=False)
    reps = db.Column(db.Integer, nullable=False)
    weight_kg = db.Column(db.Float, nullable=False, default=0.0)
    notes = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="workout_logs")

    def __repr__(self) -> str:
        return f"<WorkoutLog user={self.user_id} {self.exercise_name} {self.sets}x{self.reps}>"


class DietPlan(db.Model):
    __tablename__ = "diet_plans"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    trainer_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    title = db.Column(db.String(120), nullable=False)
    daily_calories = db.Column(db.Integer, nullable=True)
    protein_g = db.Column(db.Integer, nullable=True)
    carbs_g = db.Column(db.Integer, nullable=True)
    fats_g = db.Column(db.Integer, nullable=True)
    meals_text = db.Column(db.Text, nullable=False)
    workout_notes = db.Column(db.Text, nullable=True)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", foreign_keys=[user_id], back_populates="diet_plans")
    trainer = db.relationship("User", foreign_keys=[trainer_id])

    def __repr__(self) -> str:
        return f"<DietPlan user={self.user_id} title={self.title}>"
