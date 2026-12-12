from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
import sys

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message_category = 'info'

def init_db(app):
    db.init_app(app)
    login_manager.init_app(app)

    with app.app_context():
        try:
            import models
            from models import User
            db.create_all()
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
