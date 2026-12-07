from email.message import EmailMessage
import smtplib
from typing import Optional

from flask import current_app

from app.extensions import db
from app.models import NotificationLog


def send_email(
    recipient_email: str,
    subject: str,
    html_body: str,
    text_body: Optional[str] = None,
    reminder_type: str = "general",
    user_id: Optional[int] = None,
    subscription_id: Optional[int] = None,
    attachments: Optional[list[tuple[str, bytes, str]]] = None,
    commit: bool = True,
) -> str:
    """
    Send an email via SMTP (supports Gmail App Password).
    If SMTP is not configured, prints the email cleanly to stdout.
    Records every attempt in NotificationLog and returns status ('sent' | 'printed' | 'failed').
    """
    smtp_host = current_app.config.get("SMTP_HOST", "")
    smtp_port = current_app.config.get("SMTP_PORT", 587)
    smtp_use_tls = current_app.config.get("SMTP_USE_TLS", True)
    smtp_user = current_app.config.get("SMTP_USERNAME", "")
    smtp_pass = current_app.config.get("SMTP_PASSWORD", "")
    sender = current_app.config.get("MAIL_DEFAULT_SENDER", "FITCORE <no-reply@fitcore.local>")

    plain_text = text_body or html_body
    status = "printed"
    error_message = None

    if smtp_host and smtp_user and smtp_pass:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = recipient_email
        msg.set_content(plain_text)
        msg.add_alternative(html_body, subtype="html")

        if attachments:
            for filename, data, mime_type in attachments:
                maintype, subtype = mime_type.split("/", 1)
                msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)

        try:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                if smtp_use_tls:
                    server.starttls()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            status = "sent"
        except Exception as exc:
            status = "failed"
            error_message = str(exc)
            print(f"[FITCORE EMAIL ERROR] To={recipient_email} | Subject={subject} | Error={exc}")
    else:
        print("=" * 68)
        print(f"[FITCORE EMAIL - TERMINAL FALLBACK] Type={reminder_type}")
        print(f"To      : {recipient_email}")
        print(f"Subject : {subject}")
        print("-" * 68)
        print(plain_text)
        if attachments:
            print(f"Attachments: {[name for name, _, _ in attachments]}")
        print("=" * 68)

    log = NotificationLog(
        user_id=user_id,
        subscription_id=subscription_id,
        reminder_type=reminder_type,
        recipient_email=recipient_email,
        subject=subject[:255],
        status=status,
        error_message=error_message,
    )
    db.session.add(log)
    if commit:
        db.session.commit()
    return status
