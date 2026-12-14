from flask import Blueprint, render_template
from flask_login import login_required, current_user
from datetime import date, timedelta
from sqlalchemy import func
from database import db
from models import Poultry, Livestock, EggCollection, Sale, Expense, MortalityLog, FeedInventory, DailyLogbook, ScheduledDelivery
from utils.stock import egg_stock_summary

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/')
@login_required
def index():
    today = date.today()
    month_start = today.replace(day=1)
    week_ago = today - timedelta(days=6)

    total_birds = db.session.query(func.coalesce(func.sum(Poultry.quantity), 0)).scalar()
    total_livestock = db.session.query(func.coalesce(func.sum(Livestock.quantity), 0)).scalar()

    month_eggs = db.session.query(func.coalesce(func.sum(EggCollection.good_eggs), 0)).filter(
        EggCollection.collection_date >= month_start).scalar()

    month_revenue = db.session.query(func.coalesce(func.sum(Sale.final_amount), 0)).filter(
        Sale.sale_date >= month_start).scalar()
    month_expenses = db.session.query(func.coalesce(func.sum(Expense.amount), 0)).filter(
        Expense.expense_date >= month_start).scalar()
    month_profit = month_revenue - month_expenses
    outstanding_sales = Sale.query.filter(Sale.sale_type == 'eggs', Sale.final_amount > Sale.amount_paid).all()
    outstanding_count = len(outstanding_sales)
    outstanding_balance = sum(max(0, (sale.final_amount or 0) - (sale.amount_paid or 0)) for sale in outstanding_sales)

    month_deaths = db.session.query(func.coalesce(func.sum(MortalityLog.quantity_dead), 0)).filter(
        MortalityLog.date_of_death >= month_start).scalar()

    feed_summary = db.session.query(
        FeedInventory.feed_name,
        FeedInventory.unit,
        func.coalesce(func.sum(FeedInventory.quantity_in_stock), 0).label('quantity'),
        func.coalesce(func.max(FeedInventory.reorder_level), 0).label('reorder_level'),
    ).filter(FeedInventory.is_active.is_(True)).group_by(FeedInventory.feed_name, FeedInventory.unit).order_by(FeedInventory.feed_name).all()
    low_feed = sum(1 for f in feed_summary if f.quantity <= f.reorder_level)

    # Last 7 days egg collection for chart
    egg_labels, egg_data = [], []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        total = db.session.query(func.coalesce(func.sum(EggCollection.good_eggs), 0)).filter(
            EggCollection.collection_date == d).scalar()
        egg_labels.append(d.strftime('%a'))
        egg_data.append(int(total))

    # Last 7 days sales
    sales_labels, sales_data = [], []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        total = db.session.query(func.coalesce(func.sum(Sale.final_amount), 0)).filter(
            Sale.sale_date == d).scalar()
        sales_labels.append(d.strftime('%a'))
        sales_data.append(float(total))

    recent_logs = DailyLogbook.query.order_by(DailyLogbook.log_date.desc()).limit(5).all()
    recent_sales = Sale.query.order_by(Sale.sale_date.desc()).limit(5).all()
    due_deliveries = []
    if current_user.role != 'security':
        due_deliveries = ScheduledDelivery.query.filter(
            ScheduledDelivery.is_active.is_(True),
            ScheduledDelivery.next_due <= today + timedelta(days=7)
        ).order_by(ScheduledDelivery.next_due.asc()).limit(6).all()

    return render_template('dashboard/index.html',
        total_birds=total_birds,
        total_livestock=total_livestock,
        month_eggs=month_eggs,
        month_revenue=month_revenue,
        month_expenses=month_expenses,
        month_profit=month_profit,
        outstanding_count=outstanding_count,
        outstanding_balance=outstanding_balance,
        month_deaths=month_deaths,
        low_feed=low_feed,
        feed_summary=feed_summary,
        egg_stock=egg_stock_summary(),
        egg_labels=egg_labels,
        egg_data=egg_data,
        sales_labels=sales_labels,
        sales_data=sales_data,
        recent_logs=recent_logs,
        recent_sales=recent_sales,
        due_deliveries=due_deliveries,
        today=today)
