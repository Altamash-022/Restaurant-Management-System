import json
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, redirect, url_for, flash, Response
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash
from app.extensions import db
from app.models import Staff, StaffPin, PinResetLog, Setting, RestaurantTable, MenuCategory, MenuItem, Order
from app.utils.security import role_required, generate_six_digit_pin, send_pin_email, log_audit

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

@admin_bp.route("/")
@login_required
@role_required("admin")
def dashboard():
    managers = Staff.query.filter_by(role="manager").order_by(Staff.id.desc()).all()
    settings = {s.key: s.value for s in Setting.query.all()}
    return render_template("admin/dashboard.html", managers=managers, settings=settings)

@admin_bp.route("/managers/create", methods=["POST"])
@login_required
@role_required("admin")
def create_manager():
    name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()

    if not name or not email:
        flash("Full name and email are required.", "danger")
        return redirect(url_for("admin.dashboard"))
    if Staff.query.filter_by(email=email).first():
        flash("Email already exists in system.", "danger")
        return redirect(url_for("admin.dashboard"))

    pin = generate_six_digit_pin()
    mgr = Staff(full_name=name, email=email, phone=phone, role="manager", active=True, created_by=current_user.id)
    db.session.add(mgr)
    db.session.flush()
    db.session.add(StaffPin(staff_id=mgr.id, pin_hash=generate_password_hash(pin), set_by=current_user.id))
    db.session.commit()

    sent = send_pin_email(email, name, pin, is_reset=False)
    log_audit(current_user.id, "CREATE_MANAGER", "staff", mgr.id, {"email": email, "email_sent": sent})
    flash(f"Manager {name} created. PIN sent via email." if sent else f"Manager {name} created. Check server console for dev PIN.", "success")
    return redirect(url_for("admin.dashboard"))

@admin_bp.route("/settings", methods=["POST"])
@login_required
@role_required("admin")
def update_settings():
    keys = ["restaurant_name", "restaurant_address", "gst_percent", "service_charge_percent", "upi_id"]
    for k in keys:
        val = request.form.get(k, "").strip()
        row = db.session.get(Setting, k)
        if row:
            row.value = val
            row.updated_by = current_user.id
        else:
            db.session.add(Setting(key=k, value=val, updated_by=current_user.id))
    db.session.commit()
    log_audit(current_user.id, "UPDATE_SYSTEM_SETTINGS", "settings", "global")
    flash("System settings updated.", "success")
    return redirect(url_for("admin.dashboard"))

@admin_bp.route("/backup")
@login_required
@role_required("admin")
def download_backup():
    payload = {
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "staff": [{"id": s.id, "name": s.full_name, "email": s.email, "role": s.role, "active": s.active} for s in Staff.query.all()],
        "tables": [{"id": t.id, "name": t.name, "seats": t.seats, "status": t.status} for t in RestaurantTable.query.all()],
        "categories": [{"id": c.id, "name_en": c.name_en, "name_bn": c.name_bn} for c in MenuCategory.query.all()],
        "menu_items": [{"id": m.id, "name_en": m.name_en, "price_paise": m.price_paise, "available": m.available} for m in MenuItem.query.all()],
        "orders_count": Order.query.count(),
        "settings": {s.key: s.value for s in Setting.query.all()}
    }
    log_audit(current_user.id, "DOWNLOAD_DB_BACKUP", "system", "json")
    return Response(
        json.dumps(payload, indent=2, ensure_ascii=False),
        mimetype="application/json",
        headers={"Content-Disposition": "attachment;filename=rms_backup.json"}
    )