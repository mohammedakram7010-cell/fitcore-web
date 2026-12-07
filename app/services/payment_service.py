from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from html import escape
import uuid

from app.extensions import db
from app.models import MembershipPlan, Payment, Subscription, User
from app.services.email_service import send_email
from app.services.pdf_service import generate_payment_receipt_pdf

ALLOWED_METHODS = ("Cash", "UPI at desk", "Card at desk")


class PaymentError(Exception):
    """Domain exception for offline payment recording."""


def generate_receipt_number() -> str:
    return f"FC-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def record_offline_payment(
    member: User,
    plan: MembershipPlan,
    recorded_by: User | None,
    amount_inr: Decimal,
    method: str,
    notes: str = "",
    receipt_number: str | None = None,
) -> tuple[Payment, Subscription]:
    """
    Record an offline front-desk payment, prevent duplicate receipt numbers,
    activate or extend the member's subscription, and email a PDF receipt.
    """
    if method not in ALLOWED_METHODS:
        raise PaymentError(f"Invalid payment method. Must be one of: {', '.join(ALLOWED_METHODS)}")
    if amount_inr <= 0:
        raise PaymentError("Payment amount must be greater than zero.")

    receipt_no = (receipt_number or generate_receipt_number()).strip().upper()
    if Payment.query.filter_by(receipt_number=receipt_no).first():
        raise PaymentError(f"Duplicate receipt number '{receipt_no}'. Refresh the form and confirm before saving.")

    today = date.today()
    latest_sub = (
        Subscription.query.filter_by(user_id=member.id)
        .order_by(Subscription.end_date.desc(), Subscription.id.desc())
        .first()
    )

    if latest_sub and latest_sub.status == "active" and latest_sub.end_date >= today:
        # Extend active subscription cleanly from current end_date
        latest_sub.plan_id = plan.id
        latest_sub.end_date = latest_sub.end_date + timedelta(days=plan.duration_days)
        latest_sub.renewal_requested = False
        latest_sub.renewal_requested_at = None
        subscription = latest_sub
    elif latest_sub and latest_sub.status == "pending":
        # Activate pending signup subscription
        latest_sub.plan_id = plan.id
        latest_sub.status = "active"
        latest_sub.start_date = today
        latest_sub.end_date = today + timedelta(days=plan.duration_days)
        latest_sub.renewal_requested = False
        latest_sub.renewal_requested_at = None
        subscription = latest_sub
    else:
        # New subscription starting today
        subscription = Subscription(
            user_id=member.id,
            plan_id=plan.id,
            status="active",
            start_date=today,
            end_date=today + timedelta(days=plan.duration_days),
            renewal_requested=False,
        )
        db.session.add(subscription)
        db.session.flush()

    payment = Payment(
        user_id=member.id,
        subscription_id=subscription.id,
        plan_id=plan.id,
        recorded_by_id=recorded_by.id if recorded_by else None,
        amount_inr=amount_inr,
        method=method,
        receipt_number=receipt_no,
        notes=notes[:500] if notes else None,
        paid_at=datetime.now(timezone.utc),
    )
    db.session.add(payment)
    db.session.commit()

    # Email PDF receipt
    pdf_bytes = generate_payment_receipt_pdf(payment)
    send_email(
        recipient_email=member.email,
        subject=f"FITCORE Payment Receipt {payment.receipt_number}",
        html_body=(
            f"<p>Hey <strong>{escape(member.full_name)}</strong>,</p>"
            f"<p>Thank you for your payment of <strong>INR {payment.amount_inr:,.2f}</strong> "
            f"via <strong>{escape(payment.method)}</strong> for the <strong>{escape(plan.name)}</strong> plan.</p>"
            f"<p>Your membership is active from <strong>{subscription.start_date.strftime('%d %b %Y')}</strong> "
            f"until <strong>{subscription.end_date.strftime('%d %b %Y')}</strong>.</p>"
            f"<p>Your official PDF receipt is attached.</p>"
        ),
        text_body=(
            f"Hi {member.full_name},\n"
            f"Payment received: INR {payment.amount_inr:,.2f} ({payment.method}) for {plan.name}.\n"
            f"Active through: {subscription.end_date.strftime('%d %b %Y')}.\n"
            f"Receipt: {payment.receipt_number}"
        ),
        reminder_type="receipt",
        user_id=member.id,
        subscription_id=subscription.id,
        attachments=[(f"{payment.receipt_number}.pdf", pdf_bytes, "application/pdf")],
    )

    return payment, subscription
