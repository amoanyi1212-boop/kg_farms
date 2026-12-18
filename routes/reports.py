from flask import Blueprint, render_template, request, make_response
from flask_login import login_required
from datetime import datetime, date, timedelta
from sqlalchemy import func, case
from database import db
from models import Sale, Expense, MortalityLog, EggCollection, Poultry, Livestock, FeedLog
from utils.permissions import supervisor_required
from utils.weekly_analysis import weekly_analysis
from utils.weekly_analysis import daily_tips
import csv
import io

reports_bp = Blueprint('reports', __name__, url_prefix='/reports')

@reports_bp.route('/daily-tips')
@login_required
def daily_tips_page():
    return render_template('reports/daily_tips.html', tips=daily_tips())

@reports_bp.route('/weekly-production')
@login_required
@supervisor_required
def weekly_production():
    from datetime import datetime
    try:
        anchor = datetime.strptime(request.args.get('week_ending', ''), '%Y-%m-%d').date()
    except ValueError:
        anchor = date.today()
    return render_template('reports/weekly_production.html', report=weekly_analysis(anchor))

@reports_bp.route('/')
@login_required
@supervisor_required
def summary():
    today = date.today()
    month_start = today.replace(day=1)
    total_revenue = db.session.query(func.coalesce(func.sum(Sale.final_amount), 0)).scalar()
    total_collected = db.session.query(func.coalesce(func.sum(Sale.amount_paid), 0)).scalar()
    total_outstanding = db.session.query(func.coalesce(func.sum(case(
        (Sale.final_amount > func.coalesce(Sale.amount_paid, 0), Sale.final_amount - func.coalesce(Sale.amount_paid, 0)),
        else_=0
    )), 0)).scalar()
    total_expenses = db.session.query(func.coalesce(func.sum(Expense.amount), 0)).scalar()
    month_revenue = db.session.query(func.coalesce(func.sum(Sale.final_amount), 0)).filter(Sale.sale_date >= month_start).scalar()
    month_collected = db.session.query(func.coalesce(func.sum(Sale.amount_paid), 0)).filter(Sale.sale_date >= month_start, Sale.sale_date <= today).scalar()
    month_outstanding = db.session.query(func.coalesce(func.sum(case(
        (Sale.final_amount > func.coalesce(Sale.amount_paid, 0), Sale.final_amount - func.coalesce(Sale.amount_paid, 0)),
        else_=0
    )), 0)).filter(Sale.sale_date >= month_start, Sale.sale_date <= today).scalar()
    month_expenses = db.session.query(func.coalesce(func.sum(Expense.amount), 0)).filter(Expense.expense_date >= month_start).scalar()
    month_crates_sold = db.session.query(func.coalesce(func.sum(Sale.quantity), 0)).filter(
        Sale.sale_type == 'eggs', Sale.sale_date >= month_start, Sale.sale_date <= today
    ).scalar() or 0
    total_birds = db.session.query(func.coalesce(func.sum(Poultry.quantity), 0)).scalar()
    total_animals = db.session.query(func.coalesce(func.sum(Livestock.quantity), 0)).scalar()
    total_deaths = db.session.query(func.coalesce(func.sum(MortalityLog.quantity_dead), 0)).scalar()
    return render_template('reports/summary.html',
        total_revenue=total_revenue, total_expenses=total_expenses,
        total_collected=total_collected, total_outstanding=total_outstanding,
        total_profit=total_revenue - total_expenses,
        month_revenue=month_revenue, month_expenses=month_expenses,
        month_collected=month_collected,
        month_outstanding=month_outstanding,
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


@reports_bp.route('/download/<period>')
@login_required
@supervisor_required
def download(period):
    today = date.today()
    if period == 'weekly':
        start = today - timedelta(days=today.weekday())
        label = 'weekly'
    elif period == 'monthly':
        start = today.replace(day=1)
        label = 'monthly'
    else:
        return 'Choose weekly or monthly.', 404

    sales = Sale.query.filter(Sale.sale_date >= start, Sale.sale_date <= today).order_by(Sale.sale_date).all()
    expenses = Expense.query.filter(Expense.expense_date >= start, Expense.expense_date <= today).order_by(Expense.expense_date).all()
    eggs = EggCollection.query.filter(EggCollection.collection_date >= start, EggCollection.collection_date <= today).order_by(EggCollection.collection_date).all()
    deaths = MortalityLog.query.filter(MortalityLog.date_of_death >= start, MortalityLog.date_of_death <= today).order_by(MortalityLog.date_of_death).all()
    feed_logs = FeedLog.query.filter(FeedLog.date_given >= start, FeedLog.date_given <= today).order_by(FeedLog.date_given).all()
    revenue = sum(s.final_amount or 0 for s in sales)
    expense_total = sum(e.amount or 0 for e in expenses)
    good_eggs = sum(e.good_eggs or 0 for e in eggs)
    crates_sold = sum(s.quantity or 0 for s in sales if s.sale_type == 'eggs')
    death_total = sum(d.quantity_dead or 0 for d in deaths)
    feed_total = sum(f.quantity_given or 0 for f in feed_logs)

    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(['K&G Farms', f'{label.title()} farm report', f'{start.isoformat()} to {today.isoformat()}'])
    writer.writerow(['Record type', 'Date', 'Customer / Category', 'Item / Details', 'Quantity', 'Unit', 'Amount (GHS)', 'Received (GHS)', 'Balance (GHS)', 'Status', 'Notes'])
    for name, value in (
        ('Revenue', revenue), ('Expenses', expense_total), ('Net', revenue-expense_total),
        ('Collected', sum(s.amount_paid or 0 for s in sales)),
        ('Outstanding', sum(max(0, (s.final_amount or 0) - (s.amount_paid or 0)) for s in sales)),
        ('Egg crates sold', crates_sold), ('Good eggs collected', good_eggs),
        ('Deaths', death_total), ('Feed used', feed_total),
    ):
        writer.writerow(['SUMMARY', '', '', name, value, '', '', '', '', '', ''])
    for s in sales:
        writer.writerow(['Sale', s.sale_date, s.customer_name or '', s.item_description, s.quantity, 'crates' if s.sale_type == 'eggs' else 'units', s.final_amount, s.amount_paid or 0, max(0, (s.final_amount or 0) - (s.amount_paid or 0)), s.payment_status or '', s.notes or ''])
    for e in expenses:
        writer.writerow(['Expense', e.expense_date, e.category, e.description, '', '', e.amount, '', '', e.payment_method or '', e.notes or ''])
    for e in eggs:
        writer.writerow(['Egg collection', e.collection_date, '', 'Good eggs (saleable)', e.good_eggs or 0, 'eggs', '', '', '', '', e.notes or ''])
    for d in deaths:
        writer.writerow(['Mortality', d.date_of_death, d.animal_category, d.animal_type or '', d.quantity_dead, 'animals', '', '', '', '', d.cause or d.notes or ''])
    for f in feed_logs:
        writer.writerow(['Feed usage', f.date_given, f.animal_type or '', f.feed.feed_name if f.feed else 'Archived feed', f.quantity_given, f.unit, '', '', '', '', f.notes or ''])

    response = make_response(output.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = f'attachment; filename=kg_farms_{label}_{start.isoformat()}_to_{today.isoformat()}.csv'
    return response
