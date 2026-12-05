from datetime import datetime, timezone
from flask_login import UserMixin
from app.extensions import db

def utcnow():
    return datetime.now(timezone.utc)

# 1. staff
class Staff(UserMixin, db.Model):
    __tablename__ = "staff"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(20), nullable=True)
    role = db.Column(db.String(30), nullable=False)  # admin, manager, cashier, waiter, kitchen, cleaner
    active = db.Column(db.Boolean, default=True, nullable=False)
    preferred_lang = db.Column(db.String(5), default="en", nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    dismissed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    pin_record = db.relationship(
        "StaffPin",
        foreign_keys="[StaffPin.staff_id]",
        backref="staff",
        uselist=False,
        cascade="all, delete-orphan"
    )

    @property
    def is_active(self):
        return self.active

# 2. staff_pins
class StaffPin(db.Model):
    __tablename__ = "staff_pins"
    staff_id = db.Column(db.Integer, db.ForeignKey("staff.id"), primary_key=True)
    pin_hash = db.Column(db.String(255), nullable=False)
    failed_attempts = db.Column(db.Integer, default=0, nullable=False)
    locked_until = db.Column(db.DateTime(timezone=True), nullable=True)
    set_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    set_by = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=True)

# 3. pin_reset_log
class PinResetLog(db.Model):
    __tablename__ = "pin_reset_log"
    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=False)
    reset_by = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

# 4. cleaning_tasks
class CleaningTask(db.Model):
    __tablename__ = "cleaning_tasks"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)

# 5. cleaning_log
class CleaningLog(db.Model):
    __tablename__ = "cleaning_log"
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("cleaning_tasks.id"), nullable=False)
    done_by = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=False)
    done_on = db.Column(db.Date, nullable=False, index=True)
    done_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

# 6. restaurant_tables
class RestaurantTable(db.Model):
    __tablename__ = "restaurant_tables"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    seats = db.Column(db.Integer, default=4, nullable=False)
    status = db.Column(db.String(30), default="free", nullable=False)  # free, occupied, waiting_payment, cleaning
    qr_token = db.Column(db.String(128), unique=True, nullable=False, index=True)
    qr_token_version = db.Column(db.Integer, default=1, nullable=False)
    active_waiter_id = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=True)

# 7. menu_categories
class MenuCategory(db.Model):
    __tablename__ = "menu_categories"
    id = db.Column(db.Integer, primary_key=True)
    name_en = db.Column(db.String(100), nullable=False)
    name_bn = db.Column(db.String(100), nullable=False)
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    items = db.relationship("MenuItem", backref="category", lazy=True)

