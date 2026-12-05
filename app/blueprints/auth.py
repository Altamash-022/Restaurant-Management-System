from datetime import datetime, timedelta, timezone
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import check_password_hash
from app.extensions import db
from app.models import Staff
from app.utils.security import log_audit

auth_bp = Blueprint("auth", __name__)

ROLE_HOME = {
    "admin": "admin.dashboard",
    "manager": "manager.dashboard",
    "cashier": "cashier.dashboard",
    "waiter": "waiter.dashboard",
    "kitchen": "kitchen.dashboard",
    "cleaner": "cleaner.dashboard",
}

@auth_bp.route("/set-lang/<lang>")
def set_lang(lang):
    if lang in ("en", "bn"):
        session["lang"] = lang
        if current_user.is_authenticated:
            current_user.preferred_lang = lang
            db.session.commit()
    return redirect(request.referrer or url_for("auth.login"))

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for(ROLE_HOME.get(current_user.role, "auth.login")))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        pin = request.form.get("pin", "").strip()

        if not email or len(pin) != 6 or not pin.isdigit():
            flash("Enter a valid email and 6-digit numeric PIN.", "danger")
            return render_template("auth/login.html")

        staff = Staff.query.filter_by(email=email).first()
        if not staff:
            flash("Invalid email or PIN.", "danger")
            return render_template("auth/login.html")

        if not staff.active:
            log_audit(staff.id, "LOGIN_BLOCKED_DISMISSED", "staff", staff.id)
            flash("Access removed. Contact your Administrator.", "danger")
            return render_template("auth/login.html")

        pin_rec = staff.pin_record
        if not pin_rec:
            flash("PIN not configured. Ask Manager/Admin to reset PIN.", "danger")
            return render_template("auth/login.html")

        now = datetime.now(timezone.utc)
        if pin_rec.locked_until:
            locked_until = pin_rec.locked_until
            if locked_until.tzinfo is None:
                locked_until = locked_until.replace(tzinfo=timezone.utc)
            if locked_until > now:
                remaining_sec = int((locked_until - now).total_seconds())
                return render_template("auth/locked.html", remaining_sec=remaining_sec)
            else:
                pin_rec.locked_until = None
                pin_rec.failed_attempts = 0
                db.session.commit()

        if not check_password_hash(pin_rec.pin_hash, pin):
            pin_rec.failed_attempts += 1
            if pin_rec.failed_attempts >= 5:
                pin_rec.locked_until = now + timedelta(minutes=10)
                db.session.commit()
                log_audit(staff.id, "ACCOUNT_LOCKED_5_FAILS", "staff", staff.id)
                return render_template("auth/locked.html", remaining_sec=600)
            db.session.commit()
            attempts_left = 5 - pin_rec.failed_attempts
            flash(f"Incorrect PIN. {attempts_left} attempt(s) remaining before 10-minute lockout.", "danger")
            return render_template("auth/login.html")

        pin_rec.failed_attempts = 0
        pin_rec.locked_until = None
        db.session.commit()

        session.permanent = True
        session["lang"] = staff.preferred_lang or "en"
        login_user(staff)
        log_audit(staff.id, "STAFF_LOGIN_SUCCESS", "staff", staff.id)
        return redirect(url_for(ROLE_HOME.get(staff.role, "auth.login")))

    return render_template("auth/login.html")

@auth_bp.route("/forgot-pin")
def forgot_pin():
    return render_template("auth/forgot_pin.html")

@auth_bp.route("/logout")
@login_required
def logout():
    log_audit(current_user.id, "STAFF_LOGOUT", "staff", current_user.id)
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))