import os, uuid, random, string
from datetime import datetime, timezone, timedelta, time as dtime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
# Set SECRET_KEY in a .env file for anything beyond local development.
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-only-change-me')
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///prasa_sdms.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
# Session cookie hardening (Secure is opt-in because the dev server uses plain HTTP).
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = os.getenv('SESSION_COOKIE_SECURE', '0') == '1'

db = SQLAlchemy(app)

# Account lockout policy (Design Phase Algorithm 2)
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def utcnow():
    """Naive UTC timestamp (SQLite stores naive datetimes)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------- MODELS
class Role(db.Model):
    __tablename__ = 'roles'
    role_id = db.Column(db.Integer, primary_key=True)
    role_name = db.Column(db.String(50), unique=True, nullable=False)


class User(db.Model):
    __tablename__ = 'users'
    user_id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey('roles.role_id'), nullable=False)
    full_name = db.Column(db.String(100), default='')
    status = db.Column(db.String(20), default='active')
    failed_attempts = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime, nullable=True)
    role = db.relationship('Role')


class RailwayLine(db.Model):
    __tablename__ = 'railway_lines'
    line_id = db.Column(db.Integer, primary_key=True)
    line_name = db.Column(db.String(100), nullable=False)
    ticket_price = db.Column(db.Float, default=18.50)
    total_km = db.Column(db.Float, default=0)


class Station(db.Model):
    __tablename__ = 'stations'
    station_id = db.Column(db.Integer, primary_key=True)
    station_name = db.Column(db.String(100), nullable=False)
    line_id = db.Column(db.Integer, db.ForeignKey('railway_lines.line_id'))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)


class TrainService(db.Model):
    __tablename__ = 'train_services'
    service_id = db.Column(db.Integer, primary_key=True)
    service_number = db.Column(db.String(20), unique=True, nullable=False)
    line_id = db.Column(db.Integer, db.ForeignKey('railway_lines.line_id'))
    origin_station_id = db.Column(db.Integer, db.ForeignKey('stations.station_id'))
    destination_station_id = db.Column(db.Integer, db.ForeignKey('stations.station_id'))
    status = db.Column(db.String(20), default='on-time')
    delay_minutes = db.Column(db.Integer, default=0)
    platform_number = db.Column(db.String(10), default='1')
    capacity = db.Column(db.Integer, default=800)
    occupancy = db.Column(db.Integer, default=0)
    last_departure = db.Column(db.DateTime, nullable=True)
    last_arrival = db.Column(db.DateTime, nullable=True)
    gps_latitude = db.Column(db.Float)
    gps_longitude = db.Column(db.Float)
    speed_kmh = db.Column(db.Float, default=0)
    signal_status = db.Column(db.String(10), default='green')
    waiting_reason = db.Column(db.String(200), default='')
    motion_state = db.Column(db.String(20), default='moving')


class TrainSchedule(db.Model):
    __tablename__ = 'train_schedules'
    schedule_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    service_id = db.Column(db.Integer, db.ForeignKey('train_services.service_id'), nullable=False)
    day_of_week = db.Column(db.String(10), nullable=False)
    departure_time = db.Column(db.Time, nullable=False)
    arrival_time = db.Column(db.Time, nullable=False)
    origin_station_id = db.Column(db.Integer, db.ForeignKey('stations.station_id'))
    destination_station_id = db.Column(db.Integer, db.ForeignKey('stations.station_id'))
    platform_number = db.Column(db.String(10), default='1')
    is_active = db.Column(db.Boolean, default=True)
    service = db.relationship('TrainService')


class Ticket(db.Model):
    __tablename__ = 'tickets'
    ticket_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    qr_code = db.Column(db.String(30), unique=True, nullable=False)
    user_id = db.Column(db.String(36), db.ForeignKey('users.user_id'), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey('train_services.service_id'), nullable=False)
    price = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='valid')
    purchase_date = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    travel_date = db.Column(db.Date, default=lambda: datetime.now(timezone.utc).date())
    seat_number = db.Column(db.String(10), default='')
    user = db.relationship('User')
    service = db.relationship('TrainService')


class PlatformChangeLog(db.Model):
    __tablename__ = 'platform_changes'
    change_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    service_id = db.Column(db.Integer, db.ForeignKey('train_services.service_id'))
    old_platform = db.Column(db.String(10))
    new_platform = db.Column(db.String(10))
    changed_by = db.Column(db.String(36), db.ForeignKey('users.user_id'))
    reason = db.Column(db.String(200))
    changed_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


class DelayLog(db.Model):
    __tablename__ = 'delay_logs'
    log_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    service_id = db.Column(db.Integer, db.ForeignKey('train_services.service_id'))
    old_delay = db.Column(db.Integer)
    new_delay = db.Column(db.Integer)
    updated_by = db.Column(db.String(36), db.ForeignKey('users.user_id'))
    reason = db.Column(db.String(200))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


class EmergencyAlert(db.Model):
    __tablename__ = 'emergency_alerts'
    alert_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    service_id = db.Column(db.Integer, db.ForeignKey('train_services.service_id'))
    driver_id = db.Column(db.String(36), db.ForeignKey('users.user_id'))
    alert_type = db.Column(db.String(30), nullable=False)
    message = db.Column(db.Text)
    location_text = db.Column(db.String(200))
    is_resolved = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


class Signal(db.Model):
    __tablename__ = 'signals'
    signal_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    station_id = db.Column(db.Integer, db.ForeignKey('stations.station_id'))
    status = db.Column(db.String(10), default='green')
    controlled_by = db.Column(db.String(36), db.ForeignKey('users.user_id'))


# ------------------------------------------------------------ DECORATORS
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            if session.get('role_name') not in allowed_roles:
                return (
                    jsonify({
                        'error': 'Access denied',
                        'message': 'You do not have permission to access this resource.'
                    }),
                    403
                )
            return f(*args, **kwargs)
        return decorated_function
    return decorator


# ------------------------------------------------------------- DB SETUP
def ensure_lockout_columns():
    """Adds the lockout columns to an existing 'users' table (older databases
    created before DEF-001 was fixed), so the old SQLite file need not be deleted."""
    cols = {c['name'] for c in inspect(db.engine).get_columns('users')}
    with db.engine.begin() as conn:
        if 'failed_attempts' not in cols:
            conn.execute(text('ALTER TABLE users ADD COLUMN failed_attempts INTEGER NOT NULL DEFAULT 0'))
        if 'locked_until' not in cols:
            conn.execute(text('ALTER TABLE users ADD COLUMN locked_until DATETIME'))


def seed_data():
    db.create_all()
    ensure_lockout_columns()
    if Role.query.count() > 0:
        return
    r_pass = Role(role_name='passenger'); r_oper = Role(role_name='operator')
    r_driver = Role(role_name='driver'); r_admin = Role(role_name='admin')
    db.session.add_all([r_pass, r_oper, r_driver, r_admin]); db.session.commit()
    users = [
        User(email='passenger@prasa.co.za', password_hash=generate_password_hash('Passenger123!'), role_id=r_pass.role_id, full_name='Thandi Nkosi - Passenger'),
        User(email='operator@prasa.co.za', password_hash=generate_password_hash('Operator123!'), role_id=r_oper.role_id, full_name='John Petersen - Operator'),
        User(email='driver@prasa.co.za', password_hash=generate_password_hash('Driver123!'), role_id=r_driver.role_id, full_name='Sipho Dlamini - Driver'),
        User(email='admin@prasa.co.za', password_hash=generate_password_hash('Admin123!'), role_id=r_admin.role_id, full_name='Y. Makunga - Admin'),
    ]
    db.session.add_all(users); db.session.commit()
    lines = [
        RailwayLine(line_name='Northern Line', ticket_price=22.50, total_km=46.5),
        RailwayLine(line_name='Central Line', ticket_price=18.50, total_km=32.1),
        RailwayLine(line_name='Southern Line', ticket_price=26.00, total_km=36.8),
    ]
    db.session.add_all(lines); db.session.commit()
    stations = [
        Station(station_name='Cape Town', line_id=1, latitude=-33.9249, longitude=18.4241),
        Station(station_name='Cape Flats', line_id=1, latitude=-33.932, longitude=18.465),
        Station(station_name='Bellville', line_id=1, latitude=-33.896, longitude=18.629),
        Station(station_name='Langa', line_id=2, latitude=-33.945, longitude=18.52),
        Station(station_name='Muizenberg', line_id=3, latitude=-34.107, longitude=18.47),
        Station(station_name="Simon's Town", line_id=3, latitude=-34.192, longitude=18.43),
    ]
    db.session.add_all(stations); db.session.commit()
    st_ids = {s.station_name: s.station_id for s in Station.query.all()}
    trains = [
        TrainService(service_number='5019', line_id=1, origin_station_id=st_ids['Cape Town'], destination_station_id=st_ids['Bellville'], status='on-time', platform_number='1', capacity=1200, occupancy=2, delay_minutes=0, gps_latitude=-33.93, gps_longitude=18.5, speed_kmh=62, signal_status='green', waiting_reason='', motion_state='moving'),
        TrainService(service_number='5021', line_id=2, origin_station_id=st_ids['Cape Town'], destination_station_id=st_ids['Langa'], status='delayed', platform_number='3', capacity=1000, occupancy=5, delay_minutes=18, gps_latitude=-33.94, gps_longitude=18.49, speed_kmh=0, signal_status='red', waiting_reason='Waiting at robot (signal red) - Cape Flats', motion_state='waiting'),
        TrainService(service_number='3204', line_id=3, origin_station_id=st_ids['Cape Town'], destination_station_id=st_ids["Simon's Town"], status='on-time', platform_number='4', capacity=900, occupancy=2, delay_minutes=0, gps_latitude=-34.08, gps_longitude=18.47, speed_kmh=54, signal_status='green', waiting_reason='', motion_state='moving'),
        TrainService(service_number='9101', line_id=2, origin_station_id=st_ids['Cape Town'], destination_station_id=st_ids['Langa'], status='stalled', platform_number='5', capacity=1000, occupancy=8, delay_minutes=42, gps_latitude=-33.95, gps_longitude=18.52, speed_kmh=0, signal_status='red', waiting_reason='Waiting for train 5019 to pass first - Bellville', motion_state='stopped'),
    ]
    db.session.add_all(trains); db.session.commit()

    def t(h, m): return dtime(h, m)
    schedules = [
        (1, 'Monday', t(5, 30), t(6, 15)), (1, 'Tuesday', t(5, 30), t(6, 15)), (1, 'Wednesday', t(5, 30), t(6, 15)),
        (1, 'Thursday', t(5, 30), t(6, 15)), (1, 'Friday', t(5, 30), t(6, 15)), (1, 'Saturday', t(6, 0), t(6, 45)),
        (1, 'Sunday', t(7, 0), t(7, 45)),
        (2, 'Monday', t(6, 10), t(6, 50)), (2, 'Tuesday', t(6, 10), t(6, 50)), (2, 'Saturday', t(7, 30), t(8, 10)),
        (3, 'Monday', t(5, 45), t(6, 40)), (3, 'Tuesday', t(5, 45), t(6, 40)), (3, 'Saturday', t(6, 15), t(7, 10)),
        (4, 'Monday', t(17, 15), t(17, 55)),
    ]
    for sid, day, dep, arr in schedules:
        svc = db.session.get(TrainService, sid)
        if svc:
            db.session.add(TrainSchedule(service_id=sid, day_of_week=day, departure_time=dep, arrival_time=arr,
                                         origin_station_id=svc.origin_station_id,
                                         destination_station_id=svc.destination_station_id,
                                         platform_number=svc.platform_number))
    db.session.commit()
    for s in Station.query.all():
        db.session.add(Signal(station_id=s.station_id, status='green' if random.random() > 0.3 else 'red'))
    db.session.commit()
    passenger = User.query.filter_by(email='passenger@prasa.co.za').first()
    db.session.add(Ticket(qr_code=gen_qr('5019'), user_id=passenger.user_id, service_id=1, price=22.50,
                          status='valid', seat_number='A12'))
    db.session.commit()


def gen_qr(num):
    return f"PRASA-{num}-" + ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))


# ---------------------------------------------------------------- AUTH
@app.route('/')
def index():
    return redirect(url_for('login')) if 'user_id' not in session else redirect(url_for('dashboard'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(email=email).first()
        now = utcnow()

        # Locked account: block even if the password is correct (DEF-001 fix).
        if user and user.locked_until and user.locked_until > now:
            minutes_left = int((user.locked_until - now).total_seconds() // 60) + 1
            flash(f'Account locked after too many failed attempts. Try again in {minutes_left} minute(s).', 'danger')
            return render_template('login.html')

        if user and check_password_hash(user.password_hash, password):
            user.failed_attempts = 0
            user.locked_until = None
            db.session.commit()
            session.clear()
            session['user_id'] = user.user_id
            session['email'] = user.email
            session['role_name'] = user.role.role_name
            session['full_name'] = user.full_name
            return redirect(url_for('dashboard'))

        if user:
            # An expired lock starts a fresh count.
            if user.locked_until and user.locked_until <= now:
                user.locked_until = None
                user.failed_attempts = 0
            user.failed_attempts = (user.failed_attempts or 0) + 1
            if user.failed_attempts >= MAX_FAILED_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
                user.failed_attempts = 0
                db.session.commit()
                flash(f'Too many failed attempts. Account locked for {LOCKOUT_MINUTES} minutes.', 'danger')
                return render_template('login.html')
            db.session.commit()
        flash('Invalid email address or password.', 'danger')
    return render_template('login.html')
@app.route('/register', methods=['GET', 'POST'])
def register():
    form = {}
    if request.method == 'POST':
        form = {
            'first_name': request.form.get('first_name', '').strip(),
            'last_name': request.form.get('last_name', '').strip(),
            'email': request.form.get('email', '').strip().lower(),
            'phone': request.form.get('phone', '').strip(),
        }
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        if not form['first_name'] or not form['last_name']:
            flash('First name and last name are required.', 'danger')
            return render_template('register.html', form=form)
        if User.query.filter_by(email=form['email']).first():
            flash('That email is already registered. Please login.', 'danger')
            return render_template('register.html', form=form)
        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html', form=form)
        passenger_role = Role.query.filter_by(role_name='passenger').first()
        new_user = User(email=form['email'], password_hash=generate_password_hash(password),
                        role_id=passenger_role.role_id,
                        full_name=f"{form['first_name']} {form['last_name']}", status='active')
        db.session.add(new_user)
        db.session.commit()
        flash('Account created! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/dashboard')
@login_required
def dashboard():
    role = session.get('role_name')
    if role == 'passenger':
        return redirect(url_for('passenger_dashboard'))
    elif role == 'operator':
        return redirect(url_for('operator_dashboard'))
    elif role == 'driver':
        return redirect(url_for('driver_dashboard'))
    else:
        return redirect(url_for('admin_dashboard'))


# ----------------------------------------------------------- PASSENGER
@app.route('/passenger')
@login_required
@role_required('passenger', 'admin')
def passenger_dashboard():
    today = datetime.now().strftime('%A')
    schedules = TrainSchedule.query.filter_by(day_of_week=today, is_active=True).order_by(TrainSchedule.departure_time).all()
    my_tickets = Ticket.query.filter_by(user_id=session['user_id']).order_by(Ticket.purchase_date.desc()).all()
    my_history = Ticket.query.filter_by(user_id=session['user_id'], status='used').all()
    return render_template('passenger/dashboard.html', schedules=schedules, my_tickets=my_tickets,
                           my_history=my_history, trains=TrainService.query.all(),
                           lines=RailwayLine.query.all(), stations=Station.query.all(), today=today)


@app.route('/passenger/buy', methods=['POST'])
@login_required
@role_required('passenger')
def passenger_buy_ticket():
    raw_service_id = request.form.get('service_id', '').strip()
    try:
        service_id = int(raw_service_id)
    except (TypeError, ValueError):
        flash('Please select a valid train service.', 'danger')
        return redirect(url_for('passenger_dashboard'))

    service = db.session.get(TrainService, service_id)
    if service is None:
        flash('The selected train service does not exist.', 'danger')
        return redirect(url_for('passenger_dashboard'))

    line = db.session.get(RailwayLine, service.line_id)
    if line is None:
        flash('The selected train service has no valid railway line.', 'danger')
        return redirect(url_for('passenger_dashboard'))

    ticket = Ticket(
        qr_code=gen_qr(service.service_number),
        user_id=session['user_id'],
        service_id=service_id,
        price=line.ticket_price,
        status='valid',
        seat_number=f"{random.choice(['A', 'B', 'C'])}{random.randint(1, 40)}"
    )
    service.occupancy = (service.occupancy or 0) + 1
    db.session.add(ticket)
    db.session.commit()
    flash(f'Bought! QR: {ticket.qr_code} Seat {ticket.seat_number}', 'success')
    return redirect(url_for('passenger_dashboard'))


@app.route('/passenger/ticket/<int:ticket_id>/cancel', methods=['POST'])
@login_required
@role_required('passenger')
def passenger_cancel_ticket(ticket_id):
    ticket = Ticket.query.get_or_404(ticket_id)

    # A passenger may cancel only their own ticket.
    if ticket.user_id != session['user_id']:
        return jsonify({
            'error': 'Forbidden',
            'message': 'You cannot cancel another passenger\u2019s ticket.'
        }), 403

    # Only valid tickets can be cancelled.
    if ticket.status != 'valid':
        flash('Only valid tickets can be cancelled.', 'danger')
        return redirect(url_for('passenger_dashboard'))

    service = db.session.get(TrainService, ticket.service_id)
    ticket.status = 'cancelled'
    if service and service.occupancy > 0:
        service.occupancy -= 1
    db.session.commit()
    flash('Ticket cancelled successfully.', 'success')
    return redirect(url_for('passenger_dashboard'))


# ------------------------------------------------------------ OPERATOR
@app.route('/operator')
@login_required
@role_required('operator', 'admin')
def operator_dashboard():
    return render_template('operator/dashboard.html', trains=TrainService.query.all(),
                           stations=Station.query.all(), signals=Signal.query.all(),
                           recent_scans=Ticket.query.filter_by(status='used').order_by(Ticket.purchase_date.desc()).limit(10).all())


@app.route('/operator/scan', methods=['POST'])
@login_required
@role_required('operator', 'admin')
def operator_scan_ticket():
    qr = request.form.get('qr_code', '').strip().upper()
    ticket = Ticket.query.filter_by(qr_code=qr).first()
    if not ticket:
        flash(f'Invalid QR {qr}', 'danger')
        return redirect(url_for('operator_dashboard'))
    if ticket.status != 'valid':
        flash(f'Already {ticket.status}', 'danger')
        return redirect(url_for('operator_dashboard'))
    ticket.status = 'used'
    db.session.commit()
    flash(f'Valid {qr} Train {ticket.service.service_number} Seat {ticket.seat_number}', 'success')
    return redirect(url_for('operator_dashboard'))


@app.route('/operator/delay', methods=['POST'])
@login_required
@role_required('operator', 'admin')
def operator_update_delay():
    svc = TrainService.query.get_or_404(int(request.form.get('service_id')))
    old = svc.delay_minutes
    new = int(request.form.get('delay_minutes', 0))
    svc.delay_minutes = new
    svc.status = 'delayed' if new > 0 else 'on-time'
    svc.motion_state = 'waiting' if new > 0 else 'moving'
    if new > 0:
        svc.waiting_reason = f'Delayed by operator - {request.form.get("reason", "")}'
    else:
        svc.waiting_reason = ''
    db.session.add(DelayLog(service_id=svc.service_id, old_delay=old, new_delay=new,
                            updated_by=session['user_id'], reason=request.form.get('reason', '')))
    db.session.commit()
    flash(f'{svc.service_number} delay {old}->{new} min', 'success')
    return redirect(url_for('operator_dashboard'))


@app.route('/operator/platform', methods=['POST'])
@login_required
@role_required('operator', 'admin')
def operator_platform_change():
    svc = TrainService.query.get_or_404(int(request.form.get('service_id')))
    old = svc.platform_number
    svc.platform_number = request.form.get('new_platform')
    db.session.add(PlatformChangeLog(service_id=svc.service_id, old_platform=old,
                                     new_platform=svc.platform_number, changed_by=session['user_id'],
                                     reason=request.form.get('reason', '')))
    db.session.commit()
    flash(f'Platform {old}->{svc.platform_number}', 'success')
    return redirect(url_for('operator_dashboard'))


@app.route('/operator/signal', methods=['POST'])
@login_required
@role_required('operator', 'admin')
def operator_signal():
    sig = Signal.query.get_or_404(int(request.form.get('signal_id')))
    old = sig.status
    sig.status = request.form.get('status')
    sig.controlled_by = session['user_id']
    for train in TrainService.query.filter_by(origin_station_id=sig.station_id).all():
        if sig.status == 'red':
            train.signal_status = 'red'
            train.motion_state = 'waiting'
            train.waiting_reason = f'Waiting at robot (signal red) - Station {sig.station_id}'
            train.speed_kmh = 0
        else:
            train.signal_status = 'green'
            if train.delay_minutes == 0:
                train.motion_state = 'moving'
                train.waiting_reason = ''
                train.speed_kmh = random.randint(40, 70)
    db.session.commit()
    flash(f'Signal {old}->{sig.status}', 'success')
    return redirect(url_for('operator_dashboard'))


@app.route('/operator/hold', methods=['POST'])
@login_required
@role_required('operator', 'admin')
def operator_hold():
    svc = TrainService.query.get_or_404(int(request.form.get('service_id')))
    wait_for = TrainService.query.get_or_404(int(request.form.get('wait_for_id')))
    svc.motion_state = 'stopped'
    svc.waiting_reason = f'Waiting for train {wait_for.service_number} to pass first'
    svc.speed_kmh = 0
    svc.signal_status = 'red'
    db.session.commit()
    flash(f'{svc.service_number} waiting for {wait_for.service_number}', 'success')
    return redirect(url_for('operator_dashboard'))


# -------------------------------------------------------------- DRIVER
@app.route('/driver')
@login_required
@role_required('driver', 'admin')
def driver_dashboard():
    trains = TrainService.query.all()
    manifests = {t.service_id: Ticket.query.filter_by(service_id=t.service_id, status='valid').all() for t in trains}
    return render_template('driver/dashboard.html', trains=trains, manifests=manifests,
                           my_alerts=EmergencyAlert.query.filter_by(driver_id=session['user_id']).all(),
                           signals=Signal.query.all())


@app.route('/driver/log_departure/<int:service_id>', methods=['POST'])
@login_required
@role_required('driver', 'admin')
def driver_log_departure(service_id):
    svc = TrainService.query.get_or_404(service_id)
    svc.last_departure = datetime.now(timezone.utc)
    svc.speed_kmh = 60
    svc.motion_state = 'moving'
    svc.waiting_reason = 'Moving to next station'
    svc.signal_status = 'green'
    db.session.commit()
    flash(f'Departure {svc.service_number}', 'success')
    return redirect(url_for('driver_dashboard'))


@app.route('/driver/log_arrival/<int:service_id>', methods=['POST'])
@login_required
@role_required('driver', 'admin')
def driver_log_arrival(service_id):
    svc = TrainService.query.get_or_404(service_id)
    svc.last_arrival = datetime.now(timezone.utc)
    svc.speed_kmh = 0
    svc.motion_state = 'stopped'
    svc.waiting_reason = 'Stopped at station'
    db.session.commit()
    flash('Arrival logged', 'success')
    return redirect(url_for('driver_dashboard'))


@app.route('/driver/emergency', methods=['POST'])
@login_required
@role_required('driver', 'admin')
def driver_emergency():
    a = EmergencyAlert(service_id=int(request.form.get('service_id')), driver_id=session['user_id'],
                       alert_type=request.form.get('alert_type'), message=request.form.get('message'),
                       location_text=request.form.get('location_text'))
    db.session.add(a)
    db.session.commit()
    flash(f'EMERGENCY {a.alert_type} sent', 'danger')
    return redirect(url_for('driver_dashboard'))


# --------------------------------------------------------------- ADMIN
@app.route('/admin')
@login_required
@role_required('admin')
def admin_dashboard():
    stats = {
        'total_trains': TrainService.query.count(),
        'total_tickets': Ticket.query.count(),
        'revenue': db.session.query(db.func.sum(Ticket.price)).scalar() or 0
    }
    return render_template('admin/dashboard.html', stats=stats, trains=TrainService.query.all(),
                           lines=RailwayLine.query.all(), stations=Station.query.all(),
                           users=User.query.all(), roles=Role.query.all(), signals=Signal.query.all())


@app.route('/admin/train/add', methods=['POST'])
@login_required
@role_required('admin')
def admin_add_train():
    t = TrainService(service_number=request.form.get('service_number'),
                     line_id=int(request.form.get('line_id')),
                     origin_station_id=int(request.form.get('origin')),
                     destination_station_id=int(request.form.get('destination')),
                     platform_number=request.form.get('platform', '1'),
                     capacity=int(request.form.get('capacity', 800)),
                     motion_state='moving', signal_status='green')
    db.session.add(t)
    db.session.commit()
    flash(f'Added {t.service_number}', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/pricing', methods=['POST'])
@login_required
@role_required('admin')
def admin_update_pricing():
    line = RailwayLine.query.get_or_404(int(request.form.get('line_id')))
    line.ticket_price = float(request.form.get('price'))
    db.session.commit()
    flash(f'Price R{line.ticket_price}', 'success')
    return redirect(url_for('admin_dashboard'))


# ----------------------------------------------------------------- API
@app.route('/api/trains/live')
@login_required
def api_trains_live():
    trains = TrainService.query.all()
    result = []
    for t in trains:
        if t.motion_state == 'moving' and t.gps_latitude:
            t.gps_latitude += random.uniform(-0.0005, 0.0005)
            t.gps_longitude += random.uniform(-0.0005, 0.0005)
            t.speed_kmh = max(10, t.speed_kmh + random.uniform(-5, 5))
        elif t.motion_state != 'moving':
            t.speed_kmh = 0
        result.append({'service_number': t.service_number, 'status': t.status, 'delay': t.delay_minutes,
                       'platform': t.platform_number, 'speed': round(t.speed_kmh or 0, 1),
                       'lat': t.gps_latitude or -33.93, 'lon': t.gps_longitude or 18.5,
                       'signal_status': t.signal_status, 'waiting_reason': t.waiting_reason,
                       'motion': t.motion_state})
    db.session.commit()
    return jsonify(result)


@app.route('/api/stations')
@login_required
def api_stations():
    stations = Station.query.all()
    return jsonify([{'id': s.station_id, 'name': s.station_name, 'lat': s.latitude or -33.93,
                     'lon': s.longitude or 18.5, 'line_id': s.line_id} for s in stations])


with app.app_context():
    seed_data()

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=os.getenv('FLASK_DEBUG', '1') == '1')


   