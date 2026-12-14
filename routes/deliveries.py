from calendar import monthrange
from datetime import date, datetime, timedelta
import math

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import or_

from database import db
from models import DeliveryRecord, ScheduledDelivery, Sale
from utils.permissions import supervisor_required, worker_required

deliveries_bp = Blueprint('deliveries', __name__, url_prefix='/deliveries')
RECURRENCES = {'weekly', 'fortnightly', 'monthly', 'once'}


def _parse_form():
    name = (request.form.get('customer_name') or '').strip()
    phone = (request.form.get('customer_phone') or '').strip()
    email = (request.form.get('customer_email') or '').strip() or None
    address = (request.form.get('delivery_address') or '').strip() or None
    recurrence = request.form.get('recurrence') or 'weekly'
    try:
        due = datetime.strptime(request.form.get('next_due', ''), '%Y-%m-%d').date()
        crates = float(request.form.get('crates') or 0)
        price = float(request.form.get('price_per_crate') or 0)
    except (TypeError, ValueError):
        raise ValueError('Enter a valid delivery date and crate quantity.')
    if not name or not phone or recurrence not in RECURRENCES or not math.isfinite(crates) or not math.isfinite(price) or crates <= 0 or price <= 0:
        raise ValueError('Customer, phone, a valid schedule, and positive crate quantity and price are required.')
    if email and ('@' not in email or len(email) > 150):
        raise ValueError('Enter a valid customer email address.')
    return name, phone, email, address, recurrence, due, crates, price


@deliveries_bp.route('/')
@login_required
@worker_required
def index():
    today = date.today()
    schedules = ScheduledDelivery.query.filter_by(is_active=True).order_by(ScheduledDelivery.next_due, ScheduledDelivery.customer_name).all()
    paused = ScheduledDelivery.query.filter(
        ScheduledDelivery.is_active.is_(False),
        or_(ScheduledDelivery.recurrence != 'once', ScheduledDelivery.last_delivered.is_(None))
    ).order_by(ScheduledDelivery.customer_name).all() if current_user.role in ('supervisor', 'admin') else []
    history = DeliveryRecord.query.order_by(DeliveryRecord.delivery_date.desc(), DeliveryRecord.id.desc()).limit(20).all()
    return render_template('deliveries/index.html', schedules=schedules, paused=paused, history=history, today=today,
                           can_manage=current_user.role in ('supervisor', 'admin'))


@deliveries_bp.route('/add', methods=['GET', 'POST'])
@login_required
@supervisor_required
def add():
    if request.method == 'POST':
        try:
            name, phone, email, address, recurrence, due, crates, price = _parse_form()
        except ValueError as exc:
            flash(str(exc), 'danger')
            return redirect(url_for('deliveries.add'))
        schedule = ScheduledDelivery(customer_name=name, customer_phone=phone, customer_email=email, delivery_address=address,
                                     recurrence=recurrence, next_due=due, crates=crates, price_per_crate=price,
                                     notes=(request.form.get('notes') or '').strip() or None,
                                     created_by=current_user.id)
        db.session.add(schedule)
        db.session.commit()
        flash(f'Delivery schedule for {name} saved.', 'success')
        return redirect(url_for('deliveries.index'))
    return render_template('deliveries/form.html', item=None)


@deliveries_bp.route('/<int:item_id>/edit', methods=['GET', 'POST'])
@login_required
@supervisor_required
def edit(item_id):
    item = ScheduledDelivery.query.get_or_404(item_id)
    if request.method == 'POST':
        try:
            name, phone, email, address, recurrence, due, crates, price = _parse_form()
        except ValueError as exc:
            flash(str(exc), 'danger')
            return redirect(url_for('deliveries.edit', item_id=item.id))
        item.customer_name, item.customer_phone = name, phone
        item.customer_email = email
        item.delivery_address, item.recurrence, item.next_due = address, recurrence, due
        item.crates = crates
        item.price_per_crate = price
        item.notes = (request.form.get('notes') or '').strip() or None
        item.is_active = request.form.get('is_active') == '1'
        db.session.commit()
        flash('Delivery schedule updated.', 'success')
        return redirect(url_for('deliveries.index'))
    return render_template('deliveries/form.html', item=item)


@deliveries_bp.route('/<int:item_id>/delivered', methods=['POST'])
@login_required
@worker_required
def delivered(item_id):
    item = ScheduledDelivery.query.filter_by(id=item_id, is_active=True).first_or_404()
    today = date.today()
    if item.last_delivered == today:
        flash('A delivery for this schedule has already been recorded today.', 'warning')
        return redirect(url_for('deliveries.index'))
    payment_status = request.form.get('payment_status') or 'Unpaid'
    payment_method = request.form.get('payment_method') or 'Credit'
    if payment_status not in ('Paid', 'Partial', 'Unpaid') or payment_method not in ('Cash', 'Mobile Money', 'Bank Transfer', 'Credit'):
        flash('Choose a valid payment status and method.', 'danger')
        return redirect(url_for('deliveries.index'))
    if not item.price_per_crate or item.price_per_crate <= 0:
        flash('Set a valid price per crate on this schedule before marking it delivered.', 'danger')
        return redirect(url_for('deliveries.edit', item_id=item.id))
    amount = item.crates * item.price_per_crate
    try:
        amount_paid = float(request.form.get('amount_paid') or 0)
    except (TypeError, ValueError):
        flash('Enter a valid amount received.', 'danger')
        return redirect(url_for('deliveries.index'))
    if not math.isfinite(amount_paid) or amount_paid < 0 or amount_paid > amount:
        flash('Amount received must be between zero and the delivery total.', 'danger')
        return redirect(url_for('deliveries.index'))
    payment_status = 'Paid' if amount_paid >= amount else ('Partial' if amount_paid > 0 else 'Unpaid')
    sale = Sale(sale_type='eggs', item_description=f'Scheduled egg delivery to {item.customer_name}',
                quantity=item.crates, unit_price=item.price_per_crate, total_amount=amount,
                discount=0, final_amount=amount, amount_paid=amount_paid, scheduled_delivery_id=item.id,
                customer_name=item.customer_name,
                customer_phone=item.customer_phone, payment_method=payment_method,
                payment_status=payment_status, sale_date=today,
                notes=f'Scheduled delivery #{item.id}', sold_by=current_user.id)
    db.session.add(sale)
    db.session.flush()
    db.session.add(DeliveryRecord(schedule_id=item.id, customer_name=item.customer_name,
                                  customer_phone=item.customer_phone, delivery_date=today,
                                  crates=item.crates, unit_price=item.price_per_crate,
                                  amount=amount, amount_paid=amount_paid, sale_id=sale.id, delivered_by=current_user.id))
    item.last_delivered = today
    if item.recurrence == 'once':
        item.is_active = False
    elif item.recurrence == 'weekly':
        item.next_due = today + timedelta(days=7)
    elif item.recurrence == 'fortnightly':
        item.next_due = today + timedelta(days=14)
    else:
        month_index = today.month
        year = today.year
        if month_index == 12:
            year, month_index = year + 1, 1
        else:
            month_index += 1
        item.next_due = date(year, month_index, min(today.day, monthrange(year, month_index)[1]))
    db.session.commit()
    flash(f'Delivery to {item.customer_name} marked complete.', 'success')
    return redirect(url_for('deliveries.index'))
