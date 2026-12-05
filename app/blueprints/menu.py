from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.models import MenuCategory, MenuItem, MenuVariant, MenuAddon
from app.utils.security import role_required, log_audit

menu_bp = Blueprint("menu", __name__, url_prefix="/manager/menu")

@menu_bp.route("/")
@login_required
@role_required("manager", "admin")
def index():
    categories = MenuCategory.query.order_by(MenuCategory.sort_order, MenuCategory.id).all()
    items = MenuItem.query.filter_by(active=True).order_by(MenuItem.category_id, MenuItem.id).all()
    return render_template("manager/menu.html", categories=categories, items=items)

@menu_bp.route("/category/create", methods=["POST"])
@login_required
@role_required("manager", "admin")
def create_category():
    name_en = request.form.get("name_en", "").strip()
    name_bn = request.form.get("name_bn", "").strip() or name_en
    sort_order = int(request.form.get("sort_order", 0) or 0)
    if not name_en:
        flash("English category name required.", "danger")
        return redirect(url_for("menu.index"))
    cat = MenuCategory(name_en=name_en, name_bn=name_bn, sort_order=sort_order)
    db.session.add(cat)
    db.session.commit()
    log_audit(current_user.id, "CREATE_MENU_CATEGORY", "menu_categories", cat.id)
    flash("Category added.", "success")
    return redirect(url_for("menu.index"))

@menu_bp.route("/item/create", methods=["POST"])
@login_required
@role_required("manager", "admin")
def create_item():
    raw_cat = request.form.get("category_id", "").strip()
    if not raw_cat.isdigit():
        flash("Please create a menu category first.", "warning")
        return redirect(url_for("menu.index"))
    cat_id = int(raw_cat)
    name_en = request.form.get("name_en", "").strip()
    name_bn = request.form.get("name_bn", "").strip() or name_en
    desc_en = request.form.get("description_en", "").strip()
    desc_bn = request.form.get("description_bn", "").strip()
    price_rupees = float(request.form.get("price_rupees", 0) or 0)
    price_paise = int(round(price_rupees * 100))

    if not name_en or price_paise <= 0:
        flash("Item name and positive price required.", "danger")
        return redirect(url_for("menu.index"))

    item = MenuItem(
        category_id=cat_id, name_en=name_en, name_bn=name_bn,
        description_en=desc_en, description_bn=desc_bn, price_paise=price_paise
    )
    db.session.add(item)
    db.session.flush()

    var_name = request.form.get("variant_en", "").strip()
    var_delta = float(request.form.get("variant_delta", 0) or 0)
    if var_name:
        db.session.add(MenuVariant(menu_item_id=item.id, name_en=var_name, name_bn=var_name, price_delta_paise=int(round(var_delta * 100))))

    addon_name = request.form.get("addon_en", "").strip()
    addon_price = float(request.form.get("addon_price", 0) or 0)
    if addon_name:
        db.session.add(MenuAddon(menu_item_id=item.id, name_en=addon_name, name_bn=addon_name, price_paise=int(round(addon_price * 100))))

    db.session.commit()
    log_audit(current_user.id, "CREATE_MENU_ITEM", "menu_items", item.id, {"price_paise": price_paise})
    flash(f"Added menu item: {name_en}.", "success")
    return redirect(url_for("menu.index"))

@menu_bp.route("/item/<int:item_id>/toggle-stock", methods=["POST"])
@login_required
@role_required("manager", "admin", "waiter")
def toggle_stock(item_id):
    item = db.session.get(MenuItem, item_id)
    if item:
        item.available = not item.available
        db.session.commit()
        log_audit(current_user.id, "TOGGLE_ITEM_AVAILABILITY", "menu_items", item.id, {"available": item.available})
        flash(f"{item.name_en} marked {'Available' if item.available else 'Sold Out'}.", "info")
    return redirect(request.referrer or url_for("menu.index"))