from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models import EggCollection, EggInventory
from utils.permissions import worker_required, supervisor_required
from utils.stock import egg_stock_summary
from datetime import datetime, date

eggs_bp = Blueprint('eggs', __name__, url_prefix='/eggs')


def _parse_date(val, default=None):
    if not val:
        return default
    try:
        return datetime.strptime(val, '%Y-%m-%d').date()
    except ValueError:
        return default


@eggs_bp.route('/')
@login_required
@worker_required
def inventory():
    items = EggInventory.query.order_by(EggInventory.created_at.desc()).all()
    return render_template('eggs/inventory.html', items=items, stock=egg_stock_summary())


@eggs_bp.route('/add', methods=['GET', 'POST'])
@login_required
@supervisor_required
def add_stock():
    if request.method == 'POST':
        e = EggInventory(
            egg_type=request.form.get('egg_type') or 'Chicken',
            grade=request.form.get('grade') or None,
            source_batch=request.form.get('source_batch') or None,
            crates_in_stock=int(request.form.get('crates_in_stock') or 0),
            loose_eggs=int(request.form.get('loose_eggs') or 0),
            price_per_crate=float(request.form.get('price_per_crate') or 0) or None,
            price_per_egg=float(request.form.get('price_per_egg') or 0) or None,
            reorder_level=int(request.form.get('reorder_level') or 10),
            collection_date=_parse_date(request.form.get('collection_date'), date.today()),
            status=request.form.get('status') or 'Available',
            notes=request.form.get('notes') or None,
            created_by=current_user.id
        )
        db.session.add(e)
        db.session.commit()
        flash('Egg stock added.', 'success')
        return redirect(url_for('eggs.inventory'))
    return render_template('eggs/stock_form.html', item=None, mode='add')


@eggs_bp.route('/<int:item_id>/edit', methods=['GET', 'POST'])
@login_required
@supervisor_required
def edit_stock(item_id):
    item = EggInventory.query.get_or_404(item_id)
    if request.method == 'POST':
        item.egg_type = request.form.get('egg_type') or 'Chicken'
        item.grade = request.form.get('grade') or None
        item.source_batch = request.form.get('source_batch') or None
        item.crates_in_stock = int(request.form.get('crates_in_stock') or 0)
        item.loose_eggs = int(request.form.get('loose_eggs') or 0)
        item.price_per_crate = float(request.form.get('price_per_crate') or 0) or None
        item.price_per_egg = float(request.form.get('price_per_egg') or 0) or None
        item.reorder_level = int(request.form.get('reorder_level') or 10)
        item.collection_date = _parse_date(request.form.get('collection_date'), item.collection_date)
        item.status = request.form.get('status') or 'Available'
        item.notes = request.form.get('notes') or None
        db.session.commit()
        flash('Egg stock updated.', 'success')
        return redirect(url_for('eggs.inventory'))
    return render_template('eggs/stock_form.html', item=item, mode='edit')


@eggs_bp.route('/<int:item_id>/delete', methods=['POST'])
@login_required
@supervisor_required
def delete_stock(item_id):
    item = EggInventory.query.get_or_404(item_id)
    db.session.delete(item)
    db.session.commit()
    flash('Egg stock entry deleted.', 'info')
    return redirect(url_for('eggs.inventory'))


@eggs_bp.route('/collect', methods=['GET', 'POST'])
@login_required
@worker_required
def collect():
    if request.method == 'POST':
        try:
            counts = [int(request.form.get(name) or 0) for name in ('good_eggs', 'broken_eggs', 'soft_shell')]
        except (TypeError, ValueError):
            flash('Enter whole egg counts.', 'danger')
            return redirect(url_for('eggs.collect'))
        if any(value < 0 for value in counts):
            flash('Egg counts cannot be negative.', 'danger')
            return redirect(url_for('eggs.collect'))
        c = EggCollection(
            collection_date=_parse_date(request.form.get('collection_date'), date.today()),
            good_eggs=counts[0],
            broken_eggs=counts[1],
            soft_shell=counts[2],
            source_batch=request.form.get('source_batch') or None,
            notes=request.form.get('notes') or None,
            collected_by=current_user.id
        )
        db.session.add(c)
        db.session.commit()
        flash('Egg collection recorded.', 'success')
        return redirect(url_for('eggs.collections'))
    return render_template('eggs/collect.html')


@eggs_bp.route('/collections')
@login_required
@worker_required
def collections():
    items = EggCollection.query.order_by(EggCollection.collection_date.desc()).limit(60).all()
    return render_template('eggs/collections.html', items=items)
