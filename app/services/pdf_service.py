from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app.models import Payment


def generate_payment_receipt_pdf(payment: Payment) -> bytes:
    """Generate a clean FITCORE official front-desk payment PDF receipt."""
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    # Header bar
    c.setFillColor(colors.HexColor("#0A0A0A"))
    c.rect(0, height - 38 * mm, width, 38 * mm, fill=1, stroke=0)

    c.setFillColor(colors.HexColor("#C6FF00"))
    c.setFont("Helvetica-Bold", 24)
    c.drawString(20 * mm, height - 20 * mm, "FITCORE")

    c.setFillColor(colors.white)
    c.setFont("Helvetica", 10)
    c.drawString(20 * mm, height - 27 * mm, "PERFORMANCE STRENGTH & CONDITIONING CLUB")
    c.drawRightString(width - 20 * mm, height - 20 * mm, "OFFICIAL PAYMENT RECEIPT")
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(width - 20 * mm, height - 27 * mm, payment.receipt_number)

    y = height - 55 * mm
    c.setFillColor(colors.HexColor("#111111"))
    c.setFont("Helvetica-Bold", 13)
    c.drawString(20 * mm, y, "Member & Payment Details")

    y -= 6 * mm
    c.setStrokeColor(colors.HexColor("#C6FF00"))
    c.setLineWidth(1.5)
    c.line(20 * mm, y, width - 20 * mm, y)

    rows = [
        ("Receipt Number", payment.receipt_number),
        ("Paid Date", payment.paid_at.strftime("%d %b %Y, %I:%M %p UTC")),
        ("Member Name", payment.user.full_name),
        ("Member Email", payment.user.email),
        ("Membership Plan", payment.plan.name),
        ("Payment Method", f"{payment.method} (Front Desk)"),
        ("Amount Paid", f"INR {payment.amount_inr:,.2f}"),
    ]

    if payment.subscription:
        rows.append(
            (
                "Validity Period",
                f"{payment.subscription.start_date.strftime('%d %b %Y')} to {payment.subscription.end_date.strftime('%d %b %Y')}",
            )
        )
    if payment.notes:
        rows.append(("Notes", payment.notes))

    y -= 12 * mm
    c.setFont("Helvetica", 11)
    for label, value in rows:
        c.setFillColor(colors.HexColor("#555555"))
        c.drawString(22 * mm, y, label)
        c.setFillColor(colors.HexColor("#0A0A0A"))
        c.setFont("Helvetica-Bold", 11)
        c.drawString(75 * mm, y, str(value))
        c.setFont("Helvetica", 11)
        y -= 9 * mm

    y -= 8 * mm
    c.setStrokeColor(colors.HexColor("#CCCCCC"))
    c.setLineWidth(0.75)
    c.line(20 * mm, y, width - 20 * mm, y)

    y -= 10 * mm
    c.setFillColor(colors.HexColor("#444444"))
    c.setFont("Helvetica", 9.5)
    c.drawString(20 * mm, y, "Thank you for training with FITCORE. Present your Member QR Pass at the front desk for check-in.")
    c.drawString(20 * mm, y - 5 * mm, "Computer-generated receipt — valid for offline front-desk payments.")

    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer.getvalue()
