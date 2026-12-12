from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models import Sale, Expense
from datetime import datetime, date

sales_bp = Blueprint('sales', __name__, url_prefix='/sales')

@sales_bp.route('/')
@login_required
def history():
    items = Sale.query.order_by(Sale.sale_date.desc()).limit(50).all()
    return render_template('sales/history.html', items=items)

@sales_bp.route('/add', methods=['GET', 'POST'])
@login_required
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
            customer_name=request.form.get('customer_name'),
            customer_phone=request.form.get('customer_phone'),
            payment_method=request.form.get('payment_method') or 'Cash',
            sale_date=datetime.strptime(request.form.get('sale_date'), '%Y-%m-%d').date() if request.form.get('sale_date') else date.today(),
            notes=request.form.get('notes'),
            sold_by=current_user.id
        )
        db.session.add(s)
        db.session.commit()
        flash('Sale recorded.', 'success')
        return redirect(url_for('sales.history'))
    return render_template('sales/form.html')

@sales_bp.route('/expenses')
@login_required
def expenses():
    items = Expense.query.order_by(Expense.expense_date.desc()).limit(50).all()
    return render_template('sales/expenses.html', items=items)

@sales_bp.route('/expenses/add', methods=['GET', 'POST'])
@login_required
def add_expense():
    if request.method == 'POST':
        e = Expense(
            category=request.form.get('category'),
            description=request.form.get('description'),
            amount=float(request.form.get('amount') or 0),
            payment_method=request.form.get('payment_method') or 'Cash',
            expense_date=datetime.strptime(request.form.get('expense_date'), '%Y-%m-%d').date() if request.form.get('expense_date') else date.today(),
            notes=request.form.get('notes'),
            recorded_by=current_user.id
        )
        db.session.add(e)
        db.session.commit()
        flash('Expense recorded.', 'success')
        return redirect(url_for('sales.expenses'))
    return render_template('sales/expense_form.html')
