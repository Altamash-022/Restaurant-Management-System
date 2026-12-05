from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.models import OrderItem
from app.utils.security import role_required, log_audit

kitchen_bp = Blueprint("kitchen", __name__, url_prefix="/kitchen")

@kitchen_bp.route("/")
@login_required
@role_required("kitchen", "manager", "admin")
def dashboard():
    new_items = OrderItem.query.filter_by(status="sent").order_by(OrderItem.sent_at, OrderItem.id).all()
    prep_items = OrderItem.query.filter_by(status="preparing").order_by(OrderItem.sent_at, OrderItem.id).all()
    ready_items = OrderItem.query.filter_by(status="ready").order_by(OrderItem.id.desc()).limit(25).all()
    return render_template("kitchen/queue.html", new_items=new_items, prep_items=prep_items, ready_items=ready_items)

@kitchen_bp.route("/item/<int:item_id>/advance", methods=["POST"])
@login_required
@role_required("kitchen", "manager", "admin")
def advance_item(item_id):
    oi = db.session.get(OrderItem, item_id)
    if oi:
        if oi.status == "sent":
            oi.status = "preparing"
        elif oi.status == "preparing":
            oi.status = "ready"
        db.session.commit()
        log_audit(current_user.id, "KDS_ITEM_STATUS_UPDATE", "order_items", oi.id, {"status": oi.status})
    return redirect(url_for("kitchen.dashboard"))