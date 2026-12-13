from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import current_user
from database import db
from models import ShopOrder, EggInventory, Poultry, Livestock
from utils.permissions import supervisor_required
from utils.stock import egg_stock_summary
from datetime import datetime
import json, random, string

shop_bp = Blueprint('shop', __name__, url_prefix='/shop')

def _gen_order_no():
    return 'KG' + datetime.now().strftime('%y%m%d') + ''.join(random.choices(string.digits, k=4))

@shop_bp.route('/')
def home():
    return render_template('shop/home.html')

@shop_bp.route('/eggs')
def eggs():
    items = EggInventory.query.filter_by(status='Available').all()
    return render_template('shop/eggs.html', items=items, stock=egg_stock_summary())

@shop_bp.route('/poultry')
def poultry():
    items = Poultry.query.filter(Poultry.status.in_(['Active', 'Available'])).all()
    return render_template('shop/poultry.html', items=items)

@shop_bp.route('/livestock')
def livestock():
    items = Livestock.query.filter_by(status='Available').all()
    return render_template('shop/livestock.html', items=items)

@shop_bp.route('/order', methods=['GET', 'POST'])
def order():
    if request.method == 'POST':
        name = request.form.get('customer_name', '').strip()
        phone = request.form.get('customer_phone', '').strip()
        if not name or not phone:
            flash('Name and phone are required.', 'danger')
            return redirect(url_for('shop.order'))
        items = request.form.get('items_summary', '')
        try:
            total = float(request.form.get('total_amount') or 0)
        except:
            total = 0
        order = ShopOrder(
            order_number=_gen_order_no(),
            customer_name=name,
            customer_phone=phone,
            customer_email=request.form.get('customer_email'),
            customer_address=request.form.get('customer_address'),
            items_json=items,
            total_amount=total,
            payment_method=request.form.get('payment_method') or 'Cash on Delivery',
            notes=request.form.get('notes')
        )
        db.session.add(order)
        db.session.commit()
        return render_template('shop/order_success.html', order=order)
    return render_template('shop/order.html')

@shop_bp.route('/track', methods=['GET', 'POST'])
def track():
    order = None
    if request.method == 'POST':
        num = request.form.get('order_number', '').strip()
        phone = request.form.get('phone', '').strip()
        order = ShopOrder.query.filter_by(order_number=num, customer_phone=phone).first()
        if not order:
            flash('Order not found. Check number and phone.', 'warning')
    return render_template('shop/track.html', order=order)

@shop_bp.route('/about')
def about():
    return render_template('shop/about.html')

@shop_bp.route('/contact')
def contact():
    return render_template('shop/contact.html')

# Admin orders (protected via dashboard layout)
@shop_bp.route('/manage/orders')
def manage_orders():
    if not current_user.is_authenticated:
        return redirect(url_for('auth.login', next='/shop/manage/orders'))
    if current_user.role not in ('supervisor', 'admin'):
        flash('You do not have permission to manage orders.', 'danger')
        return redirect(url_for('dashboard.index'))
    try:
        orders = ShopOrder.query.order_by(ShopOrder.created_at.desc()).limit(100).all()
    except Exception as e:
        # Schema drift – force column ensure and retry once
        from database import _ensure_columns
        from flask import current_app
        _ensure_columns(current_app)
        try:
            from database import db as _db
            _db.session.rollback()
            orders = ShopOrder.query.order_by(ShopOrder.created_at.desc()).limit(100).all()
        except Exception:
            flash(f'Orders could not load. Database is updating — refresh in a moment. ({e})', 'warning')
            orders = []
    return render_template('shop/manage_orders.html', orders=orders)
