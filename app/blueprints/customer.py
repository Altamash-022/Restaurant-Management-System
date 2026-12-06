from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort
from app.extensions import db
from app.models import RestaurantTable, MenuCategory, MenuItem, MenuVariant, MenuAddon, Order, OrderItem, Setting
from app.utils.money import recalculate_order, generate_order_number
from app.utils.security import log_audit

customer_bp = Blueprint("customer", __name__)

def get_valid_table(token: str) -> RestaurantTable:
    if not token or token.startswith("REVOKED:"):
        from flask import make_response
        abort(make_response(render_template("errors/invalid_qr.html"), 404))
    tbl = RestaurantTable.query.filter_by(qr_token=token).first()
    if not tbl:
        from flask import make_response
        abort(make_response(render_template("errors/invalid_qr.html"), 404))
    return tbl

@customer_bp.route("/t/<token>")
def welcome(token):
    tbl = get_valid_table(token)
    rest_name = db.session.get(Setting, "restaurant_name")
    active_order = Order.query.filter(
        Order.table_id == tbl.id,
        Order.status.in_(["pending_confirmation", "open", "waiting_payment"])
    ).first()
    return render_template(
        "customer/welcome.html",
        table=tbl,
        restaurant_name=rest_name.value if rest_name else "RMS Restaurant",
        active_order=active_order
    )

@customer_bp.route("/t/<token>/menu")
def menu(token):
    tbl = get_valid_table(token)
    categories = MenuCategory.query.order_by(MenuCategory.sort_order, MenuCategory.id).all()
    cart = session.get(f"cart_{tbl.id}", [])
    cart_count = sum(c["qty"] for c in cart)
    return render_template("customer/menu.html", table=tbl, categories=categories, cart_count=cart_count)

@customer_bp.route("/t/<token>/cart/add", methods=["POST"])
def add_to_cart(token):
    tbl = get_valid_table(token)
    item_id = int(request.form.get("menu_item_id"))
    qty = max(1, int(request.form.get("quantity", 1)))
    variant_id = request.form.get("variant_id")
    addon_ids = request.form.getlist("addon_ids")
    notes = request.form.get("notes", "").strip()[:200]

    item = db.session.get(MenuItem, item_id)
    if not item or not item.available or not item.active:
        flash("Sorry, this item is currently sold out.", "warning")
        return redirect(url_for("customer.menu", token=token))

    unit_price = item.price_paise
    variant_name = None
    if variant_id:
        var = db.session.get(MenuVariant, int(variant_id))
        if var and var.menu_item_id == item.id:
            unit_price += var.price_delta_paise
            variant_name = var.name_en

    addons_list = []
    for aid in addon_ids:
        ad = db.session.get(MenuAddon, int(aid))
        if ad and ad.menu_item_id == item.id:
            unit_price += ad.price_paise
            addons_list.append({"name": ad.name_en, "price_paise": ad.price_paise})

    key = f"cart_{tbl.id}"
    cart = session.get(key, [])
    cart.append({
        "menu_item_id": item.id,
        "name_en": item.name_en,
        "name_bn": item.name_bn,
        "variant_name": variant_name,
        "addons": addons_list,
        "qty": qty,
        "unit_price_paise": unit_price,
        "notes": notes
    })
    session[key] = cart
    flash(f"Added {item.name_en} to your order.", "success")
    return redirect(url_for("customer.menu", token=token))

@customer_bp.route("/t/<token>/cart/remove/<int:index>", methods=["POST"])
def remove_cart_item(token, index):
    tbl = get_valid_table(token)
    key = f"cart_{tbl.id}"
    cart = session.get(key, [])
    if 0 <= index < len(cart):
        removed = cart.pop(index)
        session[key] = cart
        flash(f"Removed {removed['name_en']} from cart.", "info")
    return redirect(url_for("customer.cart", token=token))

@customer_bp.route("/t/<token>/cart", methods=["GET", "POST"])
def cart(token):
    tbl = get_valid_table(token)
    key = f"cart_{tbl.id}"
    cart_items = session.get(key, [])

    if request.method == "POST":
        action = request.form.get("action")
        if action == "clear":
            session[key] = []
            return redirect(url_for("customer.cart", token=token))

        if not cart_items:
            flash("Your cart is empty.", "warning")
            return redirect(url_for("customer.menu", token=token))

        order = Order.query.filter(
            Order.table_id == tbl.id,
            Order.status.in_(["pending_confirmation", "open"])
        ).first()

        if not order:
            order = Order(
                order_number=generate_order_number(),
                table_id=tbl.id,
                source="qr",
                status="pending_confirmation"
            )
            db.session.add(order)
            db.session.flush()
            tbl.status = "occupied"

        for entry in cart_items:
            db.session.add(OrderItem(
                order_id=order.id,
                menu_item_id=entry["menu_item_id"],
                item_name_en=entry["name_en"],
                item_name_bn=entry["name_bn"],
                variant_name=entry["variant_name"],
                addons_json=entry["addons"],
                quantity=entry["qty"],
                unit_price_paise=entry["unit_price_paise"],
                notes=entry["notes"],
                status="added"
            ))

        db.session.flush()
        recalculate_order(order)
        db.session.commit()
        session[key] = []
        log_audit(None, "CUSTOMER_QR_ORDER_SUBMITTED", "orders", order.id, {"table": tbl.name})
        flash("Order sent! Waiter will confirm it to the kitchen shortly.", "success")
        return redirect(url_for("customer.status", token=token))

    subtotal_paise = sum(c["unit_price_paise"] * c["qty"] for c in cart_items)
    return render_template("customer/cart.html", table=tbl, cart_items=cart_items, subtotal_paise=subtotal_paise)

@customer_bp.route("/t/<token>/order-item/<int:item_id>/cancel", methods=["POST"])
def cancel_order_item(token, item_id):
    tbl = get_valid_table(token)
    oi = db.session.get(OrderItem, item_id)
    if not oi or oi.order.table_id != tbl.id:
        abort(404)

    if oi.status != "added":
        flash("This item has already been sent to the kitchen. Please ask your waiter to void it.", "warning")
        return redirect(url_for("customer.status", token=token))

    order = oi.order
    oi.status = "voided"
    recalculate_order(order)

    remaining_active = [i for i in order.items if i.status != "voided"]
    if not remaining_active and order.status == "pending_confirmation":
        order.status = "cancelled"
        tbl.status = "free"

    db.session.commit()
    log_audit(None, "CUSTOMER_CANCELLED_UNSENT_ITEM", "order_items", oi.id, {"table": tbl.name})
    flash(f"Cancelled {oi.item_name_en}.", "info")
    return redirect(url_for("customer.status", token=token))

@customer_bp.route("/t/<token>/status")
def status(token):
    tbl = get_valid_table(token)
    order = Order.query.filter(
        Order.table_id == tbl.id,
        Order.status != "cancelled"
    ).order_by(Order.id.desc()).first()
    return render_template("customer/status.html", table=tbl, order=order)