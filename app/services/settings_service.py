from flask import current_app
from sqlalchemy.exc import SQLAlchemyError

from app.models import SiteSetting


def get_site_settings() -> dict[str, str]:
    """Return site settings merged from DB with safe config defaults."""
    defaults = {
        "gym_hours": current_app.config.get("GYM_HOURS", "Mon-Sat: 5:00 AM - 11:00 PM | Sun: 6:00 AM - 9:00 PM"),
        "gym_address": current_app.config.get("GYM_ADDRESS", "42 Iron District, MG Road, Bengaluru, Karnataka 560001"),
        "gym_phone": current_app.config.get("GYM_PHONE", "+919876543210"),
        "gym_whatsapp": current_app.config.get("GYM_WHATSAPP", "919876543210"),
        "map_embed_url": "https://maps.google.com/maps?q=MG%20Road%20Bengaluru&t=&z=14&ie=UTF8&iwloc=&output=embed",
        "walkthrough_video_url": "https://www.youtube.com/embed/tUykoP30Gb0",
        "google_rating": "4.9",
        "google_review_count": "420+",
    }
    try:
        rows = SiteSetting.query.all()
        for row in rows:
            defaults[row.key] = row.value
    except SQLAlchemyError:
        pass
    return defaults
