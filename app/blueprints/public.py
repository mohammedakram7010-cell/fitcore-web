from datetime import datetime, timezone
from html import escape

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import ClassSession, GalleryImage, GymClass, Lead, MembershipPlan, Testimonial, Trainer
from app.services.email_service import send_email
from app.services.settings_service import get_site_settings

public_bp = Blueprint("public", __name__)

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _time_slot_label(dt: datetime) -> str:
    hour = dt.hour
    if hour < 12:
        return "morning"
    if hour < 17:
        return "afternoon"
    return "evening"


def _serialize_session(session: ClassSession) -> dict:
    return {
        "id": session.id,
        "class_name": session.gym_class.name,
        "category": session.gym_class.category,
        "description": session.gym_class.description or "",
        "duration_minutes": session.gym_class.duration_minutes,
        "trainer_id": session.trainer_id,
        "trainer_name": session.trainer.name,
        "day_of_week": session.day_of_week,
        "day_name": DAY_NAMES[session.day_of_week],
        "date_label": session.start_time.strftime("%d %b"),
        "time_label": session.start_time.strftime("%I:%M %p"),
        "time_slot": _time_slot_label(session.start_time),
        "room": session.room or "Main Studio",
        "capacity": session.capacity,
        "confirmed_count": session.confirmed_count,
        "spots_remaining": session.spots_remaining,
        "waitlist_count": session.waitlist_count,
    }


@public_bp.get("/health")
def health():
    return {"status": "ok", "app": "FITCORE"}, 200


@public_bp.get("/")
def index():
    plans = (
        MembershipPlan.query.filter_by(is_active=True)
        .order_by(MembershipPlan.sort_order.asc(), MembershipPlan.price_inr.asc())
        .all()
    )
    trainers = Trainer.query.filter_by(is_active=True).order_by(Trainer.id.asc()).all()
    gallery_images = (
        GalleryImage.query.filter_by(is_active=True)
        .order_by(GalleryImage.sort_order.asc(), GalleryImage.id.asc())
        .all()
    )
    testimonials = (
        Testimonial.query.filter_by(is_featured=True)
        .order_by(Testimonial.sort_order.asc(), Testimonial.id.asc())
        .all()
    )
    reviews = [t for t in testimonials if t.story_type == "review"]
    transformations = [t for t in testimonials if t.story_type == "transformation"]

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
    serialized_sessions = [_serialize_session(s) for s in sessions]
    categories = sorted({c.category for c in GymClass.query.filter_by(is_active=True).all()})

    return render_template(
        "public/index.html",
        plans=plans,
        trainers=trainers,
        gallery_images=gallery_images,
        reviews=reviews,
        transformations=transformations,
        all_testimonials=testimonials,
        sessions=serialized_sessions,
        categories=categories,
        day_names=DAY_NAMES,
        settings=get_site_settings(),
    )


@public_bp.get("/api/timetable")
def api_timetable():
    category = request.args.get("category", "").strip()
    day = request.args.get("day", "").strip()
    trainer_id = request.args.get("trainer_id", "").strip()
    time_slot = request.args.get("time_slot", "").strip()

    now = datetime.now(timezone.utc)
    query = (
        ClassSession.query.options(
            joinedload(ClassSession.gym_class),
            joinedload(ClassSession.trainer),
            joinedload(ClassSession.bookings),
        )
        .join(GymClass)
        .filter(ClassSession.is_cancelled.is_(False), ClassSession.start_time >= now)
    )
    if category:
        query = query.filter(GymClass.category == category)
    if day.isdigit():
        query = query.filter(ClassSession.day_of_week == int(day))
    if trainer_id.isdigit():
        query = query.filter(ClassSession.trainer_id == int(trainer_id))

    sessions = [_serialize_session(s) for s in query.order_by(ClassSession.start_time.asc()).all()]
    if time_slot:
        sessions = [s for s in sessions if s["time_slot"] == time_slot]

    return jsonify({"sessions": sessions})


@public_bp.post("/lead")
def submit_lead():
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    goal = request.form.get("goal", "").strip()
    message = request.form.get("message", "").strip()
    source = request.form.get("source", "trial").strip()
    if source not in ("trial", "contact"):
        source = "trial"

    if not name or not phone or not email or "@" not in email:
        flash("Please provide your name, phone number, and a valid email address.", "error")
        return redirect(url_for("public.index") + ("#contact" if source == "contact" else ""))

    lead = Lead(
        name=name[:120],
        phone=phone[:32],
        email=email[:255],
        goal=goal[:120] if goal else None,
        message=message[:1000] if message else None,
        source=source,
        status="new",
    )
    db.session.add(lead)
    db.session.commit()

    admin_email = current_app.config.get("ADMIN_ALERT_EMAIL", "admin@fitcore.local")
    safe_name = escape(lead.name)
    safe_phone = escape(lead.phone)
    safe_email = escape(lead.email)
    safe_goal = escape(lead.goal or "N/A")
    safe_msg = escape(lead.message or "N/A")

    send_email(
        recipient_email=admin_email,
        subject=f"FITCORE New {source.title()} Lead: {lead.name}",
        html_body=(
            f"<h2>New {escape(source.title())} Lead</h2>"
            f"<p><strong>Name:</strong> {safe_name}<br>"
            f"<strong>Phone:</strong> {safe_phone}<br>"
            f"<strong>Email:</strong> {safe_email}<br>"
            f"<strong>Goal:</strong> {safe_goal}<br>"
            f"<strong>Message:</strong> {safe_msg}</p>"
        ),
        text_body=(
            f"New {source.title()} Lead\n"
            f"Name: {lead.name}\nPhone: {lead.phone}\nEmail: {lead.email}\n"
            f"Goal: {lead.goal or 'N/A'}\nMessage: {lead.message or 'N/A'}"
        ),
        reminder_type="lead_alert",
    )

    flash("You're locked in! Our FITCORE coaching team will contact you shortly.", "success")
    return redirect(url_for("public.index") + ("#contact" if source == "contact" else ""))
