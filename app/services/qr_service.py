from io import BytesIO

import qrcode


def generate_qr_png(token: str) -> bytes:
    """Generate a high-contrast PNG QR code for a member's unique qr_token."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(token)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0A0A0A", back_color="#C6FF00")
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()
