from datetime import datetime, timezone
from flask import Blueprint, render_template, request, redirect, url_for, flash, Response
from flask_login import login_required, current_user
from werkzeug.security import check_password_hash
from app.extensions import db
from app.models import Order, RestaurantTable, Shift, Payment, Staff, Setting, DiscountRequest
from app.utils.money import recalculate_order
from app.utils.security import role_required, log_audit
from app.utils.pdf_receipt import generate_receipt_pdf

cashier_bp = Blueprint("cashier", __name__, url_prefix="/cashier")

def get_open_shift():
    return Shift.query.filter_by(cashier_id=current_user.id, closed_at=None).first()

@cashier_bp.route("/")
@login_required
@role_required("cashier", "manager", "admin")
def dashboard():
    active_shift = get_open_shift()
    bills = Order.query.filter(
        Order.status.in_(["waiting_payment", "open"])
    ).order_by(Order.id.desc()).all()
    recent_paid = Order.query.filter_by(status="paid").order_by(Order.closed_at.desc()).limit(10).all()
    upi_setting = db.session.get(Setting, "upi_id")
    return render_template(
        "cashier/bills.html",
        active_shift=active_shift,
        bills=bills,
        recent_paid=recent_paid,
        upi_id=upi_setting.value if upi_setting else "restaurant@upi"
    )

@cashier_bp.route("/shift/open", methods=["POST"])
@login_required
@role_required("cashier", "manager", "admin")
def open_shift():
    if get_open_shift():
        flash("You already have an active shift open.", "info")
        return redirect(url_for("cashier.dashboard"))
    opening_rupees = float(request.form.get("opening_cash", 0) or 0)
    opening_paise = max(0, int(round(opening_rupees * 100)))
    shift = Shift(cashier_id=current_user.id, opening_cash_paise=opening_paise, expected_cash_paise=opening_paise)
    db.session.add(shift)
    db.session.commit()
    log_audit(current_user.id, "SHIFT_OPENED", "shifts", shift.id, {"opening_paise": opening_paise})
    flash(f"Shift opened with ₹{opening_paise / 100:.2f} cash float.", "success")
    return redirect(url_for("cashier.dashboard"))

@cashier_bp.route("/shift/close", methods=["POST"])
@login_required
@role_required("cashier", "manager", "admin")
def close_shift():
    shift = get_open_shift()
    if not shift:
        flash("No open shift found.", "warning")
        return redirect(url_for("cashier.dashboard"))
    counted_rupees = float(request.form.get("counted_cash", 0) or 0)
    counted_paise = max(0, int(round(counted_rupees * 100)))
    shift.counted_cash_paise = counted_paise
    shift.closed_at = datetime.now(timezone.utc)
    variance = counted_paise - shift.expected_cash_paise
    db.session.commit()
    log_audit(current_user.id, "SHIFT_CLOSED", "shifts", shift.id, {"expected": shift.expected_cash_paise, "counted": counted_paise, "variance": variance})
    flash(f"Shift closed. Cash variance: ₹{variance / 100:+.2f}", "info")
    return redirect(url_for("cashier.dashboard"))

@cashier_bp.route("/order/<int:order_id>/discount", methods=["POST"])
@login_required
@role_required("cashier", "manager", "admin")
def apply_discount(order_id):
    order = db.session.get(Order, order_id)
    pct = max(0, min(100, int(request.form.get("discount_percent", 0) or 0)))
    mgr_pin = request.form.get("manager_pin", "").strip()
    reason = request.form.get("reason", "Customer discount").strip()

    if not order or order.status == "paid":
        return redirect(url_for("cashier.dashboard"))

    if pct > 10 and current_user.role not in ("manager", "admin"):
        managers = Staff.query.filter(Staff.role.in_(["manager", "admin"]), Staff.active.is_(True)).all()
        authorized_mgr = next((m for m in managers if m.pin_record and check_password_hash(m.pin_record.pin_hash, mgr_pin)), None)
        if not authorized_mgr:
            db.session.add(DiscountRequest(order_id=order.id, requested_by=current_user.id, percent=pct, reason=reason))
            db.session.commit()
            flash("Discounts above 10% require a valid Manager/Admin PIN (or Manager approval).", "danger")
            return redirect(url_for("cashier.dashboard"))
        log_audit(authorized_mgr.id, "MANAGER_PIN_APPROVED_DISCOUNT", "orders", order.id, {"percent": pct})

    order.discount_percent = pct
    recalculate_order(order)
    db.session.commit()
    log_audit(current_user.id, "APPLY_ORDER_DISCOUNT", "orders", order.id, {"percent": pct})
    flash(f"Applied {pct}% discount to {order.order_number}.", "success")
    return redirect(url_for("cashier.dashboard"))

@cashier_bp.route("/order/<int:order_id>/settle", methods=["POST"])
@login_required
@role_required("cashier", "manager", "admin")
def settle_bill(order_id):
    shift = get_open_shift()
    if not shift:
        flash("Please open a Cashier Shift before settling payments.", "danger")
        return redirect(url_for("cashier.dashboard"))

    order = db.session.get(Order, order_id)
    if not order or order.status == "paid":
        return redirect(url_for("cashier.dashboard"))

    method = request.form.get("method", "cash")
    upi_txn = request.form.get("upi_txn_id", "").strip() or None
    tendered_rupees = float(request.form.get("tendered_rupees", 0) or 0)
    tendered_paise = int(round(tendered_rupees * 100)) if tendered_rupees > 0 else order.total_paise

    if method == "upi":
        if not upi_txn:
            flash("UPI Transaction / UTR reference is required for UPI settlement.", "danger")
            return redirect(url_for("cashier.dashboard"))
        if Payment.query.filter_by(upi_txn_id=upi_txn).first():
            flash("Duplicate UPI Transaction ID rejected.", "danger")
            return redirect(url_for("cashier.dashboard"))

    payment = Payment(
        order_id=order.id,
        shift_id=shift.id,
        method=method,
        amount_paise=order.total_paise,
        tendered_paise=tendered_paise if method == "cash" else None,
        upi_txn_id=upi_txn if method == "upi" else None,
        status="verified",
        verified_by=current_user.id
    )
    db.session.add(payment)

    if method == "cash":
        shift.expected_cash_paise += order.total_paise

    order.status = "paid"
    order.closed_at = datetime.now(timezone.utc)
    tbl = db.session.get(RestaurantTable, order.table_id)
    if tbl:
        tbl.status = "cleaning"
        tbl.active_waiter_id = None

    db.session.commit()
    log_audit(current_user.id, "SETTLE_ORDER_PAYMENT", "orders", order.id, {"method": method, "total_paise": order.total_paise})
    flash(f"Bill {order.order_number} settled ({method.upper()}). Table moved to Cleaning queue.", "success")
    return redirect(url_for("cashier.dashboard"))

@cashier_bp.route("/receipt/<int:order_id>.pdf")
def download_receipt_pdf(order_id):
    order = db.session.get(Order, order_id)
    if not order:
        flash("Receipt not found.", "danger")
        return redirect(url_for("auth.login"))
    pdf_bytes = generate_receipt_pdf(order)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"inline;filename={order.order_number}.pdf"}
    )