from flask import Blueprint, render_template
from flask_login import login_required
from app.utils.security import role_required

def make_stub_bp(name, role_name):
    bp = Blueprint(name, __name__, url_prefix=f"/{name}")

    @bp.route("/")
    @login_required
    @role_required(role_name, "admin")
    def dashboard():
        return render_template("role_stub.html", role_title=role_name.capitalize())

    return bp

admin_bp = make_stub_bp("admin", "admin")
manager_bp = make_stub_bp("manager", "manager")
cashier_bp = make_stub_bp("cashier", "cashier")
waiter_bp = make_stub_bp("waiter", "waiter")
kitchen_bp = make_stub_bp("kitchen", "kitchen")
cleaner_bp = make_stub_bp("cleaner", "cleaner")