from functools import wraps

from flask import flash, redirect, url_for
from flask_login import current_user


ROLE_LABELS = {
    'security': 'Security',
    'worker': 'Worker',
    'supervisor': 'Supervisor',
    'admin': 'Admin',
}


def roles_required(*roles):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated or current_user.role not in roles:
                flash('You do not have permission to access that page.', 'danger')
                return redirect(url_for('dashboard.index'))
            return view(*args, **kwargs)
        return wrapped
    return decorate


def admin_required(view):
    return roles_required('admin')(view)


def supervisor_required(view):
    return roles_required('supervisor', 'admin')(view)


def worker_required(view):
    return roles_required('worker', 'supervisor', 'admin')(view)
