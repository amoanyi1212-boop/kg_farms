from flask import Blueprint, render_template, request
from flask_login import login_required
from datetime import datetime, date, timedelta
from sqlalchemy import func
from database import db
from models import Sale, Expense, MortalityLog, EggCollection, Poultry, Livestock
from utils.permissions import supervisor_required

reports_bp = Blueprint('reports', __name__, url_prefix='/reports')

@reports_bp.route('/')
@login_required
@supervisor_required
def summary():
    today = date.today()
    month_start = today.replace(day=1)
    total_revenue = db.session.query(func.coalesce(func.sum(Sale.final_amount), 0)).scalar()
    total_expenses = db.session.query(func.coalesce(func.sum(Expense.amount), 0)).scalar()
    month_revenue = db.session.query(func.coalesce(func.sum(Sale.final_amount), 0)).filter(Sale.sale_date >= month_start).scalar()
    month_expenses = db.session.query(func.coalesce(func.sum(Expense.amount), 0)).filter(Expense.expense_date >= month_start).scalar()
    month_crates_sold = db.session.query(func.coalesce(func.sum(Sale.quantity), 0)).filter(
        Sale.sale_type == 'eggs', Sale.sale_date >= month_start, Sale.sale_date <= today
    ).scalar() or 0
    total_birds = db.session.query(func.coalesce(func.sum(Poultry.quantity), 0)).scalar()
    total_animals = db.session.query(func.coalesce(func.sum(Livestock.quantity), 0)).scalar()
    total_deaths = db.session.query(func.coalesce(func.sum(MortalityLog.quantity_dead), 0)).scalar()
    return render_template('reports/summary.html',
        total_revenue=total_revenue, total_expenses=total_expenses,
        total_profit=total_revenue - total_expenses,
        month_revenue=month_revenue, month_expenses=month_expenses,
        month_profit=month_revenue - month_expenses,
        month_crates_sold=month_crates_sold,
        total_birds=total_birds, total_animals=total_animals,
        total_deaths=total_deaths, today=today)

@reports_bp.route('/daily')
@login_required
@supervisor_required
def daily():
    selected = request.args.get('date', date.today().strftime('%Y-%m-%d'))
    try:
        report_date = datetime.strptime(selected, '%Y-%m-%d').date()
    except:
        report_date = date.today()
    sales = Sale.query.filter(Sale.sale_date == report_date).all()
    expenses = Expense.query.filter(Expense.expense_date == report_date).all()
    eggs = EggCollection.query.filter(EggCollection.collection_date == report_date).all()
    deaths = MortalityLog.query.filter(MortalityLog.date_of_death == report_date).all()
    return render_template('reports/daily.html',
        report_date=report_date, selected=selected,
        sales=sales, expenses=expenses, eggs=eggs, deaths=deaths,
        total_revenue=sum(s.final_amount for s in sales),
        total_expenses=sum(e.amount for e in expenses),
        total_eggs=sum(e.total for e in eggs),
        total_deaths=sum(d.quantity_dead for d in deaths))
