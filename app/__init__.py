import os

from flask import Flask, render_template

from app.cli import register_cli
from app.config import DevelopmentConfig, ProductionConfig, TestingConfig
from app.extensions import csrf, db, limiter, login_manager, migrate


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(__name__)

    env = config_name or os.getenv("FLASK_ENV", "development")
    if env == "testing":
        app.config.from_object(TestingConfig)
    elif env == "production":
        app.config.from_object(ProductionConfig)
    else:
        app.config.from_object(DevelopmentConfig)

    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError(
            "DATABASE_URL is not configured. Copy .env.example to .env and set your Supabase PostgreSQL URI."
        )

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # Extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    # Import models so Alembic sees all metadata
    from app import models  # noqa: F401
    from app.models import User

    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(User, int(user_id))

    # Context processor for global site settings (hours, phone, whatsapp, etc.)
    from app.services.settings_service import get_site_settings

    @app.context_processor
    def inject_site_settings():
        return {"site_settings": get_site_settings()}

    # Blueprints
    from app.blueprints import admin_bp, auth_bp, portal_bp, public_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(portal_bp)
    app.register_blueprint(admin_bp)

    # CLI commands (`flask seed`)
    register_cli(app)

    # Start APScheduler renewal reminder background job
    from app.services.scheduler_service import start_scheduler

    start_scheduler(app)

    # Error handlers (avoid crashing in Phase 1 before templates are created)
    @app.errorhandler(404)
    def not_found(error):
        tpl_path = os.path.join(app.root_path, "templates", "errors", "404.html")
        if os.path.exists(tpl_path):
            return render_template("errors/404.html"), 404
        return {"error": "Not found"}, 404

    @app.errorhandler(403)
    def forbidden(error):
        tpl_path = os.path.join(app.root_path, "templates", "errors", "403.html")
        if os.path.exists(tpl_path):
            return render_template("errors/403.html"), 403
        return {"error": "Forbidden"}, 403

    return app
