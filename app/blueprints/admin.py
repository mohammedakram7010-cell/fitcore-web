import csv
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from functools import wraps
from io import StringIO

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import (
    Attendance,
    Booking,
    ClassSession,
    DietPlan,
    EmailTemplate,
    GalleryImage,
    GymClass,
    Lead,
    MembershipPlan,
    NotificationLog,
    Payment,
    Role,
    SiteSetting,
    Subscription,
    Testimonial,
    Trainer,
    User,
)
from app.services.payment_service import (
    ALLOWED_METHODS,
    PaymentError,
    generate_receipt_number,
    record_offline_payment,
)
from app.services.scheduler_service import run_renewal_reminders
from app.services.settings_service import get_site_settings
from app.services.storage_service import save_uploaded_image

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def roles_required(*roles: str):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if not current_user.has_role(*roles):
                abort(403)
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def _parse_date_range():
    today = date.today()
    start_str = request.args.get("start_date", "").strip()
    end_str = request.args.get("end_date", "").strip()
    try:
        start_d = date.fromisoformat(start_str) if start_str else (today - timedelta(days=180))
    except ValueError:
        start_d = today - timedelta(days=180)
    try:
        end_d = date.fromisoformat(end_str) if end_str else today
    except ValueError:
        end_d = today
    return start_d, end_d


@admin_bp.get("/")
@roles_required("admin", "staff", "trainer")
def dashboard():
    start_d, end_d = _parse_date_range()
    start_dt = datetime.combine(start_d, time.min, tzinfo=timezone.utc)
    end_dt = datetime.combine(end_d, time.max, tzinfo=timezone.utc)
    today = date.today()

    # Core KPIs
    member_role = Role.query.filter_by(name="member").first()
    total_members = User.query.filter_by(role_id=member_role.id).count() if member_role else 0
    active_members = (
        Subscription.query.filter(Subscription.status == "active", Subscription.end_date >= today).count()
    )
    expired_members = (
        Subscription.query.filter(
            db.or_(Subscription.status == "expired", db.and_(Subscription.status == "active", Subscription.end_date < today))
        ).count()
    )
    pending_members = Subscription.query.filter_by(status="pending").count()
    renewal_requests = Subscription.query.filter_by(renewal_requested=True).count()

    payments = (
        Payment.query.options(joinedload(Payment.plan))
        .filter(Payment.paid_at >= start_dt, Payment.paid_at <= end_dt)
        .order_by(Payment.paid_at.asc())
        .all()
    )
    total_revenue = sum((float(p.amount_inr) for p in payments), 0.0)

    new_signups = 0
    if member_role:
        new_signups = User.query.filter(
            User.role_id == member_role.id,
            User.created_at >= start_dt,
            User.created_at <= end_dt,
        ).count()

    denom = active_members + expired_members
    retention_rate = round((active_members / denom) * 100, 1) if denom else 100.0
    churn_rate = round(100.0 - retention_rate, 1) if denom else 0.0

    # Monthly Revenue Series
    monthly_map: dict[str, float] = {}
    for p in payments:
        key = p.paid_at.strftime("%Y-%m")
        monthly_map[key] = monthly_map.get(key, 0.0) + float(p.amount_inr)
    revenue_labels = sorted(monthly_map.keys())
    revenue_values = [round(monthly_map[k], 2) for k in revenue_labels]

    # Plan-wise Distribution (active/all latest)
    plan_counts: dict[str, int] = {}
    for sub in Subscription.query.options(joinedload(Subscription.plan)).all():
        pname = sub.plan.name if sub.plan else "Unknown"
        plan_counts[pname] = plan_counts.get(pname, 0) + 1

    # Class Attendance by Category
    class_counts: dict[str, int] = {}
    confirmed_bookings = (
        Booking.query.options(joinedload(Booking.session).joinedload(ClassSession.gym_class))
        .filter(Booking.status == "confirmed")
        .all()
    )
    for b in confirmed_bookings:
        cat = b.session.gym_class.category if b.session and b.session.gym_class else "Other"
        class_counts[cat] = class_counts.get(cat, 0) + 1

    # Peak Hours from Attendance
    hour_counts = {h: 0 for h in range(5, 23)}
    attendances = Attendance.query.filter(
        Attendance.checked_in_at >= start_dt,
        Attendance.checked_in_at <= end_dt,
    ).all()
    for a in attendances:
        hr = a.checked_in_at.hour
        if hr in hour_counts:
            hour_counts[hr] += 1

    leads_count = Lead.query.filter_by(status="new").count()

    return render_template(
        "admin/dashboard.html",
        start_date=start_d.isoformat(),
        end_date=end_d.isoformat(),
        total_members=total_members,
        active_members=active_members,
        expired_members=expired_members,
        pending_members=pending_members,
        renewal_requests=renewal_requests,
        total_revenue=total_revenue,
        new_signups=new_signups,
        retention_rate=retention_rate,
        churn_rate=churn_rate,
        leads_count=leads_count,
        revenue_labels=revenue_labels,
        revenue_values=revenue_values,
        plan_labels=list(plan_counts.keys()),
        plan_values=list(plan_counts.values()),
        class_labels=list(class_counts.keys()),
        class_values=list(class_counts.values()),
        peak_labels=[f"{h:02d}:00" for h in hour_counts.keys()],
        peak_values=list(hour_counts.values()),
    )


