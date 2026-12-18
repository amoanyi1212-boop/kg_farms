from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from sqlalchemy import text, inspect
import sys

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message_category = 'info'


def _ensure_columns(app):
    """Add missing columns on existing tables (create_all does not alter)."""
    needed = {
        'shop_orders': [
            ('customer_email', 'VARCHAR(120)'),
            ('customer_address', 'TEXT'),
            ('items_json', 'TEXT'),
            ('payment_method', "VARCHAR(30) DEFAULT 'Cash on Delivery'"),
            ('notes', 'TEXT'),
            ('updated_at', 'TIMESTAMP'),
            ('status', "VARCHAR(30) DEFAULT 'Pending'"),
            ('total_amount', 'FLOAT'),
            ('order_number', 'VARCHAR(30)'),
        ],
        'poultry': [
            ('avg_weight_kg', 'FLOAT'),
            ('unit_price', 'FLOAT'),
            ('housing', 'VARCHAR(100)'),
            ('status', "VARCHAR(20) DEFAULT 'Active'"),
            ('date_acquired', 'DATE'),
            ('notes', 'TEXT'),
            ('updated_at', 'TIMESTAMP'),
            ('age_weeks', 'INTEGER'),
            ('breed', 'VARCHAR(100)'),
        ],
        'livestock': [
            ('tag_id', 'VARCHAR(50)'),
            ('batch_name', 'VARCHAR(100)'),
            ('gender', 'VARCHAR(10)'),
            ('age_months', 'INTEGER'),
            ('weight_kg', 'FLOAT'),
            ('unit_price', 'FLOAT'),
            ('health_status', "VARCHAR(50) DEFAULT 'Healthy'"),
            ('housing', 'VARCHAR(100)'),
            ('status', "VARCHAR(20) DEFAULT 'Available'"),
            ('date_acquired', 'DATE'),
            ('notes', 'TEXT'),
        ],
        'egg_inventory': [
            ('grade', 'VARCHAR(50)'),
            ('source_batch', 'VARCHAR(100)'),
            ('crates_in_stock', 'INTEGER DEFAULT 0'),
            ('loose_eggs', 'INTEGER DEFAULT 0'),
            ('price_per_crate', 'FLOAT'),
            ('price_per_egg', 'FLOAT'),
            ('reorder_level', 'INTEGER DEFAULT 10'),
            ('collection_date', 'DATE'),
            ('status', "VARCHAR(20) DEFAULT 'Available'"),
            ('notes', 'TEXT'),
        ],
        'feed_inventory': [
            ('feed_category', 'VARCHAR(50)'),
            ('unit_cost', 'FLOAT'),
            ('reorder_level', 'FLOAT DEFAULT 10'),
            ('supplier', 'VARCHAR(150)'),
            ('date_received', 'DATE'),
            ('notes', 'TEXT'),
            ('unit', "VARCHAR(30) DEFAULT 'bags'"),
            ('is_active', 'BOOLEAN DEFAULT TRUE'),
        ],
        'sales': [
            ('amount_paid', 'FLOAT DEFAULT 0'),
            ('scheduled_delivery_id', 'INTEGER'),
            ('discount', 'FLOAT DEFAULT 0'),
            ('customer_name', 'VARCHAR(150)'),
            ('customer_phone', 'VARCHAR(20)'),
            ('payment_method', "VARCHAR(30) DEFAULT 'Cash'"),
            ('payment_status', "VARCHAR(20) DEFAULT 'Paid'"),
            ('notes', 'TEXT'),
            ('source_log_id', 'INTEGER'),
        ],
        'expenses': [
            ('payment_method', "VARCHAR(30) DEFAULT 'Cash'"),
            ('notes', 'TEXT'),
            ('source_log_id', 'INTEGER'),
        ],
        'daily_logbook': [
            ('poultry_batch_id', 'INTEGER'),
            ('feed_inventory_id', 'INTEGER'),
            ('day_name', 'VARCHAR(20)'),
            ('owner_comments', 'TEXT'),
            ('time_completed', 'VARCHAR(20)'),
            ('updated_at', 'TIMESTAMP'),
            ('manager_id', 'INTEGER'),
            ('credit_customer_name', 'VARCHAR(150)'),
            ('credit_customer_phone', 'VARCHAR(30)'),
            ('customer_debt_collected', 'FLOAT DEFAULT 0'),
        ],
        'mortality_logs': [
            ('batch_or_tag', 'VARCHAR(100)'),
            ('cause', 'VARCHAR(150)'),
            ('notes', 'TEXT'),
            ('source_log_id', 'INTEGER'),
        ],
        'users': [
            ('phone', 'VARCHAR(20)'),
            ('last_login', 'TIMESTAMP'),
            ('is_active', 'BOOLEAN DEFAULT TRUE'),
        ],
        'egg_collections': [('source_log_id', 'INTEGER')],
        'feed_logs': [('source_log_id', 'INTEGER')],
        'scheduled_deliveries': [
            ('customer_email', 'VARCHAR(150)'),
            ('price_per_crate', 'FLOAT DEFAULT 0'),
        ],
        'delivery_records': [
            ('unit_price', 'FLOAT DEFAULT 0'),
            ('amount', 'FLOAT DEFAULT 0'),
            ('amount_paid', 'FLOAT DEFAULT 0'),
            ('sale_id', 'INTEGER'),
        ],
    }

    try:
        insp = inspect(db.engine)
        existing_tables = set(insp.get_table_names())
        with db.engine.begin() as conn:
            for table, cols in needed.items():
                if table not in existing_tables:
                    continue
                try:
                    existing_cols = {c['name'] for c in insp.get_columns(table)}
                except Exception:
                    continue
                for col_name, col_type in cols:
                    if col_name not in existing_cols:
                        try:
                            conn.execute(text(f'ALTER TABLE {table} ADD COLUMN {col_name} {col_type}'))
                            print(f"[K&G Farms] Added column {table}.{col_name}", flush=True)
                        except Exception as col_err:
                            print(f"[K&G Farms] Skip {table}.{col_name}: {col_err}", flush=True)
            if 'sales' in existing_tables:
                conn.execute(text("UPDATE sales SET amount_paid = final_amount WHERE payment_status = 'Paid' AND (amount_paid IS NULL OR amount_paid = 0)"))
    except Exception as e:
        print(f"[K&G Farms] Column migration warning: {e}", file=sys.stderr, flush=True)


def init_db(app):
    db.init_app(app)
    login_manager.init_app(app)

    with app.app_context():
        try:
            import models
            from models import User, DailyLogbook
            from utils.daily_log_sync import sync_daily_log
            db.create_all()
            _ensure_columns(app)
            # Upgrade the previous role names without affecting account history.
            User.query.filter_by(role='staff').update({'role': 'worker'})
            User.query.filter_by(role='manager').update({'role': 'supervisor'})
            db.session.commit()
            # Populate the linked records for daily logs saved before this sync existed.
            for entry in DailyLogbook.query.order_by(DailyLogbook.id.asc()).all():
                sync_daily_log(entry, sync_feed=False)
            db.session.commit()
            print("[K&G Farms] Database tables ready", flush=True)

            admin = User.query.filter_by(username='admin').first()
            if not admin:
                admin = User(
                    username='admin',
                    email='admin@kgfarms.com',
                    full_name='Farm Administrator',
                    role='admin',
                    is_active=True
                )
                admin.set_password('admin123')
                db.session.add(admin)
                db.session.commit()
                print("[K&G Farms] Default admin created (admin / admin123)", flush=True)
        except Exception as e:
            print(f"[K&G Farms ERROR]: {e}", file=sys.stderr, flush=True)
            raise
