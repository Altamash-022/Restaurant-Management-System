from datetime import datetime, timezone
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.models import RestaurantTable, Order, OrderItem, MenuCategory, MenuItem, MenuVariant, MenuAddon, VoidRequest
from app.utils.money import recalculate_order, generate_order_number
from app.utils.security import role_required, log_audit

waiter_bp = Blueprint("waiter", __name__, url_prefix="/waiter")

@waiter_bp.route("/")
@login_required
@role_required("waiter", "manager", "admin")
def dashboard():
    tables = RestaurantTable.query.order_by(RestaurantTable.id).all()
    pending_qr_count = Order.query.filter_by(status="pending_confirmation").count()
    active_orders = {
        o.table_id: o for o in Order.query.filter(
            Order.status.in_(["pending_confirmation", "open", "waiting_payment"])
        ).all()
    }
    return render_template("waiter/floor.html", tables=tables, pending_qr_count=pending_qr_count, active_orders=active_orders)

@waiter_bp.route("/qr-inbox")
@login_required
@role_required("waiter", "manager", "admin")
def qr_inbox():
    pending_orders = Order.query.filter_by(status="pending_confirmation").order_by(Order.id).all()
    return render_template("waiter/qr_inbox.html", pending_orders=pending_orders)

@waiter_bp.route("/qr-inbox/<int:order_id>/confirm", methods=["POST"])
@login_required
@role_required("waiter", "manager", "admin")
def confirm_qr_order(order_id):
    order = db.session.get(Order, order_id)
    if order and order.status == "pending_confirmation":
        now = datetime.now(timezone.utc)
        order.status = "open"
        for item in order.items:
            if item.status == "added":
                item.status = "sent"
                item.sent_at = now
        tbl = db.session.get(RestaurantTable, order.table_id)
        if tbl:
            tbl.status = "occupied"
            tbl.active_waiter_id = current_user.id
        db.session.commit()
        log_audit(current_user.id, "CONFIRM_QR_ORDER_TO_KITCHEN", "orders", order.id)
        flash(f"Order {order.order_number} confirmed and fired to Kitchen!", "success")
    return redirect(url_for("waiter.qr_inbox"))

@waiter_bp.route("/table/<int:table_id>")
@login_required
@role_required("waiter", "manager", "admin")
def table_order(table_id):
    tbl = db.session.get(RestaurantTable, table_id)
    if not tbl:
        flash("Table not found.", "danger")
        return redirect(url_for("waiter.dashboard"))

    order = Order.query.filter(
        Order.table_id == tbl.id,
        Order.status.in_(["pending_confirmation", "open", "waiting_payment"])
    ).first()
    categories = MenuCategory.query.order_by(MenuCategory.sort_order, MenuCategory.id).all()
    return render_template("waiter/order.html", table=tbl, order=order, categories=categories)

@waiter_bp.route("/table/<int:table_id>/add-item", methods=["POST"])
@login_required
@role_required("waiter", "manager", "admin")
def add_item(table_id):
    tbl = db.session.get(RestaurantTable, table_id)
    item = db.session.get(MenuItem, int(request.form.get("menu_item_id")))
    qty = max(1, int(request.form.get("quantity", 1)))
    notes = request.form.get("notes", "").strip()[:200]

    if not tbl or not item or not item.available:
        flash("Item unavailable or invalid table.", "danger")
        return redirect(url_for("waiter.table_order", table_id=table_id))

    order = Order.query.filter(
        Order.table_id == tbl.id,
        Order.status.in_(["pending_confirmation", "open"])
    ).first()

    if not order:
        order = Order(
            order_number=generate_order_number(),
            table_id=tbl.id,
            source="waiter",
            status="open",
            created_by=current_user.id
        )
        db.session.add(order)
        db.session.flush()
        tbl.status = "occupied"
        tbl.active_waiter_id = current_user.id

    db.session.add(OrderItem(
        order_id=order.id,
        menu_item_id=item.id,
        item_name_en=item.name_en,
        item_name_bn=item.name_bn,
        quantity=qty,
        unit_price_paise=item.price_paise,
        notes=notes,
        status="added"
    ))
    db.session.flush()
    recalculate_order(order)
    db.session.commit()
    flash(f"Added {qty}x {item.name_en}.", "success")
    return redirect(url_for("waiter.table_order", table_id=table_id))

@waiter_bp.route("/order/<int:order_id>/send-kot", methods=["POST"])
@login_required
@role_required("waiter", "manager", "admin")
def send_kot(order_id):
    order = db.session.get(Order, order_id)
    if not order:
        return redirect(url_for("waiter.dashboard"))
    now = datetime.now(timezone.utc)
    sent_count = 0
    for item in order.items:
        if item.status == "added":
            item.status = "sent"
            item.sent_at = now
            sent_count += 1
    if order.status == "pending_confirmation":
        order.status = "open"
    db.session.commit()
    log_audit(current_user.id, "SEND_KOT_TO_KITCHEN", "orders", order.id, {"items_sent": sent_count})
    flash(f"Sent {sent_count} new item(s) to Kitchen!", "success")
    return redirect(url_for("waiter.table_order", table_id=order.table_id))

@waiter_bp.route("/item/<int:item_id>/void", methods=["POST"])
@login_required
@role_required("waiter", "manager", "admin")
def void_item(item_id):
    oi = db.session.get(OrderItem, item_id)
    if not oi:
        return redirect(url_for("waiter.dashboard"))
    order = oi.order
    if oi.status == "added":
        oi.status = "voided"
        recalculate_order(order)
        db.session.commit()
        flash("Unsent item removed immediately.", "info")
    else:
        reason = request.form.get("reason", "Customer changed mind").strip()
        db.session.add(VoidRequest(order_item_id=oi.id, requested_by=current_user.id, reason=reason))
        db.session.commit()
        log_audit(current_user.id, "REQUEST_ITEM_VOID", "order_items", oi.id, {"reason": reason})
        flash("Item already sent to kitchen — Void Request sent to Manager.", "warning")
    return redirect(url_for("waiter.table_order", table_id=order.table_id))

@waiter_bp.route("/item/<int:item_id>/serve", methods=["POST"])
@login_required
@role_required("waiter", "manager", "admin")
def mark_served(item_id):
    oi = db.session.get(OrderItem, item_id)
    if oi and oi.status == "ready":
        oi.status = "served"
        db.session.commit()
        flash(f"{oi.item_name_en} marked Served.", "success")
    return redirect(url_for("waiter.table_order", table_id=oi.order.table_id))

@waiter_bp.route("/order/<int:order_id>/request-bill", methods=["POST"])
@login_required
@role_required("waiter", "manager", "admin")
def request_bill(order_id):
    order = db.session.get(Order, order_id)
    if order:
        order.status = "waiting_payment"
        tbl = db.session.get(RestaurantTable, order.table_id)
        if tbl:
            tbl.status = "waiting_payment"
        db.session.commit()
        log_audit(current_user.id, "REQUEST_BILL_FOR_TABLE", "orders", order.id)
        flash("Table sent to Cashier POS for checkout.", "info")
    return redirect(url_for("waiter.dashboard"))