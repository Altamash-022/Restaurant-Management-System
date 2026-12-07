from datetime import date
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.extensions import db
from app.models import CleaningTask, CleaningLog, RestaurantTable
from app.utils.security import role_required, log_audit

cleaner_bp = Blueprint("cleaner", __name__, url_prefix="/cleaner")

@cleaner_bp.route("/")
@login_required
@role_required("cleaner", "manager", "admin")
def dashboard():
    today = date.today()
    tasks = CleaningTask.query.filter_by(active=True).order_by(CleaningTask.id).all()
    done_today = {
        log.task_id: log for log in CleaningLog.query.filter_by(done_on=today).all()
    }
    dirty_tables = RestaurantTable.query.filter_by(status="cleaning").order_by(RestaurantTable.id).all()
    return render_template("cleaner/checklist.html", tasks=tasks, done_today=done_today, dirty_tables=dirty_tables, today=today)

@cleaner_bp.route("/tasks/create", methods=["POST"])
@login_required
@role_required("manager", "admin")
def create_task():
    title = request.form.get("title", "").strip()
    if title:
        db.session.add(CleaningTask(title=title, active=True))
        db.session.commit()
        flash("Daily hygiene task added.", "success")
    return redirect(url_for("cleaner.dashboard"))

@cleaner_bp.route("/tasks/<int:task_id>/complete", methods=["POST"])
@login_required
@role_required("cleaner", "manager", "admin")
def complete_task(task_id):
    today = date.today()
    exists = CleaningLog.query.filter_by(task_id=task_id, done_on=today).first()
    if not exists:
        db.session.add(CleaningLog(task_id=task_id, done_by=current_user.id, done_on=today))
        db.session.commit()
        log_audit(current_user.id, "COMPLETE_HYGIENE_TASK", "cleaning_tasks", task_id)
        flash("Hygiene task logged!", "success")
    return redirect(url_for("cleaner.dashboard"))

@cleaner_bp.route("/tasks/<int:task_id>/delete", methods=["POST"])
@login_required
@role_required("cleaner", "manager", "admin")
def delete_task(task_id):
    task = db.session.get(CleaningTask, task_id)
    if task:
        task.active = False
        db.session.commit()
        log_audit(current_user.id, "DELETE_HYGIENE_TASK", "cleaning_tasks", task_id, {"title": task.title})
        flash(f"Deleted hygiene task: {task.title}", "info")
    return redirect(url_for("cleaner.dashboard"))

@cleaner_bp.route("/table/<int:table_id>/sanitized", methods=["POST"])
@login_required
@role_required("cleaner", "manager", "admin")
def mark_table_clean(table_id):
    tbl = db.session.get(RestaurantTable, table_id)
    if tbl and tbl.status == "cleaning":
        tbl.status = "free"
        db.session.commit()
        log_audit(current_user.id, "TABLE_SANITIZED_FREE", "restaurant_tables", tbl.id)
        flash(f"{tbl.name} sanitized and marked FREE for guests.", "success")
    return redirect(url_for("cleaner.dashboard"))
