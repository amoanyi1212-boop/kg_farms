"""
K&G Farms v2 – Modern Farm Management System
Poultry & Livestock | Ghana | GH₵
"""
import os
import click
from datetime import date, timedelta
from flask import Flask
from flask_login import current_user
from flask_wtf.csrf import CSRFProtect, CSRFError
from config import config
from database import init_db

csrf = CSRFProtect()


def create_app(config_name=None):
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'production')

    app = Flask(__name__)
    app.config.from_object(config.get(config_name, config['default']))

    csrf.init_app(app)

    init_db(app)

    from routes.auth import auth_bp
    from routes.dashboard import dashboard_bp
    from routes.inventory import inventory_bp
    from routes.eggs import eggs_bp
    from routes.feed import feed_bp
    from routes.sales import sales_bp
    from routes.logbook import logbook_bp
    from routes.reports import reports_bp
    from routes.shop import shop_bp
    from routes.admin import admin_bp
    from routes.deliveries import deliveries_bp
    from models import ScheduledDelivery

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(eggs_bp)
    app.register_blueprint(feed_bp)
    app.register_blueprint(sales_bp)
    app.register_blueprint(logbook_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(shop_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(deliveries_bp)

    @app.context_processor
    def inject_delivery_notifications():
        if not current_user.is_authenticated or current_user.role == 'security':
            return {'delivery_notification_count': 0, 'delivery_notifications': [], 'notification_today': date.today()}
        due_query = ScheduledDelivery.query.filter(
            ScheduledDelivery.is_active.is_(True),
            ScheduledDelivery.next_due <= date.today() + timedelta(days=7),
        )
        count = due_query.count()
        items = due_query.order_by(ScheduledDelivery.next_due.asc(), ScheduledDelivery.customer_name.asc()).limit(5).all()
        return {'delivery_notification_count': count, 'delivery_notifications': items, 'notification_today': date.today()}

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        from flask import render_template
        return render_template('errors/csrf.html'), 400

    @app.template_filter('currency')
    def currency_filter(value):
        if value is None:
            return "GH₵ 0"
        try:
            return f"GH₵ {float(value):,.0f}"
        except (TypeError, ValueError):
            return "GH₵ 0"

    @app.template_filter('currency2')
    def currency2_filter(value):
        if value is None:
            return "GH₵ 0.00"
        try:
            return f"GH₵ {float(value):,.2f}"
        except (TypeError, ValueError):
            return "GH₵ 0.00"

    @app.cli.command('send-delivery-reminders')
    def send_delivery_reminders_command():
        """Send configured reminders for deliveries due tomorrow, today, or overdue."""
        from utils.maintenance import send_delivery_reminders
        result = send_delivery_reminders()
        print(f"Reminder run ({result['channel']}): {result['sent']} sent, {result['failed']} failed, {result['skipped']} already sent.")
        if result['failed']:
            raise click.ClickException('One or more reminders failed; check the Cron Job logs and messaging configuration.')

    @app.cli.command('backup-database')
    def backup_database_command():
        """Create a database backup and optionally upload it to S3."""
        from utils.maintenance import backup_database
        output = backup_database()
        print(f'Database backup created: {output}')

    @app.cli.command('restore-database')
    @click.argument('backup_file', type=click.Path(exists=True, dir_okay=False, path_type=str))
    @click.option('--yes', is_flag=True, help='Confirm replacing all current application data.')
    def restore_database_command(backup_file, yes):
        """Restore all application tables from a K&G JSON backup."""
        if not yes:
            raise click.ClickException('Restore replaces current application data. Re-run with --yes after taking a fresh backup.')
        from utils.maintenance import restore_database
        restore_database(backup_file)
        print(f'Database restored from {backup_file}')

    @app.cli.command('daily-maintenance')
    def daily_maintenance_command():
        """Run delivery reminders and a database backup."""
        from utils.maintenance import backup_database, send_delivery_reminders
        reminder_error = None
        try:
            result = send_delivery_reminders()
            print(f"Reminder run ({result['channel']}): {result['sent']} sent, {result['failed']} failed, {result['skipped']} already sent.")
            if result['failed']:
                reminder_error = f"{result['failed']} reminder(s) failed."
        except Exception as exc:
            reminder_error = str(exc)
            print(f'Reminder task failed: {reminder_error}')
        output = backup_database()
        print(f'Database backup created: {output}')
        if reminder_error:
            raise click.ClickException(f'{reminder_error} The database backup still completed.')

    return app


app = create_app()

if __name__ == '__main__':
    print("=" * 50)
    print("  K&G FARMS v2 – Modern Management System")
    print("  Admin:  http://127.0.0.1:5000")
    print("  Shop:   http://127.0.0.1:5000/shop")
    print("  Login:  admin / admin123")
    print("=" * 50)
    app.run(host='0.0.0.0', port=5000, debug=True)
