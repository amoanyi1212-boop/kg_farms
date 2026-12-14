"""
K&G Farms v2 – Modern Farm Management System
Poultry & Livestock | Ghana | GH₵
"""
import os
from flask import Flask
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
