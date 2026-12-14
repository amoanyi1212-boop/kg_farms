from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models import Sale, Expense, DeliveryRecord
from models import EGGS_PER_CRATE
from utils.stock import egg_stock_summary
from utils.permissions import supervisor_required
from datetime import datetime, date
import math

sales_bp = Blueprint('sales', __name__, url_prefix='/sales')


def _parse_date(val, default=None):
    if not val:
        return default
    try:
        return datetime.strptime(val, '%Y-%m-%d').date()
    except ValueError:
        return default


def _number(field, default=0.0):
    raw = request.form.get(field, '')
    try:
        value = float(raw) if raw.strip() else default
        if not math.isfinite(value):
            raise ValueError
        return value
    except (TypeError, ValueError):
        raise ValueError(f'Enter a valid number for {field.replace("_", " ")}.')


def _sale_values():
    qty, price, discount = (_number('quantity'), _number('unit_price'), _number('discount'))
    if qty <= 0 or price < 0 or discount < 0 or discount > qty * price:
        raise ValueError('Quantity must be positive, and price/discount must be valid. Discount cannot exceed the sale total.')
    sale_type = request.form.get('sale_type')
    description = (request.form.get('item_description') or '').strip()
    if sale_type not in ('eggs', 'poultry', 'livestock', 'other') or not description:
        raise ValueError('Choose a valid sale type and enter an item description.')
    total = qty * price
    return qty, price, discount, total, sale_type, description


def _payment_values(final_amount):
    paid = _number('amount_paid')
    if paid < 0 or paid > final_amount:
        raise ValueError('Amount received must be between zero and the final sale total.')
    status = 'Paid' if paid >= final_amount else ('Partial' if paid > 0 else 'Unpaid')
    return paid, status


def _has_egg_stock(quantity_crates, existing=None):
    sellable = egg_stock_summary()['sellable_eggs']
    if existing and existing.sale_type == 'eggs':
        sellable += int(round((existing.quantity or 0) * EGGS_PER_CRATE))
    return quantity_crates * EGGS_PER_CRATE <= sellable


@sales_bp.route('/')
@login_required
@supervisor_required
def history():
    items = Sale.query.order_by(Sale.sale_date.desc()).limit(50).all()
    return render_template('sales/history.html', items=items)


@sales_bp.route('/add', methods=['GET', 'POST'])
@login_required
@supervisor_required
def add():
    if request.method == 'POST':
        try:
            qty, price, discount, total, sale_type, description = _sale_values()
        except ValueError as exc:
            flash(str(exc), 'danger')
            return redirect(url_for('sales.add'))
        if sale_type == 'eggs' and not _has_egg_stock(qty):
            flash('This egg sale is larger than free stock after scheduled customer deliveries. Update stock or adjust the crate quantity.', 'warning')
            return redirect(url_for('sales.add'))
        final = total - discount
        try:
            amount_paid, payment_status = _payment_values(final)
        except ValueError as exc:
            flash(str(exc), 'danger')
            return redirect(url_for('sales.add'))
        s = Sale(
            sale_type=sale_type,
            item_description=description,
            quantity=qty,
            unit_price=price,
            total_amount=total,
            discount=discount,
            final_amount=final,
            amount_paid=amount_paid,
            payment_status=payment_status,
            customer_name=request.form.get('customer_name') or None,
            customer_phone=request.form.get('customer_phone') or None,
            payment_method=request.form.get('payment_method') or 'Cash',
            sale_date=_parse_date(request.form.get('sale_date'), date.today()),
            notes=request.form.get('notes') or None,
            sold_by=current_user.id
        )
        db.session.add(s)
        db.session.commit()
        flash('Sale recorded.', 'success')
        return redirect(url_for('sales.history'))
    return render_template('sales/form.html', item=None, mode='add')


@sales_bp.route('/<int:item_id>/edit', methods=['GET', 'POST'])
@login_required
@supervisor_required
def edit(item_id):
    item = Sale.query.get_or_404(item_id)
    if item.scheduled_delivery_id:
        flash('This sale is linked to a completed customer delivery. Manage it from the delivery schedule.', 'warning')
        return redirect(url_for('deliveries.index'))
    if item.source_log_id:
        flash('This sale comes from a daily log. Edit the daily log to keep records synchronized.', 'warning')
        return redirect(url_for('logbook.edit', entry_id=item.source_log_id))
    if request.method == 'POST':
        try:
            qty, price, discount, total, sale_type, description = _sale_values()
        except ValueError as exc:
            flash(str(exc), 'danger')
            return redirect(url_for('sales.edit', item_id=item.id))
        if sale_type == 'eggs' and not _has_egg_stock(qty, existing=item):
            flash('This egg sale is larger than free stock after scheduled customer deliveries. Update stock or adjust the crate quantity.', 'warning')
            return redirect(url_for('sales.edit', item_id=item.id))
        item.sale_type = sale_type
        item.item_description = description
        item.quantity = qty
        item.unit_price = price
        item.total_amount = total
        item.discount = discount
        item.final_amount = total - discount
        try:
            item.amount_paid, item.payment_status = _payment_values(item.final_amount)
        except ValueError as exc:
            flash(str(exc), 'danger')
            return redirect(url_for('sales.edit', item_id=item.id))
        item.customer_name = request.form.get('customer_name') or None
        item.customer_phone = request.form.get('customer_phone') or None
        item.payment_method = request.form.get('payment_method') or 'Cash'
        item.sale_date = _parse_date(request.form.get('sale_date'), item.sale_date)
        item.notes = request.form.get('notes') or None
        db.session.commit()
        flash('Sale updated.', 'success')
        return redirect(url_for('sales.history'))
    return render_template('sales/form.html', item=item, mode='edit')


