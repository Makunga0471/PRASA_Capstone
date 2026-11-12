# ---------------------------------------------------------------
# Passenger side. Paste into app.py. Uses RoutePricing from admin_backend_additions.py.
# Names marked  <-- ADJUST  must match your own models / endpoints.
# ---------------------------------------------------------------
from datetime import date, datetime
from flask import request, redirect, flash, abort, url_for
from flask_login import current_user                      # <-- ADJUST if you use session[] instead

VALID_ROUTE_KEYS = {'chris_han_ct', 'bellville_ct', 'cape_flats_ct'}

def fare_for(route_key, departure_hhmm):
    """Admin-set fare: morning = departs before 12:00, afternoon = 12:00 onwards. Same both directions."""
    r = RoutePricing.query.get(route_key)
    if not r:
        abort(400)
    h, m = (int(x) for x in departure_hhmm.split(':'))
    return r.morning_price if h * 60 + m < 12 * 60 else r.afternoon_price

# ---- 1. In your EXISTING passenger_buy_ticket(), compute the price on the server: ----
#   route_key = request.form['route_key']
#   if route_key not in VALID_ROUTE_KEYS: abort(400)
#   qty       = max(1, min(10, int(request.form['quantity'])))
#   unit      = fare_for(route_key, request.form['departure_time'])   # ignore request.form['unit_price']
#   amount    = unit * qty
#   travel    = datetime.strptime(request.form['travel_date'], '%Y-%m-%d').date()
#   if travel < date.today() or travel.weekday() == 6: abort(400)    # no past dates, no Sunday
#   ...save the ticket with: route_name, direction, departure_time, travel_date, quantity, amount,
#      passenger_name, phone, email, ticket_type='single'

# ---- 2. NEW: passenger edits a ticket they bought ----
@app.route('/passenger/ticket/<int:ticket_id>/update', methods=['POST'])
@login_required
def passenger_update_ticket(ticket_id):
    t = Ticket.query.get_or_404(ticket_id)                 # <-- ADJUST model name
    if t.user_id != current_user.id:                       # <-- ADJUST owner field
        abort(403)
    travel = datetime.strptime(request.form['travel_date'], '%Y-%m-%d').date()
    if travel < date.today() or travel.weekday() == 6:
        flash('Pick today or a later date, Monday to Saturday.')
        return redirect(request.referrer or url_for('passenger_dashboard'))   # <-- ADJUST endpoint
    t.passenger_name = request.form['passenger_name'].strip()
    t.phone          = request.form['phone'].strip()       # add phone/email columns if the Ticket table lacks them
    t.email          = request.form['email'].strip()
    t.travel_date    = travel                              # fare and departure time stay the same
    db.session.commit()
    flash('Ticket updated')
    return redirect(request.referrer or url_for('passenger_dashboard'))       # <-- ADJUST endpoint

# ---- 3. In your passenger dashboard view, pass the admin prices (same shape as the admin page): ----
#   routes = [dict(key=r.route_key, name=r.name, morning_price=r.morning_price,
#                  afternoon_price=r.afternoon_price) for r in RoutePricing.query.all()]
#   return render_template('passenger/dashboard.html', ..., routes=routes)


# ---- 4. NEW: delete expired tickets (a passenger can only delete their own, and only once expired) ----
def ticket_is_expired(t):
    end = getattr(t, 'expiry_date', None) or t.travel_date      # date or datetime
    if end is None:
        return False
    if isinstance(end, datetime):
        return end < datetime.now()
    return end < date.today()                                    # date-only: expires at end of that day

@app.route('/passenger/ticket/<int:ticket_id>/delete', methods=['POST'])
@login_required
def passenger_delete_ticket(ticket_id):
    t = Ticket.query.get_or_404(ticket_id)                       # <-- ADJUST model name
    if t.user_id != current_user.id:                             # <-- ADJUST owner field
        abort(403)
    if not ticket_is_expired(t):
        flash('Only expired tickets can be deleted.')
    else:
        db.session.delete(t)
        db.session.commit()
        flash('Expired ticket deleted')
    return redirect(request.referrer or url_for('passenger_dashboard'))       # <-- ADJUST endpoint

@app.route('/passenger/tickets/delete-expired', methods=['POST'])
@login_required
def passenger_delete_expired_tickets():
    n = 0
    for t in Ticket.query.filter_by(user_id=current_user.id).all():           # <-- ADJUST
        if ticket_is_expired(t):
            db.session.delete(t); n += 1
    db.session.commit()
    flash(f'{n} expired ticket(s) deleted')
    return redirect(request.referrer or url_for('passenger_dashboard'))       # <-- ADJUST endpoint

# ---- 5. So the route taken shows on every ticket, make sure passenger_buy_ticket SAVES these form fields: ----
#   route_name (e.g. "Chris Han ⇄ Cape Town"), direction (e.g. "Chris Han to Cape Town"), departure_time
