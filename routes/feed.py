from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models import FeedInventory, FeedLog
from datetime import datetime, date

feed_bp = Blueprint('feed', __name__, url_prefix='/feed')

@feed_bp.route('/')
@login_required
def inventory():
    items = FeedInventory.query.order_by(FeedInventory.feed_name).all()
    return render_template('feed/inventory.html', items=items)

@feed_bp.route('/add', methods=['GET', 'POST'])
@login_required
def add():
    if request.method == 'POST':
        f = FeedInventory(
            feed_name=request.form.get('feed_name'),
            feed_category=request.form.get('feed_category'),
            quantity_in_stock=float(request.form.get('quantity_in_stock') or 0),
            unit=request.form.get('unit') or 'bags',
            unit_cost=float(request.form.get('unit_cost') or 0) or None,
            reorder_level=float(request.form.get('reorder_level') or 10),
            supplier=request.form.get('supplier'),
            notes=request.form.get('notes')
        )
        db.session.add(f)
        db.session.commit()
        flash('Feed stock added.', 'success')
        return redirect(url_for('feed.inventory'))
    return render_template('feed/form.html', item=None)

@feed_bp.route('/log', methods=['GET', 'POST'])
@login_required
def log():
    feeds = FeedInventory.query.all()
    if request.method == 'POST':
        feed_id = int(request.form.get('feed_id'))
        qty = float(request.form.get('quantity_given') or 0)
        fl = FeedLog(
            feed_id=feed_id,
            quantity_given=qty,
            unit=request.form.get('unit') or 'bags',
            animal_type=request.form.get('animal_type'),
            date_given=datetime.strptime(request.form.get('date_given'), '%Y-%m-%d').date() if request.form.get('date_given') else date.today(),
            notes=request.form.get('notes'),
            fed_by=current_user.id
        )
        feed = FeedInventory.query.get(feed_id)
        if feed:
            feed.quantity_in_stock = max(0, (feed.quantity_in_stock or 0) - qty)
        db.session.add(fl)
        db.session.commit()
        flash('Feed usage logged.', 'success')
        return redirect(url_for('feed.log_list'))
    return render_template('feed/log_form.html', feeds=feeds)

@feed_bp.route('/logs')
@login_required
def log_list():
    items = FeedLog.query.order_by(FeedLog.date_given.desc()).limit(50).all()
    return render_template('feed/logs.html', items=items)
