import secrets
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash
from app.extensions import db
from app.models import (
    Staff, StaffPin, RestaurantTable, Order, AuditLog,
    Shift, Payment, VoidRequest, DiscountRequest, CleaningLog
)
from app.utils.security import role_required, log_audit, send_pin_email

manager_bp = Blueprint("manager", __name__, url_prefix="/manager")

@manager_bp.route("/")
@login_required
@role_required("manager", "admin")
def dashboard():
    staff_list = Staff.query.order_by(Staff.id.asc()).all()
    active_orders = Order.query.filter(
        Order.status.in_(["pending_confirmation", "open", "waiting_payment"])
    ).count()
    free_tables = RestaurantTable.query.filter_by(status="free").count()
    return render_template(
        "manager/dashboard.html",
        staff_list=staff_list,
        active_orders=active_orders,
        free_tables=free_tables
    )

@manager_bp.route("/staff/create", methods=["POST"])
@login_required
@role_required("manager", "admin")
def create_staff():
    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    role = request.form.get("role", "waiter").strip()

    allowed_roles = ["manager", "cashier", "waiter", "kitchen", "cleaner"]
    if current_user.role == "admin":
        allowed_roles.append("admin")

    if role not in allowed_roles:
        flash("You do not have permission to assign that role.", "danger")
        return redirect(url_for("manager.dashboard"))

    if not full_name or not email:
        flash("Full name and email are required.", "danger")
        return redirect(url_for("manager.dashboard"))

    if Staff.query.filter_by(email=email).first():
        flash("A staff account with that email already exists.", "warning")
        return redirect(url_for("manager.dashboard"))

    raw_pin = f"{secrets.randbelow(900000) + 100000}"
    staff = Staff(full_name=full_name, email=email, role=role, active=True)
    db.session.add(staff)
    db.session.flush()

    pin_rec = StaffPin(
        staff_id=staff.id,
        pin_hash=generate_password_hash(raw_pin),
        set_by=current_user.id
    )
    db.session.add(pin_rec)
    db.session.commit()

    send_pin_email(email, full_name, raw_pin)
    log_audit(current_user.id, "CREATE_STAFF", "staff", staff.id, {"role": role, "email": email})
    flash(f"Added {full_name} ({role}). Initial PIN: {raw_pin}", "success")
    return redirect(url_for("manager.dashboard"))

@manager_bp.route("/staff/<int:staff_id>/reset-pin", methods=["POST"])
@login_required
@role_required("manager", "admin")
def reset_staff_pin(staff_id):
    staff = db.session.get(Staff, staff_id)
    if not staff:
        flash("Staff member not found.", "danger")
        return redirect(url_for("manager.dashboard"))

    if staff.role == "admin" and current_user.role != "admin":
        flash("Only an Admin can reset another Admin's PIN.", "danger")
        return redirect(url_for("manager.dashboard"))

    raw_pin = f"{secrets.randbelow(900000) + 100000}"
    if staff.pin_record:
        staff.pin_record.pin_hash = generate_password_hash(raw_pin)
        staff.pin_record.failed_attempts = 0
        staff.pin_record.locked_until = None
        staff.pin_record.set_by = current_user.id
    else:
        db.session.add(StaffPin(staff_id=staff.id, pin_hash=generate_password_hash(raw_pin), set_by=current_user.id))

    db.session.commit()
    send_pin_email(staff.email, staff.full_name, raw_pin)
    log_audit(current_user.id, "RESET_STAFF_PIN", "staff", staff.id)
    flash(f"New PIN for {staff.full_name}: {raw_pin}", "info")
    return redirect(url_for("manager.dashboard"))

@manager_bp.route("/staff/<int:staff_id>/toggle", methods=["POST"])
@login_required
@role_required("manager", "admin")
def toggle_staff(staff_id):
    staff = db.session.get(Staff, staff_id)
    if not staff or staff.id == current_user.id:
        flash("Cannot deactivate your own account.", "warning")
        return redirect(url_for("manager.dashboard"))

    if staff.role == "admin" and current_user.role != "admin":
        flash("Only an Admin can modify another Admin.", "danger")
        return redirect(url_for("manager.dashboard"))

    staff.active = not staff.active
    db.session.commit()
    log_audit(current_user.id, "TOGGLE_STAFF_ACTIVE", "staff", staff.id, {"active": staff.active})
    flash(f"{staff.full_name} is now {'Active' if staff.active else 'Dismissed/Inactive'}.", "info")
    return redirect(url_for("manager.dashboard"))

@manager_bp.route("/staff/<int:staff_id>/delete", methods=["POST"])
@login_required
@role_required("manager", "admin")
def delete_staff(staff_id):
    staff = db.session.get(Staff, staff_id)
    if not staff or staff.id == current_user.id:
        flash("Cannot delete your own account.", "danger")
        return redirect(url_for("manager.dashboard"))

    if staff.role == "admin" and current_user.role != "admin":
        flash("Only an Admin can delete an Admin account.", "danger")
        return redirect(url_for("manager.dashboard"))

    if staff.active:
        flash("Dismiss the employee first before permanently deleting their account.", "warning")
        return redirect(url_for("manager.dashboard"))

    if Shift.query.filter_by(cashier_id=staff.id, closed_at=None).first():
        flash("Cannot delete employee with an open cashier shift.", "danger")
        return redirect(url_for("manager.dashboard"))

    # Detach all foreign keys referencing staff.id dynamically so historical records remain intact
    StaffPin.query.filter_by(staff_id=staff.id).delete()
    for mapper in db.Model.registry.mappers:
        cls = mapper.class_
        if cls is Staff:
            continue
        for col in mapper.columns:
            if any(fk.column.table.name == "staff" for fk in col.foreign_keys):
                if col.nullable:
                    db.session.query(cls).filter(col == staff.id).update({col.key: None}, synchronize_session=False)
                else:
                    db.session.query(cls).filter(col == staff.id).delete(synchronize_session=False)

    deleted_name = staff.full_name
    deleted_email = staff.email
    db.session.delete(staff)
    db.session.commit()

    log_audit(current_user.id, "PERMANENT_DELETE_STAFF", "staff", staff_id, {"name": deleted_name, "email": deleted_email})
    flash(f"Permanently deleted {deleted_name} ({deleted_email}). They can now be re-added fresh if rehired.", "success")
    return redirect(url_for("manager.dashboard"))

@manager_bp.route("/audit-logs")
@login_required
@role_required("manager", "admin")
def audit_logs():
    logs = AuditLog.query.order_by(AuditLog.id.desc()).limit(100).all()
    return render_template("manager/audit_logs.html", logs=logs)