@admin_bp.get("/analytics/export.csv")
@roles_required("admin", "staff")
def export_analytics_csv():
    start_d, end_d = _parse_date_range()
    start_dt = datetime.combine(start_d, time.min, tzinfo=timezone.utc)
    end_dt = datetime.combine(end_d, time.max, tzinfo=timezone.utc)

    payments = (
        Payment.query.options(joinedload(Payment.user), joinedload(Payment.plan))
        .filter(Payment.paid_at >= start_dt, Payment.paid_at <= end_dt)
        .order_by(Payment.paid_at.desc())
        .all()
    )

    si = StringIO()
    writer = csv.writer(si)
    writer.writerow(["Receipt Number", "Paid At", "Member Name", "Member Email", "Plan", "Method", "Amount INR", "Notes"])
    for p in payments:
        writer.writerow([
            p.receipt_number,
            p.paid_at.strftime("%Y-%m-%d %H:%M"),
            p.user.full_name,
            p.user.email,
            p.plan.name,
            p.method,
            f"{p.amount_inr:.2f}",
            p.notes or "",
        ])

    return Response(
        si.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="fitcore-payments-{start_d}-to-{end_d}.csv"'},
    )


@admin_bp.route("/members", methods=["GET", "POST"])
@roles_required("admin", "staff", "trainer")
def members():
    if request.method == "POST":
        if not current_user.has_role("admin", "staff"):
            abort(403)
        action = request.form.get("action", "create")
        if action == "create":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()
            password = request.form.get("password", "").strip() or "FitcoreMember@2026"
            plan_id = request.form.get("plan_id", type=int)

            if not full_name or not email or "@" not in email:
                flash("Valid name and email are required.", "error")
                return redirect(url_for("admin.members"))
            if User.query.filter_by(email=email).first():
                flash("Email already exists.", "error")
                return redirect(url_for("admin.members"))

            member_role = Role.query.filter_by(name="member").first()
            user = User(email=email, full_name=full_name, phone=phone or None, role_id=member_role.id)
            user.set_password(password)
            db.session.add(user)
            db.session.flush()

            if plan_id:
                plan = db.session.get(MembershipPlan, plan_id)
                if plan:
                    today = date.today()
                    db.session.add(
                        Subscription(
                            user_id=user.id,
                            plan_id=plan.id,
                            status="pending",
                            start_date=today,
                            end_date=today + timedelta(days=plan.duration_days),
                        )
                    )
            db.session.commit()
            flash(f"Member {user.full_name} added.", "success")
            return redirect(url_for("admin.members"))

        elif action == "edit":
            user_id = request.form.get("user_id", type=int)
            user = db.session.get(User, user_id)
            if user:
                user.full_name = request.form.get("full_name", user.full_name).strip()
                user.phone = request.form.get("phone", "").strip() or None
                user.is_active_account = bool(request.form.get("is_active"))
                db.session.commit()
                flash(f"Updated member {user.full_name}.", "success")
            return redirect(url_for("admin.members"))

    q = request.args.get("q", "").strip().lower()
    status_filter = request.args.get("status", "all").strip()
    member_role = Role.query.filter_by(name="member").first()

    query = User.query.options(joinedload(User.subscriptions).joinedload(Subscription.plan))
    if member_role:
        query = query.filter(User.role_id == member_role.id)
    if q:
        query = query.filter(
            db.or_(
                User.full_name.ilike(f"%{q}%"),
                User.email.ilike(f"%{q}%"),
                User.qr_token.ilike(f"%{q}%"),
            )
        )

    all_members = query.order_by(User.created_at.desc()).all()
    if status_filter in ("active", "expired", "pending"):
        filtered = []
        for m in all_members:
            sub = m.latest_subscription
            st = sub.effective_status if sub else "none"
            if st == status_filter:
                filtered.append(m)
        all_members = filtered

    plans = MembershipPlan.query.filter_by(is_active=True).order_by(MembershipPlan.sort_order.asc()).all()
    leads = Lead.query.order_by(Lead.created_at.desc()).limit(15).all()

    return render_template(
        "admin/members.html",
        members=all_members,
        plans=plans,
        leads=leads,
        q=q,
        status_filter=status_filter,
    )


