from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from database import db
from models import User
from utils.permissions import admin_required

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')

@admin_bp.route('/users')
@login_required
@admin_required
def users():
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template('admin/users.html', users=users)

@admin_bp.route('/users/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_user():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        email = (request.form.get('email') or '').strip()
        password = request.form.get('password') or ''
        full_name = (request.form.get('full_name') or '').strip()
        role = request.form.get('role')
        if not username or not email or not password or not full_name or role not in ('security', 'worker', 'supervisor', 'admin'):
            flash('Enter a name, username, email, password, and valid role.', 'danger')
            return redirect(url_for('admin.add_user'))
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('admin.add_user'))
        if User.query.filter_by(email=email).first():
            flash('Email already exists.', 'danger')
            return redirect(url_for('admin.add_user'))
        u = User(
            username=username,
            email=email,
            full_name=full_name,
            phone=request.form.get('phone'),
            role=role,
            is_active=True
        )
        u.set_password(password)
        db.session.add(u)
        db.session.commit()
        flash('User created.', 'success')
        return redirect(url_for('admin.users'))
    return render_template('admin/user_form.html', user=None)

@admin_bp.route('/users/<int:user_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_user(user_id):
    user = User.query.get_or_404(user_id)
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        email = (request.form.get('email') or '').strip()
        if User.query.filter(User.id != user.id, User.username == username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('admin.edit_user', user_id=user.id))
        if User.query.filter(User.id != user.id, User.email == email).first():
            flash('Email already exists.', 'danger')
            return redirect(url_for('admin.edit_user', user_id=user.id))
        role = request.form.get('role')
        full_name = (request.form.get('full_name') or '').strip()
        if not username or not email or not full_name or role not in ('security', 'worker', 'supervisor', 'admin'):
            flash('Enter a name, username, email, and valid role.', 'danger')
            return redirect(url_for('admin.edit_user', user_id=user.id))
        active = request.form.get('is_active') == '1'
        if user.id == current_user.id and (not active or role != 'admin'):
            flash('You cannot deactivate or remove your own admin access.', 'danger')
            return redirect(url_for('admin.edit_user', user_id=user.id))
        if user.is_admin() and (not active or role != 'admin') and User.query.filter_by(role='admin', is_active=True).count() <= 1:
            flash('Keep at least one active admin account.', 'danger')
            return redirect(url_for('admin.edit_user', user_id=user.id))
        user.username = username
        user.email = email
        user.full_name = full_name
        user.phone = (request.form.get('phone') or '').strip() or None
        user.role = role
        user.is_active = active
        password = request.form.get('password') or ''
        if password:
            user.set_password(password)
        db.session.commit()
        flash('User updated.', 'success')
        return redirect(url_for('admin.users'))
    return render_template('admin/user_form.html', user=user)
