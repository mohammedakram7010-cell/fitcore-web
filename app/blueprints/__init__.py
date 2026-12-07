from app.blueprints.admin import admin_bp
from app.blueprints.auth import auth_bp
from app.blueprints.portal import portal_bp
from app.blueprints.public import public_bp

__all__ = ["public_bp", "auth_bp", "portal_bp", "admin_bp"]
