from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models import FeedInventory, FeedLog
from utils.permissions import worker_required, supervisor_required
from datetime import datetime, date

feed_bp = Blueprint('feed', __name__, url_prefix='/feed')


def _parse_date(val, default=None):
    if not val:
        return default
    try:
        return datetime.strptime(val, '%Y-%m-%d').date()
    except ValueError:
        return default


@feed_bp.route('/')
@login_required
@worker_required
def inventory():
    items = FeedInventory.query.filter_by(is_active=True).order_by(FeedInventory.feed_name).all()
    from sqlalchemy import func
    stock_summary = db.session.query(
        FeedInventory.feed_name,
        FeedInventory.unit,
        func.coalesce(func.sum(FeedInventory.quantity_in_stock), 0).label('quantity'),
        func.coalesce(func.max(FeedInventory.reorder_level), 0).label('reorder_level'),
    ).filter(FeedInventory.is_active.is_(True)).group_by(FeedInventory.feed_name, FeedInventory.unit).order_by(FeedInventory.feed_name).all()
    return render_template('feed/inventory.html', items=items, stock_summary=stock_summary)


@feed_bp.route('/add', methods=['GET', 'POST'])
@login_required
@supervisor_required
def add():
    if request.method == 'POST':
        f = FeedInventory(
            feed_name=request.form.get('feed_name'),
            feed_category=request.form.get('feed_category') or None,
            quantity_in_stock=float(request.form.get('quantity_in_stock') or 0),
            unit=request.form.get('unit') or 'bags',
            unit_cost=float(request.form.get('unit_cost') or 0) or None,
            reorder_level=float(request.form.get('reorder_level') or 10),
            supplier=request.form.get('supplier') or None,
            date_received=_parse_date(request.form.get('date_received'), date.today()),
            notes=request.form.get('notes') or None
        )
        db.session.add(f)
        db.session.commit()
        flash('Feed stock added.', 'success')
        return redirect(url_for('feed.inventory'))
    return render_template('feed/form.html', item=None, mode='add')


@feed_bp.route('/<int:item_id>/edit', methods=['GET', 'POST'])
@login_required
@supervisor_required
def edit(item_id):
    item = FeedInventory.query.get_or_404(item_id)
    if request.method == 'POST':
        item.feed_name = request.form.get('feed_name')
        item.feed_category = request.form.get('feed_category') or None
        item.quantity_in_stock = float(request.form.get('quantity_in_stock') or 0)
        item.unit = request.form.get('unit') or 'bags'
        item.unit_cost = float(request.form.get('unit_cost') or 0) or None
        item.reorder_level = float(request.form.get('reorder_level') or 10)
        item.supplier = request.form.get('supplier') or None
        item.date_received = _parse_date(request.form.get('date_received'), item.date_received)
        item.notes = request.form.get('notes') or None
        db.session.commit()
        flash('Feed stock updated (including quantity left).', 'success')
        return redirect(url_for('feed.inventory'))
    return render_template('feed/form.html', item=item, mode='edit')


@feed_bp.route('/<int:item_id>/delete', methods=['POST'])
@login_required
@supervisor_required
def delete(item_id):
    item = FeedInventory.query.get_or_404(item_id)
    name = item.feed_name
    # Keep feed rows because legacy log tables may reference them by FK.
    item.is_active = False
    db.session.commit()
    flash(f'Feed "{name}" archived from active stock. Its balance and usage history were kept.', 'info')
    return redirect(url_for('feed.inventory'))


@feed_bp.route('/log', methods=['GET', 'POST'])
@login_required
@worker_required
def log():
    feeds = FeedInventory.query.filter_by(is_active=True).order_by(FeedInventory.feed_name).all()
    if request.method == 'POST':
        try:
            feed_id = int(request.form.get('feed_id'))
            qty = float(request.form.get('quantity_given') or 0)
        except (TypeError, ValueError):
            flash('Choose a feed item and enter a valid amount.', 'danger')
            return redirect(url_for('feed.log'))
        if qty <= 0:
            flash('Feed usage must be greater than zero.', 'danger')
            return redirect(url_for('feed.log'))
        feed = FeedInventory.query.filter_by(id=feed_id, is_active=True).first()
        if not feed:
            flash('That feed item is no longer active. Refresh and choose another item.', 'danger')
            return redirect(url_for('feed.log'))
        fl = FeedLog(
            feed_id=feed_id,
            quantity_given=qty,
            unit=request.form.get('unit') or 'bags',
            animal_type=request.form.get('animal_type') or None,
            date_given=_parse_date(request.form.get('date_given'), date.today()),
            notes=request.form.get('notes') or None,
            fed_by=current_user.id
        )
        feed.quantity_in_stock = (feed.quantity_in_stock or 0) - qty
        db.session.add(fl)
        db.session.commit()
        flash('Feed usage logged and stock reduced.', 'success')
        if feed.quantity_in_stock < 0:
            flash(f'{feed.feed_name} is short by {abs(feed.quantity_in_stock):g} {feed.unit}. Restock or correct the inventory balance.', 'warning')
        return redirect(url_for('feed.log_list'))
    return render_template('feed/log_form.html', feeds=feeds)


@feed_bp.route('/logs')
@login_required
@worker_required
def log_list():
    items = FeedLog.query.order_by(FeedLog.date_given.desc()).limit(50).all()
    return render_template('feed/logs.html', items=items)
