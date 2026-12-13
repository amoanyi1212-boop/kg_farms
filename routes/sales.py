from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models import Sale, Expense
from utils.permissions import supervisor_required
from datetime import datetime, date

sales_bp = Blueprint('sales', __name__, url_prefix='/sales')


def _parse_date(val, default=None):
    if not val:
        return default
    try:
        return datetime.strptime(val, '%Y-%m-%d').date()
    except ValueError:
        return default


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
        qty = float(request.form.get('quantity') or 0)
        price = float(request.form.get('unit_price') or 0)
        discount = float(request.form.get('discount') or 0)
        total = qty * price
        final = total - discount
        s = Sale(
            sale_type=request.form.get('sale_type'),
            item_description=request.form.get('item_description'),
            quantity=qty,
            unit_price=price,
            total_amount=total,
            discount=discount,
            final_amount=final,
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
    if request.method == 'POST':
        qty = float(request.form.get('quantity') or 0)
        price = float(request.form.get('unit_price') or 0)
        discount = float(request.form.get('discount') or 0)
        total = qty * price
        item.sale_type = request.form.get('sale_type')
        item.item_description = request.form.get('item_description')
        item.quantity = qty
        item.unit_price = price
        item.total_amount = total
        item.discount = discount
        item.final_amount = total - discount
        item.customer_name = request.form.get('customer_name') or None
        item.customer_phone = request.form.get('customer_phone') or None
        item.payment_method = request.form.get('payment_method') or 'Cash'
        item.payment_status = request.form.get('payment_status') or item.payment_status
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
    db.session.delete(item)
    db.session.commit()
    flash('Sale deleted.', 'info')
    return redirect(url_for('sales.history'))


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
        e = Expense(
            category=request.form.get('category'),
            description=request.form.get('description'),
            amount=float(request.form.get('amount') or 0),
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
    if request.method == 'POST':
        item.category = request.form.get('category')
        item.description = request.form.get('description')
        item.amount = float(request.form.get('amount') or 0)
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
    db.session.delete(item)
    db.session.commit()
    flash('Expense deleted.', 'info')
    return redirect(url_for('sales.expenses'))
