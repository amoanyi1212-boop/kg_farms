from flask import Blueprint, render_template, request, redirect, url_for, flash, make_response
from flask_login import login_required, current_user
from database import db
from models import DailyLogbook, EggCollection, Sale, Expense, MortalityLog
from utils.permissions import worker_required, roles_required
from datetime import datetime, date
import csv, io

logbook_bp = Blueprint('logbook', __name__, url_prefix='/logbook')

def _parse_date(val, default=None):
    if not val:
        return default
    try:
        return datetime.strptime(val, '%Y-%m-%d').date()
    except ValueError:
        return default

@logbook_bp.route('/')
@login_required
@roles_required('worker', 'supervisor', 'admin')
def index():
    start = _parse_date(request.args.get('start'))
    end = _parse_date(request.args.get('end'))
    q = DailyLogbook.query.order_by(DailyLogbook.log_date.desc())
    if start:
        q = q.filter(DailyLogbook.log_date >= start)
    if end:
        q = q.filter(DailyLogbook.log_date <= end)
    entries = q.limit(90).all()
    return render_template('logbook/index.html', entries=entries,
                           start=start.strftime('%Y-%m-%d') if start else '',
                           end=end.strftime('%Y-%m-%d') if end else '')

@logbook_bp.route('/new', methods=['GET', 'POST'])
@login_required
@worker_required
def new():
    today = date.today()
    existing = DailyLogbook.query.filter_by(log_date=today).first()
    if existing:
        flash('Entry for today already exists. Edit it instead.', 'info')
        return redirect(url_for('logbook.edit', entry_id=existing.id))
    if request.method == 'POST':
        return _save(None)
    return render_template('logbook/form.html', entry=None, log_date=today.strftime('%Y-%m-%d'),
                           day_name=today.strftime('%A'), mode='new')

@logbook_bp.route('/<int:entry_id>')
@login_required
@roles_required('worker', 'supervisor', 'admin')
def view(entry_id):
    entry = DailyLogbook.query.get_or_404(entry_id)
    return render_template('logbook/view.html', entry=entry)

@logbook_bp.route('/<int:entry_id>/edit', methods=['GET', 'POST'])
@login_required
@worker_required
def edit(entry_id):
    entry = DailyLogbook.query.get_or_404(entry_id)
    if request.method == 'POST':
        return _save(entry)
    return render_template('logbook/form.html', entry=entry,
                           log_date=entry.log_date.strftime('%Y-%m-%d'),
                           day_name=entry.day_name or entry.log_date.strftime('%A'), mode='edit')

@logbook_bp.route('/download')
@login_required
@roles_required('worker', 'supervisor', 'admin')
def download():
    start = _parse_date(request.args.get('start'))
    end = _parse_date(request.args.get('end'))
    q = DailyLogbook.query.order_by(DailyLogbook.log_date.asc())
    if start: q = q.filter(DailyLogbook.log_date >= start)
    if end: q = q.filter(DailyLogbook.log_date <= end)
    entries = q.all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Date','Day','Opening Birds','Deaths','Sick','End Birds','Good Eggs','Broken','Soft','Total Eggs',
                     'Feed Type','Bags','Money Received','Manager'])
    for e in entries:
        writer.writerow([e.log_date, e.day_name, e.opening_birds, e.bird_deaths, e.sick_birds, e.birds_at_end,
                         e.good_eggs, e.broken_eggs, e.soft_shell_eggs, e.total_eggs, e.feed_type, e.bags_used,
                         e.money_received, e.manager.full_name if e.manager else ''])
    resp = make_response(output.getvalue())
    resp.headers['Content-Type'] = 'text/csv'
    resp.headers['Content-Disposition'] = 'attachment; filename=logbook_export.csv'
    return resp

