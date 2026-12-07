from datetime import date
from html import escape
import os

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import joinedload

from app.models import EmailTemplate, NotificationLog, Subscription
from app.services.email_service import send_email

REMINDER_DAYS = {
    7: ("7d", "reminder_7d"),
    3: ("3d", "reminder_3d"),
    1: ("1d", "reminder_1d"),
    0: ("0d", "reminder_0d"),
}

_scheduler: BackgroundScheduler | None = None


def _render_template_text(raw: str, member_name: str, plan_name: str, end_date_str: str) -> str:
    return (
        raw.replace("{{member_name}}", member_name)
        .replace("{{plan_name}}", plan_name)
        .replace("{{end_date}}", end_date_str)
    )


def run_renewal_reminders(app, reference_date: date | None = None) -> int:
    """
    Check active subscriptions expiring in 7, 3, 1, or 0 days and send
    email reminders (deduplicated via NotificationLog). Returns count sent.
    """
    today = reference_date or date.today()
    sent_count = 0

    with app.app_context():
        active_subs = (
            Subscription.query.options(
                joinedload(Subscription.user),
                joinedload(Subscription.plan),
            )
            .filter(Subscription.status == "active")
            .all()
        )
        templates = {t.template_key: t for t in EmailTemplate.query.all()}

        for sub in active_subs:
            days_left = (sub.end_date - today).days
            if days_left not in REMINDER_DAYS:
                continue

            reminder_type, template_key = REMINDER_DAYS[days_left]
            already_sent = (
                NotificationLog.query.filter_by(
                    subscription_id=sub.id,
                    reminder_type=reminder_type,
                )
                .filter(NotificationLog.status.in_(["sent", "printed"]))
                .first()
            )
            if already_sent:
                continue

            tpl = templates.get(template_key)
            end_date_str = sub.end_date.strftime("%d %b %Y")
            if tpl:
                subject = _render_template_text(tpl.subject, sub.user.full_name, sub.plan.name, end_date_str)
                html_body = _render_template_text(
                    tpl.body_html,
                    escape(sub.user.full_name),
                    escape(sub.plan.name),
                    escape(end_date_str),
                )
            else:
                subject = f"FITCORE Membership Reminder ({days_left} days left)"
                html_body = (
                    f"<p>Hey <strong>{escape(sub.user.full_name)}</strong>,</p>"
                    f"<p>Your {escape(sub.plan.name)} membership expires on <strong>{end_date_str}</strong>.</p>"
                )

            send_email(
                recipient_email=sub.user.email,
                subject=subject,
                html_body=html_body,
                text_body=f"{subject} - Expires {end_date_str}",
                reminder_type=reminder_type,
                user_id=sub.user_id,
                subscription_id=sub.id,
            )
            sent_count += 1

    return sent_count


def start_scheduler(app) -> None:
    """Start in-app APScheduler once (skips Flask reloader parent and tests)."""
    global _scheduler
    if not app.config.get("ENABLE_SCHEDULER") or app.config.get("TESTING"):
        return
    if app.debug and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return
    if _scheduler is not None and _scheduler.running:
        return

    _scheduler = BackgroundScheduler(daemon=True)
    _scheduler.add_job(
        func=lambda: run_renewal_reminders(app),
        trigger="interval",
        hours=6,
        id="fitcore_renewal_reminders",
        replace_existing=True,
    )
    _scheduler.start()
