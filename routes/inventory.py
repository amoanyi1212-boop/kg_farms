from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models import Poultry, Livestock, MortalityLog
from datetime import datetime, date

inventory_bp = Blueprint('inventory', __name__, url_prefix='/inventory')

@inventory_bp.route('/poultry')
@login_required
def poultry():
    items = Poultry.query.order_by(Poultry.created_at.desc()).all()
    return render_template('inventory/poultry.html', items=items)

@inventory_bp.route('/poultry/add', methods=['GET', 'POST'])
@login_required
def add_poultry():
    if request.method == 'POST':
        p = Poultry(
            bird_type=request.form.get('bird_type'),
            breed=request.form.get('breed'),
            batch_name=request.form.get('batch_name'),
            quantity=int(request.form.get('quantity') or 0),
            age_weeks=int(request.form.get('age_weeks') or 0) or None,
            housing=request.form.get('housing'),
            unit_price=float(request.form.get('unit_price') or 0) or None,
            notes=request.form.get('notes'),
            created_by=current_user.id
        )
        db.session.add(p)
        db.session.commit()
        flash('Poultry batch added.', 'success')
        return redirect(url_for('inventory.poultry'))
    return render_template('inventory/poultry_form.html', item=None)

@inventory_bp.route('/livestock')
@login_required
def livestock():
    items = Livestock.query.order_by(Livestock.created_at.desc()).all()
    return render_template('inventory/livestock.html', items=items)

@inventory_bp.route('/livestock/add', methods=['GET', 'POST'])
@login_required
def add_livestock():
    if request.method == 'POST':
        l = Livestock(
            animal_type=request.form.get('animal_type'),
            breed=request.form.get('breed'),
            tag_id=request.form.get('tag_id') or None,
            batch_name=request.form.get('batch_name'),
            quantity=int(request.form.get('quantity') or 1),
            gender=request.form.get('gender'),
            health_status=request.form.get('health_status') or 'Healthy',
            housing=request.form.get('housing'),
            unit_price=float(request.form.get('unit_price') or 0) or None,
            notes=request.form.get('notes'),
            created_by=current_user.id
        )
        db.session.add(l)
        db.session.commit()
        flash('Livestock added.', 'success')
        return redirect(url_for('inventory.livestock'))
    return render_template('inventory/livestock_form.html', item=None)

@inventory_bp.route('/mortality')
@login_required
def mortality():
    items = MortalityLog.query.order_by(MortalityLog.date_of_death.desc()).limit(50).all()
    return render_template('inventory/mortality.html', items=items)

@inventory_bp.route('/mortality/add', methods=['GET', 'POST'])
@login_required
def add_mortality():
    if request.method == 'POST':
        m = MortalityLog(
            animal_category=request.form.get('animal_category'),
            animal_type=request.form.get('animal_type'),
            batch_or_tag=request.form.get('batch_or_tag'),
            quantity_dead=int(request.form.get('quantity_dead') or 1),
            cause=request.form.get('cause'),
            date_of_death=datetime.strptime(request.form.get('date_of_death'), '%Y-%m-%d').date() if request.form.get('date_of_death') else date.today(),
            notes=request.form.get('notes'),
            recorded_by=current_user.id
        )
        db.session.add(m)
        db.session.commit()
        flash('Mortality recorded.', 'success')
        return redirect(url_for('inventory.mortality'))
    from datetime import date as _date
    return render_template('inventory/mortality_form.html', today=_date.today().isoformat())
