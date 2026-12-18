from flask import Blueprint, render_template, request, redirect, url_for, flash, make_response
from flask_login import login_required, current_user
from database import db
from models import DailyLogbook, FeedInventory, Sale, SalePayment, DeliveryRecord, Poultry, DailyLogAudit
from utils.permissions import worker_required, roles_required
from utils.daily_log_sync import sync_daily_log
from datetime import datetime, date
import csv, io
import math

logbook_bp = Blueprint('logbook', __name__, url_prefix='/logbook')

def _repayment_rows(entry=None):
    """Show prior unpaid sales and retain this log's own receipts when editing."""
    today = date.today()
    if entry and entry.log_date != today:
        return []
    payments = {p.sale_id: p for p in SalePayment.query.filter_by(daily_log_id=entry.id).all()} if entry else {}
    sales = Sale.query.filter(Sale.sale_type == 'eggs', Sale.sale_date < today).order_by(Sale.sale_date.asc(), Sale.id.asc()).all()
    rows = []
    for sale in sales:
        payment = payments.get(sale.id)
        paid_today = payment.amount if payment else 0
        balance = max(0, (sale.final_amount or 0) - (sale.amount_paid or 0) + paid_today)
        if balance > 0 or paid_today > 0:
            rows.append({'sale': sale, 'balance': balance, 'paid_today': paid_today,
                         'payment_method': payment.payment_method if payment else 'Cash'})
    return rows

def _form_context(entry, log_date, day_name, mode):
    return dict(entry=entry, log_date=log_date, day_name=day_name, mode=mode,
                repayment_rows=_repayment_rows(entry), repayment_check_enabled=(entry is None or entry.log_date == date.today()),
                feed_names=[name for (name,) in db.session.query(FeedInventory.feed_name).filter(FeedInventory.is_active.is_(True)).distinct().order_by(FeedInventory.feed_name).all()],
                feed_items=FeedInventory.query.filter(FeedInventory.is_active.is_(True)).order_by(FeedInventory.feed_name).all(),
                poultry_batches=Poultry.query.filter_by(status='Active').order_by(Poultry.batch_name).all(),
                live_birds=sum(x.quantity or 0 for x in Poultry.query.filter_by(status='Active').all()))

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
    return render_template('logbook/form.html', **_form_context(None, today.strftime('%Y-%m-%d'), today.strftime('%A'), 'new'))

@logbook_bp.route('/<int:entry_id>')
@login_required
@roles_required('worker', 'supervisor', 'admin')
def view(entry_id):
    entry = DailyLogbook.query.get_or_404(entry_id)
    return render_template('logbook/view.html', entry=entry, audit_entries=entry.audit_entries)

