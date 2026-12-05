import io
from reportlab.lib.pagesizes import A5
from reportlab.pdfgen import canvas
from app.extensions import db
from app.models import Setting, Order

def generate_receipt_pdf(order: Order) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A5)
    width, height = A5
    y = height - 35

    rest_name = db.session.get(Setting, "restaurant_name")
    rest_addr = db.session.get(Setting, "restaurant_address")

    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(width / 2, y, (rest_name.value if rest_name else "RMS Restaurant"))
    y -= 16
    c.setFont("Helvetica", 9)
    c.drawCentredString(width / 2, y, (rest_addr.value if rest_addr else ""))
    y -= 20
    c.line(25, y, width - 25, y)
    y -= 16

    c.setFont("Helvetica-Bold", 10)
    c.drawString(25, y, f"Bill No: {order.order_number}")
    c.drawRightString(width - 25, y, f"Table #{order.table_id}")
    y -= 14
    c.setFont("Helvetica", 8)
    c.drawString(25, y, f"Date (UTC): {order.created_at.strftime('%Y-%m-%d %H:%M')}")
    y -= 14
    c.line(25, y, width - 25, y)
    y -= 16

    c.setFont("Helvetica-Bold", 9)
    c.drawString(25, y, "Item")
    c.drawRightString(width - 25, y, "Amount (INR)")
    y -= 14

    c.setFont("Helvetica", 9)
    for item in order.items:
        if item.status == "voided":
            continue
        line_total = (item.unit_price_paise * item.quantity) / 100.0
        c.drawString(25, y, f"{item.quantity}x {item.item_name_en[:28]}")
        c.drawRightString(width - 25, y, f"Rs. {line_total:.2f}")
        y -= 14

    y -= 6
    c.line(25, y, width - 25, y)
    y -= 15

    totals = [
        ("Subtotal", order.subtotal_paise),
        ("Discount", -order.discount_paise),
        ("GST", order.gst_paise),
        ("Service Charge", order.service_charge_paise),
    ]
    for label, paise in totals:
        if paise != 0 or label in ("Subtotal", "GST"):
            c.drawString(25, y, label)
            c.drawRightString(width - 25, y, f"Rs. {paise / 100.0:.2f}")
            y -= 13

    y -= 4
    c.setFont("Helvetica-Bold", 11)
    c.drawString(25, y, "GRAND TOTAL")
    c.drawRightString(width - 25, y, f"Rs. {order.total_paise / 100.0:.2f}")
    y -= 20

    c.setFont("Helvetica", 8)
    for p in order.payments:
        c.drawString(25, y, f"Paid ({p.method.upper()}): Rs. {p.amount_paise / 100.0:.2f}")
        y -= 12

    y -= 14
    c.drawCentredString(width / 2, y, "Thank you for dining with us!")
    c.showPage()
    c.save()
    return buf.getvalue()