@admin_bp.post("/checkin/manual/<int:user_id>")
@roles_required("admin", "staff", "trainer")
def manual_checkin(user_id: int):
    member = db.session.get(User, user_id)
    if not member:
        flash("Member not found.", "error")
        return redirect(url_for("admin.members"))

    db.session.add(
        Attendance(
            user_id=member.id,
            method="manual",
            recorded_by_id=current_user.id,
            notes="Front-desk manual check-in",
        )
    )
    db.session.commit()
    flash(f"Checked in {member.full_name} (Manual).", "success")
    return redirect(request.referrer or url_for("admin.members"))


@admin_bp.route("/checkin", methods=["GET", "POST"])
@roles_required("admin", "staff", "trainer")
def checkin_scanner():
    if request.method == "POST":
        qr_token = request.form.get("qr_token", "").strip()
        is_json = request.is_json or "application/json" in request.headers.get("Accept", "")
        if request.is_json:
            qr_token = (request.get_json(silent=True) or {}).get("qr_token", "").strip()

        member = User.query.filter_by(qr_token=qr_token).first()
        if not member:
            msg = f"Invalid QR token: {qr_token}"
            if is_json:
                return jsonify({"ok": False, "error": msg}), 404
            flash(msg, "error")
            return redirect(url_for("admin.checkin_scanner"))

        sub = member.latest_subscription
        sub_status = sub.effective_status if sub else "none"
        db.session.add(
            Attendance(
                user_id=member.id,
                method="qr",
                recorded_by_id=current_user.id,
                notes=f"QR scan (status={sub_status})",
            )
        )
        db.session.commit()

        msg = f"Checked in {member.full_name} | Membership: {sub_status.upper()}"
        if is_json:
            return jsonify({"ok": True, "member": member.full_name, "status": sub_status, "message": msg})
        flash(msg, "success" if sub_status == "active" else "warning")
        return redirect(url_for("admin.checkin_scanner"))

    recent_checkins = (
        Attendance.query.options(joinedload(Attendance.user))
        .order_by(Attendance.checked_in_at.desc())
        .limit(25)
        .all()
    )
    return render_template("admin/checkin.html", recent_checkins=recent_checkins)


@admin_bp.route("/payments", methods=["GET", "POST"])
@roles_required("admin", "staff")
def payments():
    if request.method == "POST":
        user_id = request.form.get("user_id", type=int)
        plan_id = request.form.get("plan_id", type=int)
        method = request.form.get("method", "").strip()
        receipt_no = request.form.get("receipt_number", "").strip()
        notes = request.form.get("notes", "").strip()
        confirm_check = request.form.get("confirm_payment") == "1"

        if not confirm_check:
            flash("Please tick the confirmation checkbox to prevent duplicate payment entries.", "error")
            return redirect(url_for("admin.payments"))

        member = db.session.get(User, user_id)
        plan = db.session.get(MembershipPlan, plan_id)
        if not member or not plan:
            flash("Please select a valid member and plan.", "error")
            return redirect(url_for("admin.payments"))

        try:
            amount_inr = Decimal(request.form.get("amount_inr", "0").strip())
        except InvalidOperation:
            flash("Invalid payment amount.", "error")
            return redirect(url_for("admin.payments"))

        try:
            payment, subscription = record_offline_payment(
                member=member,
                plan=plan,
                recorded_by=current_user,
                amount_inr=amount_inr,
                method=method,
                notes=notes,
                receipt_number=receipt_no or None,
            )
            flash(
                f"Payment {payment.receipt_number} recorded! {member.full_name} active until {subscription.end_date.strftime('%d %b %Y')}.",
                "success",
            )
        except PaymentError as exc:
            flash(str(exc), "error")
        return redirect(url_for("admin.payments"))

    member_role = Role.query.filter_by(name="member").first()
    members = (
        User.query.filter_by(role_id=member_role.id).order_by(User.full_name.asc()).all()
        if member_role
        else []
    )
    plans = MembershipPlan.query.filter_by(is_active=True).order_by(MembershipPlan.sort_order.asc()).all()
    recent_payments = (
        Payment.query.options(joinedload(Payment.user), joinedload(Payment.plan))
        .order_by(Payment.paid_at.desc())
        .limit(30)
        .all()
    )
    renewal_subs = (
        Subscription.query.options(joinedload(Subscription.user), joinedload(Subscription.plan))
        .filter_by(renewal_requested=True)
        .all()
    )

    return render_template(
        "admin/payments.html",
        members=members,
        plans=plans,
        methods=ALLOWED_METHODS,
        recent_payments=recent_payments,
        renewal_subs=renewal_subs,
        suggested_receipt=generate_receipt_number(),
    )


