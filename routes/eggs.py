from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models import EggCollection, EggInventory
from datetime import datetime, date

eggs_bp = Blueprint('eggs', __name__, url_prefix='/eggs')

@eggs_bp.route('/')
@login_required
def inventory():
    items = EggInventory.query.order_by(EggInventory.created_at.desc()).all()
    return render_template('eggs/inventory.html', items=items)

@eggs_bp.route('/collect', methods=['GET', 'POST'])
@login_required
def collect():
    if request.method == 'POST':
        c = EggCollection(
            collection_date=datetime.strptime(request.form.get('collection_date'), '%Y-%m-%d').date() if request.form.get('collection_date') else date.today(),
            good_eggs=int(request.form.get('good_eggs') or 0),
            broken_eggs=int(request.form.get('broken_eggs') or 0),
            soft_shell=int(request.form.get('soft_shell') or 0),
            source_batch=request.form.get('source_batch'),
            notes=request.form.get('notes'),
            collected_by=current_user.id
        )
        db.session.add(c)
        db.session.commit()
        flash('Egg collection recorded.', 'success')
        return redirect(url_for('eggs.collections'))
    return render_template('eggs/collect.html')

@eggs_bp.route('/collections')
@login_required
def collections():
    items = EggCollection.query.order_by(EggCollection.collection_date.desc()).limit(60).all()
    return render_template('eggs/collections.html', items=items)
