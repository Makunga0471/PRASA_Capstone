# ---------------------------------------------------------------
# Paste into app.py (below your existing admin routes).
# Written for Flask-SQLAlchemy, to match TrainService.query.all().
# CHECK the "User" fields marked  <-- ADJUST  against your model.
# ---------------------------------------------------------------
from flask import request, redirect, flash, abort, render_template
from werkzeug.security import generate_password_hash

# ---- New tables (db.create_all() creates them; existing tables are untouched) ----
class RoutePricing(db.Model):
    __tablename__ = 'route_pricing'
    route_key       = db.Column(db.String(40), primary_key=True)
    name            = db.Column(db.String(80))
    morning_price   = db.Column(db.Float)   # 05:00-11:00
    afternoon_price = db.Column(db.Float)   # 12:00-18:00

class UserPermission(db.Model):
    __tablename__ = 'user_permission'
    user_id     = db.Column(db.Integer, primary_key=True)
    permissions = db.Column(db.Text, default='')

ALLOWED_ROLES = {'operator', 'driver', 'admin'}
ALLOWED_PERMS = {'view_reports','manage_trains','manage_incidents','manage_alerts',
                 'manage_work_orders','set_pricing','manage_users'}

def seed_route_pricing():
    if RoutePricing.query.count() == 0:
        db.session.add_all([
            RoutePricing(route_key='chris_han_ct',  name='Chris Han ⇄ Cape Town',  morning_price=7, afternoon_price=12),
            RoutePricing(route_key='bellville_ct',  name='Bellville ⇄ Cape Town',  morning_price=8, afternoon_price=13),
            RoutePricing(route_key='cape_flats_ct', name='Cape Flats ⇄ Cape Town', morning_price=5, afternoon_price=10),
        ])
        db.session.commit()

with app.app_context():
    db.create_all()
    seed_route_pricing()

def _perms_from_form():
    return ','.join(p for p in request.form.getlist('permissions') if p in ALLOWED_PERMS)

# IMPORTANT: use the same decorator(s) your other admin routes use (e.g. @login_required + @admin_required)
@app.route('/admin/route-pricing', methods=['POST'])
@login_required
@admin_required
def admin_route_pricing():
    r = RoutePricing.query.get_or_404(request.form['route_key'])
    r.morning_price   = float(request.form['morning_price'])
    r.afternoon_price = float(request.form['afternoon_price'])
    db.session.commit()
    flash('Prices updated')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/users/create', methods=['POST'])
@login_required
@admin_required
def admin_create_user():
    role = request.form['role']
    if role not in ALLOWED_ROLES:
        abort(400)
    u = User(                                           # <-- ADJUST field names to your User model
        username=request.form['email'],                 # <-- ADJUST
        email=request.form['email'],                    # <-- ADJUST
        password_hash=generate_password_hash(request.form['password']),  # <-- ADJUST (or "password")
        role=role,
    )
    db.session.add(u)
    db.session.flush()                                  # gets u.id
    db.session.add(UserPermission(user_id=u.id, permissions=_perms_from_form()))
    db.session.commit()
    flash('User created')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/users/<int:user_id>/update', methods=['POST'])
@login_required
@admin_required
def admin_update_user(user_id):
    role = request.form['role']
    if role not in ALLOWED_ROLES:
        abort(400)
    u = User.query.get_or_404(user_id)
    u.role = role
    up = UserPermission.query.get(user_id) or UserPermission(user_id=user_id)
    up.permissions = _perms_from_form()
    db.session.add(up)
    db.session.commit()
    flash('User updated')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/reports/<report>')
@login_required
@admin_required
def admin_report(report):
    if report not in {'incidents','alerts','work_orders','revenue'}:
        abort(404)
    flash(f'{report.replace("_"," ").title()} report is not built yet')
    return redirect(url_for('admin_dashboard'))

# ---- In your existing admin_dashboard() view, extend the render_template call: ----
#   routes = [dict(key=r.route_key, name=r.name, morning_price=r.morning_price,
#                  afternoon_price=r.afternoon_price) for r in RoutePricing.query.all()]
#   perms  = {p.user_id: p.permissions.split(',') for p in UserPermission.query.all()}
#   users  = [dict(user_id=u.id, full_name=getattr(u,'full_name',None) or u.username,
#                  email=u.email, role=u.role, permissions=perms.get(u.id, []))
#             for u in User.query.all()]
#   return render_template('admin/dashboard.html', stats=stats, trains=TrainService.query.all(),
#                          routes=routes, users=users, ...keep your existing arguments...)
