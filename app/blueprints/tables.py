import base64
import io
import secrets
from datetime import datetime, timezone
import qrcode
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.models import RestaurantTable, Order
from app.utils.security import role_required, log_audit

tables_bp = Blueprint("tables", __name__, url_prefix="/manager/tables")

def build_qr_data_uri(url: str) -> str:
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"

@tables_bp.route("/")
@login_required
@role_required("manager", "admin")
def index():
    tables = RestaurantTable.query.order_by(RestaurantTable.id).all()
    table_cards = []
    for tbl in tables:
        is_rotated = tbl.qr_token.startswith("REVOKED:")
        raw_token = tbl.qr_token.split(":", 1)[1] if is_rotated else tbl.qr_token
        guest_url = url_for("customer.welcome", token=raw_token, _external=True)
        table_cards.append({
            "table": tbl,
            "is_rotated": is_rotated,
            "guest_url": guest_url,
            "qr_data_uri": build_qr_data_uri(guest_url),
            "token_short": raw_token[:8].upper()
        })
    return render_template("manager/tables.html", table_cards=table_cards)

@tables_bp.route("/create", methods=["POST"])
@login_required
@role_required("manager", "admin")
def create_table():
    name = request.form.get("name", "").strip()
    seats = int(request.form.get("seats", 4) or 4)
    if not name or RestaurantTable.query.filter_by(name=name).first():
        flash("Unique table name is required.", "danger")
        return redirect(url_for("tables.index"))
    tbl = RestaurantTable(name=name, seats=seats, qr_token=secrets.token_urlsafe(24))
    db.session.add(tbl)
    db.session.commit()
    log_audit(current_user.id, "CREATE_TABLE", "restaurant_tables", tbl.id)
    flash(f"Table {name} created with signed QR token.", "success")
    return redirect(url_for("tables.index"))

@tables_bp.route("/<int:table_id>/rotate-qr", methods=["POST"])
@login_required
@role_required("manager", "admin")
def rotate_qr(table_id):
    tbl = db.session.get(RestaurantTable, table_id)
    if tbl:
        is_rotated = tbl.qr_token.startswith("REVOKED:")
        raw_token = tbl.qr_token.split(":", 1)[1] if is_rotated else tbl.qr_token
        short_id = raw_token[:8].upper()
        if not is_rotated:
            tbl.qr_token = f"REVOKED:{raw_token}"
            if hasattr(tbl, "updated_at"):
                tbl.updated_at = datetime.now(timezone.utc)
            db.session.commit()
            log_audit(current_user.id, "ROTATE_TABLE_QR", "restaurant_tables", tbl.id, {"token": short_id, "status": "invalidated"})
            flash(f"QR rotated for {tbl.name}. Token ({short_id}) is now INVALID (no new token generated).", "warning")
        else:
            tbl.qr_token = raw_token
            if hasattr(tbl, "updated_at"):
                tbl.updated_at = datetime.now(timezone.utc)
            db.session.commit()
            log_audit(current_user.id, "REOPEN_TABLE_QR", "restaurant_tables", tbl.id, {"token": short_id, "status": "active"})
            flash(f"QR re-opened for {tbl.name}. Token ({short_id}) is now ACTIVE again.", "success")
    return redirect(url_for("tables.index"))

@tables_bp.route("/<int:table_id>/delete", methods=["POST"])
@login_required
@role_required("manager", "admin")
def delete_table(table_id):
    tbl = db.session.get(RestaurantTable, table_id)
    if not tbl:
        return redirect(url_for("tables.index"))
    if not tbl.qr_token.startswith("REVOKED:"):
        flash("Rotate (invalidate) the QR first before deleting this table.", "warning")
        return redirect(url_for("tables.index"))
    active_order = Order.query.filter(
        Order.table_id == tbl.id,
        Order.status.in_(["pending_confirmation", "open", "waiting_payment"])
    ).first()
    if active_order or tbl.status != "free":
        flash(f"Cannot delete {tbl.name} while it has an active order or is not FREE.", "danger")
        return redirect(url_for("tables.index"))
    past_orders = Order.query.filter_by(table_id=tbl.id).count()
    if past_orders > 0:
        flash(f"Cannot delete {tbl.name} because it has {past_orders} historical paid bills.", "warning")
        return redirect(url_for("tables.index"))
    name = tbl.name
    db.session.delete(tbl)
    db.session.commit()
    log_audit(current_user.id, "DELETE_TABLE", "restaurant_tables", table_id, {"name": name})
    flash(f"Table {name} and its QR code deleted.", "info")
    return redirect(url_for("tables.index"))