@sales_bp.route('/<int:item_id>/delete', methods=['POST'])
@login_required
@supervisor_required
def delete(item_id):
    item = Sale.query.get_or_404(item_id)
    if item.scheduled_delivery_id:
        flash('This sale is linked to a completed customer delivery and cannot be deleted here.', 'warning')
        return redirect(url_for('deliveries.index'))
    if item.source_log_id:
        flash('This sale is linked to a daily log. Remove or change it in the daily log.', 'warning')
        return redirect(url_for('logbook.edit', entry_id=item.source_log_id))
    db.session.delete(item)
    db.session.commit()
    flash('Sale deleted.', 'info')
    return redirect(url_for('sales.history'))


@sales_bp.route('/<int:item_id>/payment', methods=['GET', 'POST'])
@login_required
@supervisor_required
def payment(item_id):
    item = Sale.query.get_or_404(item_id)
    if item.source_log_id:
        flash('Update this payment in its linked daily log.', 'warning')
        return redirect(url_for('logbook.edit', entry_id=item.source_log_id))
    if request.method == 'POST':
        try:
            paid = _number('amount_paid')
        except ValueError as exc:
            flash(str(exc), 'danger')
            return redirect(url_for('sales.payment', item_id=item.id))
        if paid < 0 or paid > item.final_amount:
            flash('Amount received must be between zero and the sale total.', 'danger')
            return redirect(url_for('sales.payment', item_id=item.id))
        method = request.form.get('payment_method') or item.payment_method
        if method not in ('Cash', 'Mobile Money', 'Bank Transfer', 'Credit'):
            flash('Choose a valid payment method.', 'danger')
            return redirect(url_for('sales.payment', item_id=item.id))
        item.amount_paid = paid
        item.payment_status = 'Paid' if paid >= item.final_amount else ('Partial' if paid > 0 else 'Unpaid')
        item.payment_method = method
        delivery_record = DeliveryRecord.query.filter_by(sale_id=item.id).first()
        if delivery_record:
            delivery_record.amount_paid = paid
        db.session.commit()
        flash('Payment received updated.', 'success')
        return redirect(url_for('sales.history'))
    return render_template('sales/payment_form.html', item=item)


@sales_bp.route('/expenses')
@login_required
@supervisor_required
def expenses():
    items = Expense.query.order_by(Expense.expense_date.desc()).limit(50).all()
    return render_template('sales/expenses.html', items=items)


@sales_bp.route('/expenses/add', methods=['GET', 'POST'])
@login_required
@supervisor_required
def add_expense():
    if request.method == 'POST':
        try:
            amount = _number('amount')
        except ValueError as exc:
            flash(str(exc), 'danger')
            return redirect(url_for('sales.add_expense'))
        category = (request.form.get('category') or '').strip()
        description = (request.form.get('description') or '').strip()
        if amount <= 0 or not category or not description:
            flash('Enter a category, description, and amount greater than zero.', 'danger')
            return redirect(url_for('sales.add_expense'))
        e = Expense(
            category=category,
            description=description,
            amount=amount,
            payment_method=request.form.get('payment_method') or 'Cash',
            expense_date=_parse_date(request.form.get('expense_date'), date.today()),
            notes=request.form.get('notes') or None,
            recorded_by=current_user.id
        )
        db.session.add(e)
        db.session.commit()
        flash('Expense recorded.', 'success')
        return redirect(url_for('sales.expenses'))
    return render_template('sales/expense_form.html', item=None, mode='add')


@sales_bp.route('/expenses/<int:item_id>/edit', methods=['GET', 'POST'])
@login_required
@supervisor_required
def edit_expense(item_id):
    item = Expense.query.get_or_404(item_id)
    if item.source_log_id:
        flash('This expense comes from a daily log. Edit the daily log to keep records synchronized.', 'warning')
        return redirect(url_for('logbook.edit', entry_id=item.source_log_id))
    if request.method == 'POST':
        try:
            amount = _number('amount')
        except ValueError as exc:
            flash(str(exc), 'danger')
            return redirect(url_for('sales.edit_expense', item_id=item.id))
        category = (request.form.get('category') or '').strip()
        description = (request.form.get('description') or '').strip()
        if amount <= 0 or not category or not description:
            flash('Enter a category, description, and amount greater than zero.', 'danger')
            return redirect(url_for('sales.edit_expense', item_id=item.id))
        item.category = category
        item.description = description
        item.amount = amount
        item.payment_method = request.form.get('payment_method') or 'Cash'
        item.expense_date = _parse_date(request.form.get('expense_date'), item.expense_date)
        item.notes = request.form.get('notes') or None
        db.session.commit()
        flash('Expense updated.', 'success')
        return redirect(url_for('sales.expenses'))
    return render_template('sales/expense_form.html', item=item, mode='edit')


@sales_bp.route('/expenses/<int:item_id>/delete', methods=['POST'])
@login_required
@supervisor_required
def delete_expense(item_id):
    item = Expense.query.get_or_404(item_id)
    if item.source_log_id:
        flash('This expense is linked to a daily log. Change or remove it in the daily log.', 'warning')
        return redirect(url_for('logbook.edit', entry_id=item.source_log_id))
    db.session.delete(item)
    db.session.commit()
    flash('Expense deleted.', 'info')
    return redirect(url_for('sales.expenses'))