@admin_bp.route("/diet-plans", methods=["GET", "POST"])
@roles_required("admin", "staff", "trainer")
def diet_plans():
    if request.method == "POST":
        user_id = request.form.get("user_id", type=int)
        title = request.form.get("title", "").strip()
        daily_calories = request.form.get("daily_calories", type=int)
        protein_g = request.form.get("protein_g", type=int)
        carbs_g = request.form.get("carbs_g", type=int)
        fats_g = request.form.get("fats_g", type=int)
        meals_text = request.form.get("meals_text", "").strip()
        workout_notes = request.form.get("workout_notes", "").strip()

        if not user_id or not title or not meals_text:
            flash("Member, plan title, and meals are required.", "error")
            return redirect(url_for("admin.diet_plans"))

        db.session.add(
            DietPlan(
                user_id=user_id,
                trainer_id=current_user.id,
                title=title[:120],
                daily_calories=daily_calories,
                protein_g=protein_g,
                carbs_g=carbs_g,
                fats_g=fats_g,
                meals_text=meals_text,
                workout_notes=workout_notes or None,
            )
        )
        db.session.commit()
        flash("Diet & workout plan assigned to member!", "success")
        return redirect(url_for("admin.diet_plans"))

    member_role = Role.query.filter_by(name="member").first()
    members = User.query.filter_by(role_id=member_role.id).order_by(User.full_name.asc()).all() if member_role else []
    plans = DietPlan.query.options(joinedload(DietPlan.user)).order_by(DietPlan.updated_at.desc()).limit(25).all()
    return render_template("admin/diet_plans.html", members=members, diet_plans=plans)


