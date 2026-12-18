from datetime import datetime, date
from flask_login import UserMixin
from database import db, login_manager
from werkzeug.security import generate_password_hash, check_password_hash

EGGS_PER_CRATE = 30


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    full_name = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(20))
    role = db.Column(db.String(20), default='worker')  # security, worker, supervisor, admin
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def is_admin(self):
        return self.role == 'admin'

    def is_manager_or_above(self):
        return self.role in ('admin', 'supervisor')


@login_manager.user_loader
def load_user(user_id):
    user = User.query.get(int(user_id))
    return user if user and user.is_active else None


class Poultry(db.Model):
    __tablename__ = 'poultry'
    id = db.Column(db.Integer, primary_key=True)
    bird_type = db.Column(db.String(50), nullable=False)
    breed = db.Column(db.String(100))
    batch_name = db.Column(db.String(100), nullable=False)
    quantity = db.Column(db.Integer, default=0)
    age_weeks = db.Column(db.Integer)  # kept for legacy; prefer calculated_age_weeks
    avg_weight_kg = db.Column(db.Float)
    unit_price = db.Column(db.Float)
    housing = db.Column(db.String(100))
    status = db.Column(db.String(20), default='Active')
    date_acquired = db.Column(db.Date, default=date.today)  # arrival date on farm
    notes = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def calculated_age_days(self):
        if not self.date_acquired:
            return None
        return (date.today() - self.date_acquired).days

    @property
    def calculated_age_weeks(self):
        days = self.calculated_age_days
        if days is None:
            return None
        return days // 7

    @property
    def age_display(self):
        """Human-readable age from arrival date."""
        days = self.calculated_age_days
        if days is None:
            return '—'
        weeks = days // 7
        rem = days % 7
        if weeks == 0:
            return f'{days} day{"s" if days != 1 else ""}'
        if rem == 0:
            return f'{weeks} week{"s" if weeks != 1 else ""}'
        return f'{weeks}w {rem}d'


class Livestock(db.Model):
    __tablename__ = 'livestock'
    id = db.Column(db.Integer, primary_key=True)
    animal_type = db.Column(db.String(50), nullable=False)
    breed = db.Column(db.String(100))
    tag_id = db.Column(db.String(50), unique=True)
    batch_name = db.Column(db.String(100))
    quantity = db.Column(db.Integer, default=1)
    gender = db.Column(db.String(10))
    age_months = db.Column(db.Integer)
    weight_kg = db.Column(db.Float)
    unit_price = db.Column(db.Float)
    health_status = db.Column(db.String(50), default='Healthy')
    housing = db.Column(db.String(100))
    status = db.Column(db.String(20), default='Available')
    date_acquired = db.Column(db.Date, default=date.today)
    notes = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class EggInventory(db.Model):
    __tablename__ = 'egg_inventory'
    id = db.Column(db.Integer, primary_key=True)
    egg_type = db.Column(db.String(50), nullable=False, default='Chicken')
    grade = db.Column(db.String(50))
    source_batch = db.Column(db.String(100))
    crates_in_stock = db.Column(db.Integer, default=0)
    loose_eggs = db.Column(db.Integer, default=0)
    price_per_crate = db.Column(db.Float)
    price_per_egg = db.Column(db.Float)
    reorder_level = db.Column(db.Integer, default=10)
    collection_date = db.Column(db.Date, default=date.today)
    status = db.Column(db.String(20), default='Available')
    notes = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def total_eggs(self):
        return (self.crates_in_stock or 0) * EGGS_PER_CRATE + (self.loose_eggs or 0)


