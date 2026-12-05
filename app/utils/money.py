from datetime import datetime, timezone
from app.extensions import db
from app.models import Setting, Order

def get_setting_float(key: str, default: float = 0.0) -> float:
    row = db.session.get(Setting, key)
    try:
        return float(row.value) if row else default
    except (ValueError, TypeError):
        return default

def recalculate_order(order: Order):
    active_items = [i for i in order.items if i.status != "voided"]
    subtotal = sum(i.unit_price_paise * i.quantity for i in active_items)
    discount_paise = int(round(subtotal * (order.discount_percent / 100.0)))
    taxable = max(0, subtotal - discount_paise)

    gst_pct = get_setting_float("gst_percent", 5.0)
    sc_pct = get_setting_float("service_charge_percent", 0.0)

    gst_paise = int(round(taxable * (gst_pct / 100.0)))
    sc_paise = int(round(taxable * (sc_pct / 100.0)))
    total_paise = taxable + gst_paise + sc_paise

    order.subtotal_paise = subtotal
    order.discount_paise = discount_paise
    order.gst_paise = gst_paise
    order.service_charge_paise = sc_paise
    order.total_paise = total_paise

def generate_order_number() -> str:
    stamp = datetime.now(timezone.utc).strftime("%y%m%d%H%M%S")
    count = Order.query.count() + 1
    return f"ORD-{stamp}-{count:03d}"