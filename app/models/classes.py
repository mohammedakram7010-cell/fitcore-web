from datetime import datetime, timezone

from app.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class Trainer(db.Model):
    __tablename__ = "trainers"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    name = db.Column(db.String(120), nullable=False)
    bio = db.Column(db.Text, nullable=True)
    photo_url = db.Column(db.String(500), nullable=True)
    certifications = db.Column(db.String(255), nullable=True)
    specialties = db.Column(db.String(255), nullable=True)
    availability = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    user = db.relationship("User")
    sessions = db.relationship("ClassSession", back_populates="trainer")
    trainer_bookings = db.relationship("TrainerBooking", back_populates="trainer", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Trainer {self.name}>"


class GymClass(db.Model):
    __tablename__ = "gym_classes"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(40), nullable=False, index=True)  # HIIT | Yoga | Zumba | CrossFit
    description = db.Column(db.Text, nullable=True)
    duration_minutes = db.Column(db.Integer, nullable=False, default=60)
    default_capacity = db.Column(db.Integer, nullable=False, default=16)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    sessions = db.relationship("ClassSession", back_populates="gym_class", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<GymClass {self.name} ({self.category})>"


class ClassSession(db.Model):
    __tablename__ = "class_sessions"

    id = db.Column(db.Integer, primary_key=True)
    gym_class_id = db.Column(db.Integer, db.ForeignKey("gym_classes.id", ondelete="CASCADE"), nullable=False, index=True)
    trainer_id = db.Column(db.Integer, db.ForeignKey("trainers.id", ondelete="RESTRICT"), nullable=False, index=True)
    day_of_week = db.Column(db.Integer, nullable=False, index=True)  # 0=Mon .. 6=Sun
    start_time = db.Column(db.DateTime(timezone=True), nullable=False, index=True)
    end_time = db.Column(db.DateTime(timezone=True), nullable=False)
    capacity = db.Column(db.Integer, nullable=False, default=16)
    room = db.Column(db.String(80), nullable=True, default="Main Studio")
    is_cancelled = db.Column(db.Boolean, default=False, nullable=False)

    gym_class = db.relationship("GymClass", back_populates="sessions")
    trainer = db.relationship("Trainer", back_populates="sessions")
    bookings = db.relationship("Booking", back_populates="session", cascade="all, delete-orphan")

    @property
    def confirmed_count(self) -> int:
        return sum(1 for b in self.bookings if b.status == "confirmed")

    @property
    def waitlist_count(self) -> int:
        return sum(1 for b in self.bookings if b.status == "waitlisted")

    @property
    def spots_remaining(self) -> int:
        return max(0, self.capacity - self.confirmed_count)

    def __repr__(self) -> str:
        return f"<ClassSession id={self.id} start={self.start_time}>"


class Booking(db.Model):
    __tablename__ = "bookings"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = db.Column(db.Integer, db.ForeignKey("class_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    status = db.Column(db.String(24), nullable=False, default="confirmed", index=True)  # confirmed | waitlisted | cancelled
    waitlist_position = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", back_populates="bookings")
    session = db.relationship("ClassSession", back_populates="bookings")

    __table_args__ = (
        db.Index("ix_bookings_session_status", "session_id", "status"),
    )

    def __repr__(self) -> str:
        return f"<Booking user={self.user_id} session={self.session_id} status={self.status}>"


class TrainerBooking(db.Model):
    __tablename__ = "trainer_bookings"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    trainer_id = db.Column(db.Integer, db.ForeignKey("trainers.id", ondelete="CASCADE"), nullable=False, index=True)
    session_at = db.Column(db.DateTime(timezone=True), nullable=False, index=True)
    duration_minutes = db.Column(db.Integer, nullable=False, default=60)
    goal_notes = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(24), nullable=False, default="confirmed")  # confirmed | cancelled | completed
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="trainer_bookings")
    trainer = db.relationship("Trainer", back_populates="trainer_bookings")

    def __repr__(self) -> str:
        return f"<TrainerBooking user={self.user_id} trainer={self.trainer_id} at={self.session_at}>"