def _save(entry):
    is_new = entry is None
    if is_new:
        entry = DailyLogbook()
        log_date = _parse_date(request.form.get('log_date'), date.today())
        if DailyLogbook.query.filter_by(log_date=log_date).first():
            flash('Entry for this date already exists.', 'warning')
            return redirect(url_for('logbook.index'))
        entry.log_date = log_date
        entry.day_name = log_date.strftime('%A')
        entry.manager_id = current_user.id

    def i(n, d=0):
        v = request.form.get(n, '').strip()
        try: return int(v) if v else d
        except: return d
    def f(n, d=0.0):
        v = request.form.get(n, '').strip()
        try: return float(v) if v else d
        except: return d
    def s(n):
        return (request.form.get(n) or '').strip() or None

    entry.opening_birds = i('opening_birds', None) if request.form.get('opening_birds') else None
    entry.bird_deaths = i('bird_deaths')
    entry.sick_birds = i('sick_birds')
    entry.birds_at_end = i('birds_at_end', None) if request.form.get('birds_at_end') else None
    entry.good_eggs = i('good_eggs')
    entry.broken_eggs = i('broken_eggs')
    entry.soft_shell_eggs = i('soft_shell_eggs')
    entry.total_eggs = i('total_eggs') or (entry.good_eggs + entry.broken_eggs + entry.soft_shell_eggs)
    entry.feed_type = s('feed_type')
    entry.bags_used = f('bags_used', None) if request.form.get('bags_used') else None
    entry.feed_remaining = s('feed_remaining')
    entry.water_available = s('water_available') or 'YES'
    entry.feed_water_problem = s('feed_water_problem') or 'NO'
    entry.feed_water_action = s('feed_water_action')
    entry.medicine_given = s('medicine_given')
    entry.medicine_reason = s('medicine_reason')
    entry.check_cages = s('check_cages') or 'OK'
    entry.check_feeders = s('check_feeders') or 'OK'
    entry.check_egg_manure = s('check_egg_manure') or 'OK'
    entry.check_cleanliness = s('check_cleanliness') or 'OK'
    entry.check_remarks = s('check_remarks')
    entry.crates_sold = f('crates_sold')
    entry.price_per_crate = f('price_per_crate', None) if request.form.get('price_per_crate') else None
    entry.money_received = f('money_received')
    entry.amount_owed = f('amount_owed')
    entry.expense_item = s('expense_item')
    entry.expense_amount = f('expense_amount', None) if request.form.get('expense_amount') else None
    entry.receipt_available = s('receipt_available') or 'NO'
    entry.staff_name = s('staff_name')
    entry.staff_present = s('staff_present') or 'YES'
    entry.staff_work_done = s('staff_work_done')
    entry.problems_action = s('problems_action')
    entry.owner_attention = s('owner_attention')
    entry.time_completed = s('time_completed')
    entry.owner_comments = s('owner_comments')
    if is_new:
        db.session.add(entry)
    db.session.flush()

    # Keep the records generated by this daily log in sync when it is edited.
    collection = EggCollection.query.filter_by(source_log_id=entry.id).first()
    egg_count = entry.good_eggs + entry.broken_eggs + entry.soft_shell_eggs
    if egg_count:
        if not collection:
            collection = EggCollection(source_log_id=entry.id, collected_by=current_user.id)
            db.session.add(collection)
        collection.collection_date = entry.log_date
        collection.good_eggs = entry.good_eggs
        collection.broken_eggs = entry.broken_eggs
        collection.soft_shell = entry.soft_shell_eggs
        collection.source_batch = None
        collection.notes = 'Synced from daily logbook.'
    elif collection:
        db.session.delete(collection)

    sale = Sale.query.filter_by(source_log_id=entry.id).first()
    if entry.crates_sold > 0:
        total = entry.crates_sold * (entry.price_per_crate or 0)
        received = entry.money_received or 0
        owed = entry.amount_owed or 0
        status = 'Paid' if owed <= 0 else ('Partial' if received > 0 else 'Unpaid')
        if not sale:
            sale = Sale(source_log_id=entry.id, sold_by=current_user.id)
            db.session.add(sale)
        sale.sale_type = 'eggs'
        sale.item_description = 'Eggs (daily logbook)'
        sale.quantity = entry.crates_sold
        sale.unit_price = entry.price_per_crate or 0
        sale.total_amount = total
        sale.discount = max(0, total - received - owed)
        sale.final_amount = received + owed if received + owed else total
        sale.payment_status = status
        sale.sale_date = entry.log_date
        sale.payment_method = 'Cash'
        sale.notes = 'Synced from daily logbook.'
    elif sale:
        db.session.delete(sale)

    expense = Expense.query.filter_by(source_log_id=entry.id).first()
    if entry.expense_item and entry.expense_amount and entry.expense_amount > 0:
        if not expense:
            expense = Expense(source_log_id=entry.id, recorded_by=current_user.id)
            db.session.add(expense)
        expense.category = 'Farm operations'
        expense.description = entry.expense_item
        expense.amount = entry.expense_amount
        expense.expense_date = entry.log_date
        expense.payment_method = 'Cash'
        expense.notes = 'Synced from daily logbook.'
    elif expense:
        db.session.delete(expense)

    mortality = MortalityLog.query.filter_by(source_log_id=entry.id).first()
    if entry.bird_deaths > 0:
        if not mortality:
            mortality = MortalityLog(source_log_id=entry.id, recorded_by=current_user.id)
            db.session.add(mortality)
        mortality.animal_category = 'poultry'
        mortality.animal_type = 'Birds'
        mortality.quantity_dead = entry.bird_deaths
        mortality.date_of_death = entry.log_date
        mortality.cause = None
        mortality.notes = 'Synced from daily logbook.'
    elif mortality:
        db.session.delete(mortality)
    db.session.commit()
    flash('Daily logbook saved. Egg collection, sales, expenses, and mortality totals were synchronized.', 'success')
    return redirect(url_for('logbook.view', entry_id=entry.id))
