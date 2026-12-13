from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models import Poultry, Livestock, MortalityLog
from utils.permissions import worker_required, supervisor_required, roles_required
from datetime import datetime, date

inventory_bp = Blueprint('inventory', __name__, url_prefix='/inventory')


def _parse_date(val, default=None):
    if not val:
        return default
    try:
        return datetime.strptime(val, '%Y-%m-%d').date()
    except ValueError:
        return default


# ─── Poultry ───────────────────────────────────────────────

@inventory_bp.route('/poultry')
@login_required
@supervisor_required
def poultry():
    items = Poultry.query.order_by(Poultry.date_acquired.desc(), Poultry.created_at.desc()).all()
    return render_template('inventory/poultry.html', items=items)


@inventory_bp.route('/poultry/add', methods=['GET', 'POST'])
@login_required
@supervisor_required
def add_poultry():
    if request.method == 'POST':
        acquired = _parse_date(request.form.get('date_acquired'), date.today())
        # auto-set age_weeks from arrival date for any legacy use
        age_w = (date.today() - acquired).days // 7 if acquired else None
        p = Poultry(
            bird_type=request.form.get('bird_type'),
            breed=request.form.get('breed') or None,
            batch_name=request.form.get('batch_name'),
            quantity=int(request.form.get('quantity') or 0),
            age_weeks=age_w,
            date_acquired=acquired,
            housing=request.form.get('housing') or None,
            unit_price=float(request.form.get('unit_price') or 0) or None,
            avg_weight_kg=float(request.form.get('avg_weight_kg') or 0) or None,
            status=request.form.get('status') or 'Active',
            notes=request.form.get('notes') or None,
            created_by=current_user.id
        )
        db.session.add(p)
        db.session.commit()
        flash('Poultry batch added. Age is calculated from arrival date.', 'success')
        return redirect(url_for('inventory.poultry'))
    return render_template('inventory/poultry_form.html', item=None, mode='add')


@inventory_bp.route('/poultry/<int:item_id>/edit', methods=['GET', 'POST'])
@login_required
@supervisor_required
def edit_poultry(item_id):
    item = Poultry.query.get_or_404(item_id)
    if request.method == 'POST':
        acquired = _parse_date(request.form.get('date_acquired'), item.date_acquired or date.today())
        item.bird_type = request.form.get('bird_type')
        item.breed = request.form.get('breed') or None
        item.batch_name = request.form.get('batch_name')
        item.quantity = int(request.form.get('quantity') or 0)
        item.date_acquired = acquired
        item.age_weeks = (date.today() - acquired).days // 7 if acquired else None
        item.housing = request.form.get('housing') or None
        item.unit_price = float(request.form.get('unit_price') or 0) or None
        item.avg_weight_kg = float(request.form.get('avg_weight_kg') or 0) or None
        item.status = request.form.get('status') or 'Active'
        item.notes = request.form.get('notes') or None
        db.session.commit()
        flash('Poultry batch updated. Age recalculated from arrival date.', 'success')
        return redirect(url_for('inventory.poultry'))
    return render_template('inventory/poultry_form.html', item=item, mode='edit')


@inventory_bp.route('/poultry/<int:item_id>/delete', methods=['POST'])
@login_required
@supervisor_required
def delete_poultry(item_id):
    item = Poultry.query.get_or_404(item_id)
    name = item.batch_name
    db.session.delete(item)
    db.session.commit()
    flash(f'Batch "{name}" deleted.', 'info')
    return redirect(url_for('inventory.poultry'))


# ─── Livestock ─────────────────────────────────────────────

@inventory_bp.route('/livestock')
@login_required
@supervisor_required
def livestock():
    items = Livestock.query.order_by(Livestock.created_at.desc()).all()
    return render_template('inventory/livestock.html', items=items)


@inventory_bp.route('/livestock/add', methods=['GET', 'POST'])
@login_required
@supervisor_required
def add_livestock():
    if request.method == 'POST':
        l = Livestock(
            animal_type=request.form.get('animal_type'),
            breed=request.form.get('breed') or None,
            tag_id=request.form.get('tag_id') or None,
            batch_name=request.form.get('batch_name') or None,
            quantity=int(request.form.get('quantity') or 1),
            gender=request.form.get('gender') or None,
            health_status=request.form.get('health_status') or 'Healthy',
            housing=request.form.get('housing') or None,
            unit_price=float(request.form.get('unit_price') or 0) or None,
            notes=request.form.get('notes') or None,
            created_by=current_user.id
        )
        db.session.add(l)
        db.session.commit()
        flash('Livestock added.', 'success')
        return redirect(url_for('inventory.livestock'))
    return render_template('inventory/livestock_form.html', item=None)