class EggCollection(db.Model):
    __tablename__ = 'egg_collections'
    id = db.Column(db.Integer, primary_key=True)
    collection_date = db.Column(db.Date, default=date.today, index=True)
    good_eggs = db.Column(db.Integer, default=0)
    broken_eggs = db.Column(db.Integer, default=0)
    soft_shell = db.Column(db.Integer, default=0)
    source_batch = db.Column(db.String(100))
    collected_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    notes = db.Column(db.Text)
    source_log_id = db.Column(db.Integer, unique=True, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def total(self):
        return (self.good_eggs or 0) + (self.broken_eggs or 0) + (self.soft_shell or 0)


class FeedInventory(db.Model):
    __tablename__ = 'feed_inventory'
    id = db.Column(db.Integer, primary_key=True)
    feed_name = db.Column(db.String(100), nullable=False)
    feed_category = db.Column(db.String(50))
    quantity_in_stock = db.Column(db.Float, default=0)
    unit = db.Column(db.String(30), default='bags')
    unit_cost = db.Column(db.Float)
    reorder_level = db.Column(db.Float, default=10)
    supplier = db.Column(db.String(150))
    date_received = db.Column(db.Date, default=date.today)
    notes = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class FeedLog(db.Model):
    __tablename__ = 'feed_logs'
    id = db.Column(db.Integer, primary_key=True)
    feed_id = db.Column(db.Integer, db.ForeignKey('feed_inventory.id'))
    quantity_given = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String(30), default='bags')
    animal_type = db.Column(db.String(50))
    date_given = db.Column(db.Date, default=date.today)
    fed_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    notes = db.Column(db.Text)
    source_log_id = db.Column(db.Integer, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    feed = db.relationship('FeedInventory', backref='logs')


class Sale(db.Model):
    __tablename__ = 'sales'
    id = db.Column(db.Integer, primary_key=True)
    sale_type = db.Column(db.String(30), nullable=False)  # eggs, poultry, livestock
    item_description = db.Column(db.String(200), nullable=False)
    quantity = db.Column(db.Float, nullable=False)
    unit_price = db.Column(db.Float, nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    discount = db.Column(db.Float, default=0)
    final_amount = db.Column(db.Float, nullable=False)
    customer_name = db.Column(db.String(150))
    customer_phone = db.Column(db.String(20))
    payment_method = db.Column(db.String(30), default='Cash')
    payment_status = db.Column(db.String(20), default='Paid')
    amount_paid = db.Column(db.Float, nullable=False, default=0)
    scheduled_delivery_id = db.Column(db.Integer, db.ForeignKey('scheduled_deliveries.id'), index=True)
    sale_date = db.Column(db.Date, default=date.today, index=True)
    notes = db.Column(db.Text)
    source_log_id = db.Column(db.Integer, unique=True, index=True)
    sold_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    seller = db.relationship('User', backref='sales')


class Expense(db.Model):
    __tablename__ = 'expenses'
    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(50), nullable=False)
    description = db.Column(db.String(250), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_method = db.Column(db.String(30), default='Cash')
    expense_date = db.Column(db.Date, default=date.today, index=True)
    recorded_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    notes = db.Column(db.Text)
    source_log_id = db.Column(db.Integer, unique=True, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class MortalityLog(db.Model):
    __tablename__ = 'mortality_logs'
    id = db.Column(db.Integer, primary_key=True)
    animal_category = db.Column(db.String(30), nullable=False)  # poultry / livestock
    animal_type = db.Column(db.String(50))
    batch_or_tag = db.Column(db.String(100))
    quantity_dead = db.Column(db.Integer, default=1)
    cause = db.Column(db.String(150))
    date_of_death = db.Column(db.Date, default=date.today, index=True)
    recorded_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    notes = db.Column(db.Text)
    source_log_id = db.Column(db.Integer, unique=True, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class DailyLogbook(db.Model):
    __tablename__ = 'daily_logbook'
    id = db.Column(db.Integer, primary_key=True)
    log_date = db.Column(db.Date, unique=True, nullable=False, index=True)
    poultry_batch_id = db.Column(db.Integer, db.ForeignKey('poultry.id'), index=True)
    day_name = db.Column(db.String(20))
    opening_birds = db.Column(db.Integer)
    bird_deaths = db.Column(db.Integer, default=0)
    sick_birds = db.Column(db.Integer, default=0)
    birds_at_end = db.Column(db.Integer)
    # Snapshot of inventory before this log's bird adjustment, for safe edits.
    good_eggs = db.Column(db.Integer, default=0)
    broken_eggs = db.Column(db.Integer, default=0)
    soft_shell_eggs = db.Column(db.Integer, default=0)
    total_eggs = db.Column(db.Integer, default=0)
    feed_type = db.Column(db.String(100))
    feed_inventory_id = db.Column(db.Integer, db.ForeignKey('feed_inventory.id'), index=True)
    bags_used = db.Column(db.Float)
    feed_remaining = db.Column(db.String(100))
    water_available = db.Column(db.String(10), default='YES')
    feed_water_problem = db.Column(db.String(10), default='NO')
    feed_water_action = db.Column(db.Text)
    medicine_given = db.Column(db.String(250))
    medicine_reason = db.Column(db.String(250))
    check_cages = db.Column(db.String(30), default='OK')
    check_feeders = db.Column(db.String(30), default='OK')
    check_egg_manure = db.Column(db.String(30), default='OK')
    check_cleanliness = db.Column(db.String(30), default='OK')
    check_remarks = db.Column(db.Text)
    crates_sold = db.Column(db.Float, default=0)
    price_per_crate = db.Column(db.Float)
    money_received = db.Column(db.Float, default=0)
    amount_owed = db.Column(db.Float, default=0)
    credit_customer_name = db.Column(db.String(150))
    credit_customer_phone = db.Column(db.String(30))
    customer_debt_collected = db.Column(db.Float, default=0)
    expense_item = db.Column(db.String(200))
    expense_amount = db.Column(db.Float)
    receipt_available = db.Column(db.String(10), default='NO')
    staff_name = db.Column(db.String(150))
    staff_present = db.Column(db.String(10), default='YES')
    staff_work_done = db.Column(db.Text)
    problems_action = db.Column(db.Text)
    owner_attention = db.Column(db.Text)
    time_completed = db.Column(db.String(20))
    owner_comments = db.Column(db.Text)
    manager_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    manager = db.relationship('User', backref='logbook_entries')
    poultry_batch = db.relationship('Poultry')
    feed_inventory = db.relationship('FeedInventory')


class DailyLogAudit(db.Model):
    __tablename__ = 'daily_log_audits'
    id = db.Column(db.Integer, primary_key=True)
    daily_log_id = db.Column(db.Integer, db.ForeignKey('daily_logbook.id'), nullable=False, index=True)
    changed_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    changed_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    snapshot = db.Column(db.Text, nullable=False)
    log = db.relationship('DailyLogbook', backref=db.backref('audit_entries', order_by='DailyLogAudit.changed_at.desc()'))
    user = db.relationship('User')


class SalePayment(db.Model):
    __tablename__ = 'sale_payments'
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey('sales.id'), nullable=False, index=True)
    daily_log_id = db.Column(db.Integer, db.ForeignKey('daily_logbook.id'), index=True)
    amount = db.Column(db.Float, nullable=False)
    paid_on = db.Column(db.Date, nullable=False, default=date.today, index=True)
    payment_method = db.Column(db.String(30), default='Cash')
    collected_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    sale = db.relationship('Sale', backref='payment_records')
    daily_log = db.relationship('DailyLogbook', backref='sale_payments')
    collector = db.relationship('User')
    __table_args__ = (db.UniqueConstraint('daily_log_id', 'sale_id', name='uq_daily_log_sale_payment'),)


class ShopOrder(db.Model):
    __tablename__ = 'shop_orders'
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(30), unique=True)
    customer_name = db.Column(db.String(150), nullable=False)
    customer_phone = db.Column(db.String(20), nullable=False)
    customer_email = db.Column(db.String(120))
    customer_address = db.Column(db.Text)
    items_json = db.Column(db.Text)  # simple JSON string of cart
    total_amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(30), default='Pending')  # Pending, Confirmed, Delivered, Cancelled
    payment_method = db.Column(db.String(30), default='Cash on Delivery')
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ScheduledDelivery(db.Model):
    __tablename__ = 'scheduled_deliveries'
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(150), nullable=False)
    customer_phone = db.Column(db.String(30), nullable=False)
    customer_email = db.Column(db.String(150))
    delivery_address = db.Column(db.String(250))
    crates = db.Column(db.Float, nullable=False, default=1)
    price_per_crate = db.Column(db.Float, nullable=False, default=0)
    next_due = db.Column(db.Date, nullable=False, index=True)
    recurrence = db.Column(db.String(20), nullable=False, default='weekly')  # weekly, fortnightly, monthly, once
    notes = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    last_delivered = db.Column(db.Date)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    creator = db.relationship('User', backref='scheduled_deliveries')


