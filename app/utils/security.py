import os
import secrets
import smtplib
from email.message import EmailMessage
from functools import wraps
from flask import abort
from flask_login import current_user
from app.extensions import db
from app.models import AuditLog

def generate_six_digit_pin() -> str:
    return f"{secrets.randbelow(1000000):06d}"

def log_audit(actor_id, action: str, target_type: str = None, target_id: str = None, details: dict = None):
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        details_json=details or {}
    )
    db.session.add(entry)
    db.session.commit()

def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if current_user.role not in allowed_roles:
                abort(403)
            return f(*args, **kwargs)
        return wrapped
    return decorator

def send_pin_email(to_email: str, full_name: str, pin: str, is_reset: bool = False) -> bool:
    smtp_host = os.getenv("SMTP_HOST", "")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_pass = os.getenv("SMTP_PASS", "")
    sender = os.getenv("SMTP_SENDER", smtp_user or "noreply@rms.local")

    subject = "RMS Security PIN Reset" if is_reset else "Welcome to RMS — Your Staff Login PIN"
    body = (
        f"Hello {full_name},\n\n"
        f"Your {'new ' if is_reset else ''}6-digit RMS login PIN is: {pin}\n\n"
        "Keep this PIN confidential. Do not share it with anyone.\n"
        "- RMS Security System"
    )

    if not smtp_host or not smtp_user or not smtp_pass:
        print(f"[DEV EMAIL FALLBACK] To: {to_email} | Subject: {subject} | PIN: {pin}")
        return False

    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = to_email
        msg.set_content(body)

        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True
    except Exception as exc:
        print(f"[SMTP ERROR] Failed sending email to {to_email}: {exc}")
        return False