@inventory_bp.route('/livestock/<int:item_id>/edit', methods=['GET', 'POST'])
@login_required
@supervisor_required
def edit_livestock(item_id):
    item = Livestock.query.get_or_404(item_id)
    if request.method == 'POST':
        item.animal_type = request.form.get('animal_type')
        item.breed = request.form.get('breed') or None
        item.tag_id = request.form.get('tag_id') or None
        item.batch_name = request.form.get('batch_name') or None
        item.quantity = int(request.form.get('quantity') or 1)
        item.gender = request.form.get('gender') or None
        item.health_status = request.form.get('health_status') or 'Healthy'
        item.housing = request.form.get('housing') or None
        item.unit_price = float(request.form.get('unit_price') or 0) or None
        item.status = request.form.get('status') or 'Available'
        item.notes = request.form.get('notes') or None
        db.session.commit()
        flash('Livestock updated.', 'success')
        return redirect(url_for('inventory.livestock'))
    return render_template('inventory/livestock_form.html', item=item, mode='edit')


# ─── Mortality ─────────────────────────────────────────────

@inventory_bp.route('/mortality')
@login_required
@roles_required('security', 'worker', 'supervisor', 'admin')
def mortality():
    items = MortalityLog.query.order_by(MortalityLog.date_of_death.desc()).limit(50).all()
    return render_template('inventory/mortality.html', items=items)


@inventory_bp.route('/mortality/add', methods=['GET', 'POST'])
@login_required
@worker_required
def add_mortality():
    if request.method == 'POST':
        m = MortalityLog(
            animal_category=request.form.get('animal_category'),
            animal_type=request.form.get('animal_type'),
            batch_or_tag=request.form.get('batch_or_tag'),
            quantity_dead=int(request.form.get('quantity_dead') or 1),
            cause=request.form.get('cause'),
            date_of_death=_parse_date(request.form.get('date_of_death'), date.today()),
            notes=request.form.get('notes'),
            recorded_by=current_user.id
        )
        db.session.add(m)
        db.session.commit()
        flash('Mortality recorded.', 'success')
        return redirect(url_for('inventory.mortality'))
    return render_template('inventory/mortality_form.html', item=None, today=date.today().isoformat())


@inventory_bp.route('/mortality/<int:item_id>/edit', methods=['GET', 'POST'])
@login_required
@supervisor_required
def edit_mortality(item_id):
    item = MortalityLog.query.get_or_404(item_id)
    if item.source_log_id:
        flash('This mortality entry is linked to a daily log. Edit the daily log to change it.', 'info')
        return redirect(url_for('logbook.edit', entry_id=item.source_log_id))
    if request.method == 'POST':
        item.animal_category = request.form.get('animal_category')
        item.animal_type = request.form.get('animal_type') or None
        item.batch_or_tag = request.form.get('batch_or_tag') or None
        item.quantity_dead = max(1, int(request.form.get('quantity_dead') or 1))
        item.cause = request.form.get('cause') or None
        item.date_of_death = _parse_date(request.form.get('date_of_death'), item.date_of_death)
        item.notes = request.form.get('notes') or None
        db.session.commit()
        flash('Mortality record updated.', 'success')
        return redirect(url_for('inventory.mortality'))
    return render_template('inventory/mortality_form.html', item=item, today=item.date_of_death.isoformat())


@inventory_bp.route('/mortality/<int:item_id>/delete', methods=['POST'])
@login_required
@supervisor_required
def delete_mortality(item_id):
    item = MortalityLog.query.get_or_404(item_id)
    if item.source_log_id:
        flash('This mortality entry is linked to a daily log. Edit the daily log to remove the death count.', 'info')
    else:
        db.session.delete(item)
        db.session.commit()
        flash('Mortality record deleted.', 'success')
    return redirect(url_for('inventory.mortality'))
