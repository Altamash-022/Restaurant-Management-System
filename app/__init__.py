import json
import os
from datetime import timedelta
import click
from flask import Flask, render_template, session, redirect, url_for
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash
from dotenv import load_dotenv
from app.extensions import db, migrate, login_manager

load_dotenv()
csrf = CSRFProtect()

def create_app(test_config=None):
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-fallback-key")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///rms_local.db")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(minutes=15)
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    from app import models

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(models.Staff, int(user_id))

    i18n_dir = os.path.join(os.path.dirname(__file__), "i18n")
    with open(os.path.join(i18n_dir, "en.json"), encoding="utf-8-sig") as f:
        en_dict = json.load(f)
    with open(os.path.join(i18n_dir, "bn.json"), encoding="utf-8-sig") as f:
        bn_dict = json.load(f)

    @app.context_processor
    def inject_i18n():
        lang = session.get("lang", "en")
        return {"lang": lang, "t": bn_dict if lang == "bn" else en_dict}

    from app.blueprints.auth import auth_bp
    from app.blueprints.admin import admin_bp
    from app.blueprints.manager import manager_bp
    from app.blueprints.menu import menu_bp
    from app.blueprints.tables import tables_bp
    from app.blueprints.customer import customer_bp
    from app.blueprints.waiter import waiter_bp
    from app.blueprints.kitchen import kitchen_bp
    from app.blueprints.billing import cashier_bp
    from app.blueprints.cleaning import cleaner_bp
    from app.blueprints.reports import reports_bp
    from app.blueprints.public import public_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(manager_bp)
    app.register_blueprint(menu_bp)
    app.register_blueprint(tables_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(waiter_bp)
    app.register_blueprint(kitchen_bp)
    app.register_blueprint(cashier_bp)
    app.register_blueprint(cleaner_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(public_bp)

    @app.route("/api/live-state")
    def live_state():
        from sqlalchemy import func
        o_count, o_max = db.session.query(func.count(models.Order.id), func.max(models.Order.id)).first()
        o_statuses = ",".join(
            f"{s}:{c}" for s, c in db.session.query(models.Order.status, func.count(models.Order.id))
            .group_by(models.Order.status).order_by(models.Order.status).all()
        )
        i_statuses = ",".join(
            f"{s}:{c}" for s, c in db.session.query(models.OrderItem.status, func.count(models.OrderItem.id))
            .group_by(models.OrderItem.status).order_by(models.OrderItem.status).all()
        )
        t_statuses = ",".join(
            f"{s}:{c}" for s, c in db.session.query(models.RestaurantTable.status, func.count(models.RestaurantTable.id))
            .group_by(models.RestaurantTable.status).order_by(models.RestaurantTable.status).all()
        )
        sig = f"{o_count}|{o_max}|{o_statuses}|{i_statuses}|{t_statuses}"
        return {"sig": sig}

    @app.route("/")
    def root():
        return redirect(url_for("auth.login"))

    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html"), 404

    return app