# 8. menu_items
class MenuItem(db.Model):
    __tablename__ = "menu_items"
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("menu_categories.id"), nullable=False)
    name_en = db.Column(db.String(120), nullable=False)
    name_bn = db.Column(db.String(120), nullable=False)
    description_en = db.Column(db.Text, nullable=True)
    description_bn = db.Column(db.Text, nullable=True)
    price_paise = db.Column(db.Integer, nullable=False)
    image_url = db.Column(db.String(255), nullable=True)
    available = db.Column(db.Boolean, default=True, nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    variants = db.relationship("MenuVariant", backref="item", lazy=True, cascade="all, delete-orphan")
    addons = db.relationship("MenuAddon", backref="item", lazy=True, cascade="all, delete-orphan")

# 9. menu_variants
class MenuVariant(db.Model):
    __tablename__ = "menu_variants"
    id = db.Column(db.Integer, primary_key=True)
    menu_item_id = db.Column(db.Integer, db.ForeignKey("menu_items.id"), nullable=False)
    name_en = db.Column(db.String(80), nullable=False)
    name_bn = db.Column(db.String(80), nullable=False)
    price_delta_paise = db.Column(db.Integer, default=0, nullable=False)

# 10. menu_addons
class MenuAddon(db.Model):
    __tablename__ = "menu_addons"
    id = db.Column(db.Integer, primary_key=True)
    menu_item_id = db.Column(db.Integer, db.ForeignKey("menu_items.id"), nullable=False)
    name_en = db.Column(db.String(80), nullable=False)
    name_bn = db.Column(db.String(80), nullable=False)
    price_paise = db.Column(db.Integer, default=0, nullable=False)

# 11. orders
class Order(db.Model):
    __tablename__ = "orders"
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(30), unique=True, nullable=False, index=True)
    table_id = db.Column(db.Integer, db.ForeignKey("restaurant_tables.id"), nullable=False, index=True)
    source = db.Column(db.String(20), nullable=False)  # waiter, qr
    status = db.Column(db.String(30), default="open", nullable=False, index=True)
    discount_percent = db.Column(db.Integer, default=0, nullable=False)
    discount_paise = db.Column(db.Integer, default=0, nullable=False)
    subtotal_paise = db.Column(db.Integer, default=0, nullable=False)
    gst_paise = db.Column(db.Integer, default=0, nullable=False)
    service_charge_paise = db.Column(db.Integer, default=0, nullable=False)
    total_paise = db.Column(db.Integer, default=0, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    closed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    items = db.relationship("OrderItem", backref="order", lazy=True, cascade="all, delete-orphan")
    payments = db.relationship("Payment", backref="order", lazy=True)

# 12. order_items
class OrderItem(db.Model):
    __tablename__ = "order_items"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False, index=True)
    menu_item_id = db.Column(db.Integer, db.ForeignKey("menu_items.id"), nullable=True)
    item_name_en = db.Column(db.String(120), nullable=False)
    item_name_bn = db.Column(db.String(120), nullable=False)
    variant_name = db.Column(db.String(80), nullable=True)
    addons_json = db.Column(db.JSON, default=list, nullable=False)
    quantity = db.Column(db.Integer, default=1, nullable=False)
    unit_price_paise = db.Column(db.Integer, nullable=False)
    notes = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(25), default="added", nullable=False, index=True)
    sent_at = db.Column(db.DateTime(timezone=True), nullable=True)

# 13. void_requests
class VoidRequest(db.Model):
    __tablename__ = "void_requests"
    id = db.Column(db.Integer, primary_key=True)
    order_item_id = db.Column(db.Integer, db.ForeignKey("order_items.id"), nullable=False)
    requested_by = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(20), default="pending", nullable=False)
    decided_by = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=True)
    decided_at = db.Column(db.DateTime(timezone=True), nullable=True)

# 14. discount_requests
class DiscountRequest(db.Model):
    __tablename__ = "discount_requests"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)
    requested_by = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=False)
    percent = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(20), default="pending", nullable=False)
    decided_by = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=True)
    decided_at = db.Column(db.DateTime(timezone=True), nullable=True)

# 15. shifts
class Shift(db.Model):
    __tablename__ = "shifts"
    id = db.Column(db.Integer, primary_key=True)
    cashier_id = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=False)
    opening_cash_paise = db.Column(db.Integer, default=0, nullable=False)
    expected_cash_paise = db.Column(db.Integer, default=0, nullable=False)
    counted_cash_paise = db.Column(db.Integer, nullable=True)
    opened_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    closed_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)

# 16. payments
class Payment(db.Model):
    __tablename__ = "payments"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)
    shift_id = db.Column(db.Integer, db.ForeignKey("shifts.id"), nullable=True)
    method = db.Column(db.String(20), nullable=False)  # cash, upi
    amount_paise = db.Column(db.Integer, nullable=False)
    tendered_paise = db.Column(db.Integer, nullable=True)
    upi_txn_id = db.Column(db.String(100), unique=True, nullable=True, index=True)
    status = db.Column(db.String(25), default="verified", nullable=False)
    verified_by = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

# 17. settings
class Setting(db.Model):
    __tablename__ = "settings"
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, nullable=False)
    updated_by = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=True)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

# 18. audit_log
class AuditLog(db.Model):
    __tablename__ = "audit_log"
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("staff.id"), nullable=True)
    action = db.Column(db.String(80), nullable=False, index=True)
    target_type = db.Column(db.String(50), nullable=True)
    target_id = db.Column(db.String(50), nullable=True)
    details_json = db.Column(db.JSON, default=dict, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)