@logbook_bp.route('/<int:entry_id>/edit', methods=['GET', 'POST'])
@login_required
@worker_required
def edit(entry_id):
    entry = DailyLogbook.query.get_or_404(entry_id)
    if request.method == 'POST':
        return _save(entry)
    return render_template('logbook/form.html', **_form_context(entry, entry.log_date.strftime('%Y-%m-%d'),
                           entry.day_name or entry.log_date.strftime('%A'), 'edit'))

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
    before_snapshot = None
    if entry is not None:
        import json
        tracked = ('opening_birds','bird_deaths','sick_birds','birds_at_end','good_eggs','broken_eggs','soft_shell_eggs','feed_type','bags_used','water_available')
        before_snapshot = {key: getattr(entry, key) for key in tracked}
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

    batch_id = request.form.get('poultry_batch_id', '').strip()
    batch = Poultry.query.filter_by(id=int(batch_id), status='Active').first() if batch_id.isdigit() else None
    entry.poultry_batch_id = batch.id if batch else None
    entry.opening_birds = i('opening_birds', None) if request.form.get('opening_birds') else (batch.quantity if batch else None)
    entry.bird_deaths = i('bird_deaths')
    entry.sick_birds = i('sick_birds')
    entry.birds_at_end = i('birds_at_end', None) if request.form.get('birds_at_end') else None
    entry.good_eggs = i('good_eggs')
    entry.broken_eggs = i('broken_eggs')
    entry.soft_shell_eggs = i('soft_shell_eggs')
    entry.total_eggs = i('total_eggs') or (entry.good_eggs + entry.broken_eggs + entry.soft_shell_eggs)
    raw_feed_id = request.form.get('feed_inventory_id', '').strip()
    selected_feed = FeedInventory.query.filter_by(id=int(raw_feed_id), is_active=True).first() if raw_feed_id.isdigit() else None
    entry.feed_inventory_id = selected_feed.id if selected_feed else None
    entry.feed_type = selected_feed.feed_name if selected_feed else s('feed_type')
    entry.bags_used = f('bags_used', None) if request.form.get('bags_used') else None
    if entry.feed_inventory_id and entry.bags_used:
        from models import FeedLog
        stock_item = FeedInventory.query.filter_by(id=entry.feed_inventory_id, is_active=True).first()
        prior_usage = sum(x.quantity_given or 0 for x in FeedLog.query.filter_by(source_log_id=entry.id, feed_id=entry.feed_inventory_id).all()) if not is_new else 0
        available = (stock_item.quantity_in_stock or 0) + prior_usage if stock_item else -1
        if not stock_item or entry.bags_used > available + 1e-9:
            db.session.rollback()
            flash('Feed quantity exceeds available stock. Check the selected feed and amount.', 'danger')
            return redirect(url_for('logbook.new') if is_new else url_for('logbook.edit', entry_id=entry.id))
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
    entry.credit_customer_name = s('credit_customer_name')
    entry.credit_customer_phone = s('credit_customer_phone')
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

    if any((entry.bird_deaths or 0) < 0 or (entry.sick_birds or 0) < 0 or (entry.opening_birds is not None and entry.opening_birds < 0) or (entry.birds_at_end is not None and entry.birds_at_end < 0) or (entry.good_eggs or 0) < 0 or (entry.broken_eggs or 0) < 0 or (entry.soft_shell_eggs or 0) < 0 or (entry.bags_used or 0) < 0):
        db.session.rollback()
        flash('Bird, egg, and feed counts must be zero or greater.', 'danger')
        return redirect(url_for('logbook.new') if is_new else url_for('logbook.edit', entry_id=entry.id))
    egg_total = (entry.good_eggs or 0) + (entry.broken_eggs or 0) + (entry.soft_shell_eggs or 0)
    if entry.total_eggs != egg_total:
        entry.total_eggs = egg_total
    if entry.birds_at_end is not None and entry.opening_birds is not None and entry.bird_deaths > entry.opening_birds:
        db.session.rollback()
        flash('Deaths cannot exceed opening birds.', 'danger')
        return redirect(url_for('logbook.new') if is_new else url_for('logbook.edit', entry_id=entry.id))
    feed_warning = sync_daily_log(entry, current_user.id)
    if entry.amount_owed > 0 and not (entry.credit_customer_name or entry.credit_customer_phone):
        db.session.rollback()
        flash('Add the customer name or phone number when recording an amount owed.', 'danger')
        return redirect(url_for('logbook.new') if is_new else url_for('logbook.edit', entry_id=entry.id))

    # Repayments are recorded only on today's log, against sales made before today.
    if entry.log_date == date.today():
        original_payments = {p.sale_id: p for p in SalePayment.query.filter_by(daily_log_id=entry.id).all()}
        original_amounts = {sale_id: payment.amount for sale_id, payment in original_payments.items()}
        sale_ids = set()
        for key in request.form:
            if key.startswith('repayment_') and not key.startswith('repayment_method_'):
                suffix = key[len('repayment_'):]
                if suffix.startswith('mobile_'):
                    suffix = suffix[len('mobile_'):]
                if suffix.isdigit():
                    sale_ids.add(int(suffix))
        customer_debt_collected = 0.0
        for sale_id in sale_ids | set(original_payments):
            sale = Sale.query.filter(Sale.id == sale_id, Sale.sale_date < date.today()).first()
            old_payment = original_payments.get(sale_id)
            old_amount = original_amounts.get(sale_id, 0.0)
            raw = (request.form.get(f'repayment_{sale_id}') or request.form.get(f'repayment_mobile_{sale_id}') or '').strip()
            try:
                amount = float(raw) if raw else 0.0
                if not math.isfinite(amount) or amount < 0:
                    raise ValueError
            except ValueError:
                db.session.rollback()
                flash('Enter a valid, non-negative amount for each customer repayment.', 'danger')
                return redirect(url_for('logbook.new') if is_new else url_for('logbook.edit', entry_id=entry.id))
            if not sale:
                continue
            balance_before_today = max(0, (sale.final_amount or 0) - (sale.amount_paid or 0) + old_amount)
            if amount > balance_before_today + 0.005:
                db.session.rollback()
                flash(f'Repayment for {sale.customer_name or sale.item_description} cannot exceed the outstanding balance.', 'danger')
                return redirect(url_for('logbook.new') if is_new else url_for('logbook.edit', entry_id=entry.id))
            if amount <= 0:
                if old_payment:
                    db.session.delete(old_payment)
            else:
                method = request.form.get(f'repayment_method_{sale_id}') or request.form.get(f'repayment_method_mobile_{sale_id}') or 'Cash'
                if method not in ('Cash', 'Mobile Money', 'Bank Transfer'):
                    method = 'Cash'
                if not old_payment:
                    old_payment = SalePayment(sale_id=sale.id, daily_log_id=entry.id, collected_by=current_user.id)
                    db.session.add(old_payment)
                old_payment.amount = amount
                old_payment.paid_on = entry.log_date
                old_payment.payment_method = method
                customer_debt_collected += amount
            sale.amount_paid = max(0, min((sale.amount_paid or 0) - old_amount + amount, sale.final_amount or 0))
            sale.payment_status = 'Paid' if sale.amount_paid >= (sale.final_amount or 0) and (sale.final_amount or 0) > 0 else ('Partial' if sale.amount_paid > 0 else 'Unpaid')
            delivery_record = DeliveryRecord.query.filter_by(sale_id=sale.id).first()
            if delivery_record:
                delivery_record.amount_paid = sale.amount_paid
        entry.customer_debt_collected = customer_debt_collected
    if before_snapshot is not None:
        import json
        after_snapshot = {key: getattr(entry, key) for key in before_snapshot}
        if before_snapshot != after_snapshot:
            db.session.add(DailyLogAudit(daily_log_id=entry.id, changed_by=current_user.id,
                                         snapshot=json.dumps({'before': before_snapshot, 'after': after_snapshot}, default=str)))
    db.session.commit()
    flash('Daily logbook saved. Egg collection, sales, expenses, and mortality totals were synchronized.', 'success')
    if feed_warning:
        flash(feed_warning, 'warning')
    return redirect(url_for('logbook.view', entry_id=entry.id))
