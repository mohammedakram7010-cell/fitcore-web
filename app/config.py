import os
from pathlib import Path
from dotenv import load_dotenv

# Explicitly load ONLY fitcore/.env so parent directories are never read
FITCORE_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=FITCORE_ROOT / ".env", override=False)


DEFAULT_LOCAL_DB = f"sqlite:///{(FITCORE_ROOT / 'instance' / 'fitcore.db').as_posix()}"


def normalize_db_url(url: str | None) -> str | None:
    """Normalize postgres:// / postgresql:// URLs to use psycopg2; pass sqlite URLs through."""
    if not url:
        return None
    url = url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


class BaseConfig:
    SECRET_KEY = os.getenv("SECRET_KEY", "fitcore-local-dev-secret-key-change-me")

    # Defaults to local SQLite DB; also supports PostgreSQL DATABASE_URL / DIRECT_URL
    DATABASE_URL = normalize_db_url(os.getenv("DATABASE_URL")) or DEFAULT_LOCAL_DB
    DIRECT_URL = normalize_db_url(os.getenv("DIRECT_URL")) or DATABASE_URL

    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = (
        {"connect_args": {"check_same_thread": False}}
        if DATABASE_URL.startswith("sqlite")
        else {"pool_pre_ping": True, "pool_recycle": 300}
    )

    # Secure session cookie defaults
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"

    # CSRF & Uploads
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024  # 8 MB upload limit
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "static", "uploads")

    # Optional Supabase Storage (kept server-side only)
    SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
    SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    SUPABASE_STORAGE_BUCKET = os.getenv("SUPABASE_STORAGE_BUCKET", "fitcore-media").strip()

    # Email (SMTP with Gmail App Password support; prints to terminal if unconfigured)
    SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587") or 587)
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
    SMTP_USERNAME = os.getenv("SMTP_USERNAME", "").strip()
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER", "FITCORE <no-reply@fitcore.local>").strip()

    # Gym Defaults
    GYM_NAME = os.getenv("GYM_NAME", "FITCORE")
    GYM_PHONE = os.getenv("GYM_PHONE", "+919876543210")
    GYM_WHATSAPP = os.getenv("GYM_WHATSAPP", "919876543210")
    GYM_ADDRESS = os.getenv("GYM_ADDRESS", "42 Iron District, MG Road, Bengaluru, Karnataka 560001")
    GYM_HOURS = os.getenv("GYM_HOURS", "Mon-Sat: 5:00 AM - 11:00 PM | Sun: 6:00 AM - 9:00 PM")
    ADMIN_ALERT_EMAIL = os.getenv("ADMIN_ALERT_EMAIL", "admin@fitcore.local")

    # Scheduler
    ENABLE_SCHEDULER = os.getenv("ENABLE_SCHEDULER", "true").lower() == "true"

    # Rate Limiter
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True


class DevelopmentConfig(BaseConfig):
    DEBUG = True


class ProductionConfig(BaseConfig):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


class TestingConfig(BaseConfig):
    TESTING = True
    WTF_CSRF_ENABLED = False
    ENABLE_SCHEDULER = False
    RATELIMIT_ENABLED = False
    TEST_DB_SCHEMA = os.getenv("TEST_DB_SCHEMA", "fitcore_test")
    SQLALCHEMY_DATABASE_URI = (
        normalize_db_url(os.getenv("TEST_DATABASE_URL"))
        or f"sqlite:///{(FITCORE_ROOT / 'instance' / 'fitcore_test.db').as_posix()}"
    )
    SQLALCHEMY_ENGINE_OPTIONS = (
        {"connect_args": {"check_same_thread": False}}
        if SQLALCHEMY_DATABASE_URI.startswith("sqlite")
        else {"pool_pre_ping": True}
    )
