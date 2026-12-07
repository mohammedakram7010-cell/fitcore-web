from datetime import date, timedelta
from html import escape
from urllib.parse import urlparse

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.extensions import db, limiter
from app.models import MembershipPlan, Role, Subscription, User
from app.services.email_service import send_email

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _safe_next_url(target: str | None) -> str:
    if not target:
        return url_for("portal.dashboard")
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc:
        return url_for("portal.dashboard")
    return target


def _reset_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="fitcore-password-reset")


@auth_bp.route("/signup", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def signup():
    if current_user.is_authenticated:
        return redirect(url_for("portal.dashboard"))

    plans = MembershipPlan.query.filter_by(is_active=True).order_by(MembershipPlan.sort_order.asc()).all()
    selected_plan_slug = request.args.get("plan", "").strip()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        plan_slug = request.form.get("plan_slug", "").strip()

        if not full_name or not email or "@" not in email:
            flash("Please provide your full name and a valid email address.", "error")
            return render_template("auth/signup.html", plans=plans, selected_plan_slug=plan_slug)
        if len(password) < 8:
            flash("Password must be at least 8 characters long.", "error")
            return render_template("auth/signup.html", plans=plans, selected_plan_slug=plan_slug)
        if password != confirm:
            flash("Passwords do not match.", "error")
            return render_template("auth/signup.html", plans=plans, selected_plan_slug=plan_slug)
        if User.query.filter_by(email=email).first():
            flash("An account with this email already exists. Please sign in.", "warning")
            return redirect(url_for("auth.login"))

        member_role = Role.query.filter_by(name="member").first()
        if not member_role:
            member_role = Role(name="member", description="FITCORE gym member")
            db.session.add(member_role)
            db.session.flush()

        user = User(
            email=email,
            full_name=full_name[:120],
            phone=phone[:32] if phone else None,
            role_id=member_role.id,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()

        plan = MembershipPlan.query.filter_by(slug=plan_slug, is_active=True).first()
        if plan:
            today = date.today()
            sub = Subscription(
                user_id=user.id,
                plan_id=plan.id,
                status="pending",
                start_date=today,
                end_date=today + timedelta(days=plan.duration_days),
            )
            db.session.add(sub)

        db.session.commit()
        login_user(user)
        flash("Welcome to FITCORE! Pay at the front desk to activate your membership.", "success")
        return redirect(url_for("portal.dashboard"))

    return render_template("auth/signup.html", plans=plans, selected_plan_slug=selected_plan_slug)


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("portal.dashboard"))

    next_url = request.args.get("next") or request.form.get("next")
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash("Invalid email or password.", "error")
            return render_template("auth/login.html", next_url=next_url)
        if not user.is_active:
            flash("Your account has been deactivated. Contact the front desk.", "error")
            return render_template("auth/login.html", next_url=next_url)

        login_user(user, remember=remember)
        flash(f"Welcome back, {user.full_name}!", "success")
        if user.has_role("admin", "staff") and not next_url:
            return redirect(url_for("admin.dashboard"))
        return redirect(_safe_next_url(next_url))

    return render_template("auth/login.html", next_url=next_url)


@auth_bp.get("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for("public.index"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per minute")
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user:
            token = _reset_serializer().dumps(user.email)
            reset_url = url_for("auth.reset_password", token=token, _external=True)
            send_email(
                recipient_email=user.email,
                subject="FITCORE Password Reset Request",
                html_body=(
                    f"<p>Hi <strong>{escape(user.full_name)}</strong>,</p>"
                    f"<p>Click below to reset your FITCORE password (valid for 1 hour):</p>"
                    f'<p><a href="{escape(reset_url)}">{escape(reset_url)}</a></p>'
                ),
                text_body=f"Hi {user.full_name},\nReset your FITCORE password here (valid 1 hour): {reset_url}",
                reminder_type="password_reset",
                user_id=user.id,
            )
        flash("If that email exists in our system, a password reset link has been sent.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/forgot_password.html")


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def reset_password(token: str):
    try:
        email = _reset_serializer().loads(token, max_age=3600)
    except (BadSignature, SignatureExpired):
        flash("This password reset link is invalid or has expired.", "error")
        return redirect(url_for("auth.forgot_password"))

    user = User.query.filter_by(email=email).first()
    if not user:
        flash("Account not found.", "error")
        return redirect(url_for("auth.login"))

    if request.method == "POST":
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if len(password) < 8:
            flash("Password must be at least 8 characters.", "error")
            return render_template("auth/reset_password.html", token=token)
        if password != confirm:
            flash("Passwords do not match.", "error")
            return render_template("auth/reset_password.html", token=token)

        user.set_password(password)
        db.session.commit()
        flash("Password updated! Please sign in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", token=token)
