from datetime import datetime, timezone
from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.models import Order, OrderItem, VoidRequest, DiscountRequest, Payment
from app.utils.money import recalculate_order
from app.utils.security import role_required, log_audit

reports_bp = Blueprint("reports", __name__, url_prefix="/manager/ops")

@reports_bp.route("/approvals")
@login_required
@role_required("manager", "admin")
def approvals():
    voids = VoidRequest.query.filter_by(status="pending").order_by(VoidRequest.id.desc()).all()
    discounts = DiscountRequest.query.filter_by(status="pending").order_by(DiscountRequest.id.desc()).all()
    return render_template("manager/approvals.html", voids=voids, discounts=discounts)

@reports_bp.route("/void/<int:req_id>/<decision>", methods=["POST"])
@login_required
@role_required("manager", "admin")
def decide_void(req_id, decision):
    vr = db.session.get(VoidRequest, req_id)
    if vr and vr.status == "pending":
        vr.status = "approved" if decision == "approve" else "rejected"
        vr.decided_by = current_user.id
        vr.decided_at = datetime.now(timezone.utc)
        if decision == "approve":
            oi = db.session.get(OrderItem, vr.order_item_id)
            if oi:
                oi.status = "voided"
                recalculate_order(oi.order)
        db.session.commit()
        log_audit(current_user.id, f"VOID_REQUEST_{vr.status.upper()}", "void_requests", vr.id)
        flash(f"Void request {vr.status}.", "info")
    return redirect(url_for("reports.approvals"))

@reports_bp.route("/discount/<int:req_id>/<decision>", methods=["POST"])
@login_required
@role_required("manager", "admin")
def decide_discount(req_id, decision):
    dr = db.session.get(DiscountRequest, req_id)
    if dr and dr.status == "pending":
        dr.status = "approved" if decision == "approve" else "rejected"
        dr.decided_by = current_user.id
        dr.decided_at = datetime.now(timezone.utc)
        if decision == "approve":
            order = db.session.get(Order, dr.order_id)
            if order and order.status != "paid":
                order.discount_percent = dr.percent
                recalculate_order(order)
        db.session.commit()
        log_audit(current_user.id, f"DISCOUNT_REQUEST_{dr.status.upper()}", "discount_requests", dr.id)
        flash(f"Discount request {dr.status}.", "info")
    return redirect(url_for("reports.approvals"))

@reports_bp.route("/sales")
@login_required
@role_required("manager", "admin")
def sales():
    paid_orders = Order.query.filter_by(status="paid").order_by(Order.closed_at.desc()).limit(100).all()
    total_revenue_paise = sum(o.total_paise for o in paid_orders)
    cash_paise = sum(p.amount_paise for p in Payment.query.filter_by(method="cash").all())
    upi_paise = sum(p.amount_paise for p in Payment.query.filter_by(method="upi").all())
    return render_template(
        "manager/reports.html",
        paid_orders=paid_orders,
        total_revenue_paise=total_revenue_paise,
        cash_paise=cash_paise,
        upi_paise=upi_paise
    )