@admin_bp.route("/cms", methods=["GET", "POST"])
@roles_required("admin", "staff", "trainer")
def cms():
    if request.method == "POST":
        section = request.form.get("cms_section", "")

        if section == "plan":
            plan_id = request.form.get("plan_id", type=int)
            name = request.form.get("name", "").strip()
            slug = request.form.get("slug", "").strip().lower()
            duration_days = request.form.get("duration_days", type=int) or 30
            price_inr = Decimal(request.form.get("price_inr", "0").strip() or "0")
            description = request.form.get("description", "").strip()
            features = [f.strip() for f in request.form.get("features", "").splitlines() if f.strip()]
            is_popular = bool(request.form.get("is_popular"))
            is_active = bool(request.form.get("is_active"))

            plan = db.session.get(MembershipPlan, plan_id) if plan_id else MembershipPlan(slug=slug or name.lower().replace(" ", "-"))
            if not plan_id:
                db.session.add(plan)
            plan.name = name
            plan.duration_days = duration_days
            plan.price_inr = price_inr
            plan.description = description
            plan.features = features
            plan.is_popular = is_popular
            plan.is_active = is_active
            db.session.commit()
            flash(f"Saved plan '{plan.name}'.", "success")

        elif section == "trainer":
            trainer_id = request.form.get("trainer_id", type=int)
            trainer = db.session.get(Trainer, trainer_id) if trainer_id else Trainer()
            if not trainer_id:
                db.session.add(trainer)
            trainer.name = request.form.get("name", "").strip()
            trainer.certifications = request.form.get("certifications", "").strip()
            trainer.specialties = request.form.get("specialties", "").strip()
            trainer.availability = request.form.get("availability", "").strip()
            trainer.bio = request.form.get("bio", "").strip()
            uploaded_url = save_uploaded_image(request.files.get("photo_file"), "trainers")
            trainer.photo_url = uploaded_url or request.form.get("photo_url", "").strip() or trainer.photo_url
            db.session.commit()
            flash(f"Saved trainer '{trainer.name}'.", "success")

        elif section == "gym_class":
            gc = GymClass(
                name=request.form.get("name", "").strip(),
                category=request.form.get("category", "HIIT").strip(),
                duration_minutes=request.form.get("duration_minutes", type=int) or 60,
                default_capacity=request.form.get("default_capacity", type=int) or 16,
                description=request.form.get("description", "").strip(),
            )
            db.session.add(gc)
            db.session.commit()
            flash(f"Added class '{gc.name}'.", "success")

        elif section == "session":
            gc_id = request.form.get("gym_class_id", type=int)
            trainer_id = request.form.get("trainer_id", type=int)
            start_str = request.form.get("start_time", "").strip()
            capacity = request.form.get("capacity", type=int) or 16
            room = request.form.get("room", "Main Studio").strip()
            gc = db.session.get(GymClass, gc_id)
            start_dt = datetime.fromisoformat(start_str).replace(tzinfo=timezone.utc)
            end_dt = start_dt + timedelta(minutes=gc.duration_minutes if gc else 60)
            db.session.add(
                ClassSession(
                    gym_class_id=gc_id,
                    trainer_id=trainer_id,
                    day_of_week=start_dt.weekday(),
                    start_time=start_dt,
                    end_time=end_dt,
                    capacity=capacity,
                    room=room,
                )
            )
            db.session.commit()
            flash("Added class session to timetable.", "success")

        elif section == "testimonial":
            before_url = save_uploaded_image(request.files.get("before_file"), "transformations")
            after_url = save_uploaded_image(request.files.get("after_file"), "transformations")
            db.session.add(
                Testimonial(
                    member_name=request.form.get("member_name", "").strip(),
                    story_type=request.form.get("story_type", "review").strip(),
                    quote=request.form.get("quote", "").strip(),
                    rating=request.form.get("rating", type=int) or 5,
                    result_summary=request.form.get("result_summary", "").strip() or None,
                    before_image_url=before_url or request.form.get("before_image_url", "").strip() or None,
                    after_image_url=after_url or request.form.get("after_image_url", "").strip() or None,
                    is_featured=True,
                )
            )
            db.session.commit()
            flash("Testimonial added.", "success")

        elif section == "gallery":
            img_url = save_uploaded_image(request.files.get("image_file"), "gallery") or request.form.get("image_url", "").strip()
            if not img_url:
                flash("Provide an image file or URL.", "error")
                return redirect(url_for("admin.cms"))
            db.session.add(
                GalleryImage(
                    title=request.form.get("title", "").strip(),
                    category=request.form.get("category", "weight_floor").strip(),
                    image_url=img_url,
                    caption=request.form.get("caption", "").strip() or None,
                )
            )
            db.session.commit()
            flash("Gallery image added.", "success")

        elif section == "settings":
            for key in ("gym_hours", "gym_address", "gym_phone", "gym_whatsapp", "map_embed_url", "walkthrough_video_url", "google_rating", "google_review_count"):
                val = request.form.get(key, "").strip()
                if val:
                    setting = SiteSetting.query.filter_by(key=key).first()
                    if setting:
                        setting.value = val
                    else:
                        db.session.add(SiteSetting(key=key, value=val))
            db.session.commit()
            flash("Gym settings & hours updated.", "success")

        return redirect(url_for("admin.cms"))

    return render_template(
        "admin/cms.html",
        plans=MembershipPlan.query.order_by(MembershipPlan.sort_order.asc()).all(),
        trainers=Trainer.query.order_by(Trainer.id.asc()).all(),
        gym_classes=GymClass.query.order_by(GymClass.name.asc()).all(),
        sessions=ClassSession.query.options(joinedload(ClassSession.gym_class), joinedload(ClassSession.trainer))
        .order_by(ClassSession.start_time.desc())
        .limit(20)
        .all(),
        testimonials=Testimonial.query.order_by(Testimonial.id.desc()).all(),
        gallery_images=GalleryImage.query.order_by(GalleryImage.id.desc()).all(),
        settings=get_site_settings(),
    )


@admin_bp.route("/notifications", methods=["GET", "POST"])
@roles_required("admin", "staff")
def notifications():
    if request.method == "POST":
        action = request.form.get("action", "")
        if action == "run_reminders":
            sent = run_renewal_reminders(current_app._get_current_object())
            flash(f"Renewal reminder sweep completed: {sent} notification(s) dispatched.", "success")
        elif action == "save_template":
            tpl_id = request.form.get("template_id", type=int)
            tpl = db.session.get(EmailTemplate, tpl_id)
            if tpl:
                tpl.subject = request.form.get("subject", tpl.subject).strip()
                tpl.body_html = request.form.get("body_html", tpl.body_html).strip()
                db.session.commit()
                flash(f"Updated template '{tpl.name}'.", "success")
        return redirect(url_for("admin.notifications"))

    templates = EmailTemplate.query.order_by(EmailTemplate.id.asc()).all()
    logs = NotificationLog.query.order_by(NotificationLog.sent_at.desc()).limit(50).all()
    return render_template("admin/notifications.html", templates=templates, logs=logs)