class DeliveryRecord(db.Model):
    __tablename__ = 'delivery_records'
    id = db.Column(db.Integer, primary_key=True)
    schedule_id = db.Column(db.Integer, db.ForeignKey('scheduled_deliveries.id'), index=True)
    customer_name = db.Column(db.String(150), nullable=False)
    customer_phone = db.Column(db.String(30))
    delivery_date = db.Column(db.Date, nullable=False, index=True)
    crates = db.Column(db.Float, nullable=False)
    unit_price = db.Column(db.Float, nullable=False, default=0)
    amount = db.Column(db.Float, nullable=False, default=0)
    amount_paid = db.Column(db.Float, nullable=False, default=0)
    sale_id = db.Column(db.Integer, db.ForeignKey('sales.id'))
    delivered_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    schedule = db.relationship('ScheduledDelivery', backref='delivery_records')
    sale = db.relationship('Sale')
    user = db.relationship('User')


class DeliveryReminderLog(db.Model):
    __tablename__ = 'delivery_reminder_logs'
    id = db.Column(db.Integer, primary_key=True)
    schedule_id = db.Column(db.Integer, db.ForeignKey('scheduled_deliveries.id'), nullable=False, index=True)
    due_date = db.Column(db.Date, nullable=False)
    reminder_stage = db.Column(db.String(20), nullable=False)  # day_before, due_today
    channel = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(20), nullable=False, default='failed')
    detail = db.Column(db.String(300))
    sent_at = db.Column(db.DateTime)
    schedule = db.relationship('ScheduledDelivery', backref='reminder_logs')
    __table_args__ = (db.UniqueConstraint('schedule_id', 'due_date', 'reminder_stage', name='uq_delivery_reminder_occurrence'),)
