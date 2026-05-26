from flask import Flask, render_template, redirect, url_for, flash, request, jsonify, Response
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from config import Config
from models import db, User, WasteRequest, Message, Feedback
from forms import RegistrationForm, LoginForm, WasteRequestForm, ProfileForm
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from sqlalchemy import func
import csv
from io import StringIO
import requests
import base64
from decouple import config as env_config
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.config.from_object(Config)

PRICE_PER_UNIT = {
    'household': 200,
    'recyclable': 150,
    'electronic': 500,
    'hazardous': 1000
}

db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please log in to access this page.'
login_manager.login_message_category = 'info'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

with app.app_context():
    db.create_all()
    system = User.query.filter_by(email='system@wastewise.com').first()
    if not system:
        system = User(
            full_name='System',
            email='system@wastewise.com',
            phone='0000000000',
            location='System',
            password_hash=generate_password_hash('system'),
            role='system'
        )
        db.session.add(system)
        db.session.commit()

def notify_admins(message_text, request_id=None):
    admins = User.query.filter_by(role='admin').all()
    system_user = User.query.filter_by(email='system@wastewise.com').first()
    if not system_user:
        return
    for admin in admins:
        msg = Message(
            sender_id=system_user.id,
            receiver_id=admin.id,
            request_id=request_id,
            message=message_text,
            is_read=False
        )
        db.session.add(msg)
    db.session.commit()

# ---------- Routes ----------
@app.route('/')
def home():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    form = RegistrationForm()
    if form.validate_on_submit():
        hashed_password = generate_password_hash(form.password.data)
        user = User(
            full_name=form.full_name.data,
            email=form.email.data,
            phone=form.phone.data,
            location=form.location.data,
            password_hash=hashed_password,
            role=form.role.data
        )
        db.session.add(user)
        db.session.commit()
        flash('Account created successfully! Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and check_password_hash(user.password_hash, form.password.data):
            login_user(user, remember=form.remember.data)
            flash(f'Welcome back, {user.full_name}!', 'success')
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            return redirect(url_for('dashboard'))
        else:
            flash('Login failed. Check your email and password.', 'danger')
    return render_template('login.html', form=form)

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'resident':
        return redirect(url_for('resident_dashboard'))
    elif current_user.role == 'collector':
        return redirect(url_for('collector_dashboard'))
    elif current_user.role == 'business':
        return redirect(url_for('business_dashboard'))
    else:
        return redirect(url_for('admin_dashboard'))

@app.route('/resident-dashboard')
@login_required
def resident_dashboard():
    if current_user.role != 'resident':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    if request.args.get('payment') == 'success':
        flash('Payment successful! Your request has been activated and assigned to a collector.', 'success')
    return render_template('resident_dashboard.html', user=current_user)

@app.route('/collector-dashboard')
@login_required
def collector_dashboard():
    if current_user.role != 'collector':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    my_tasks = WasteRequest.query.filter_by(collector_id=current_user.id, payment_status='paid').order_by(WasteRequest.preferred_date).all()
    unpaid_requests = WasteRequest.query.filter_by(collector_id=None, status='pending', payment_status='pending').order_by(WasteRequest.created_at).all()
    return render_template('collector_dashboard.html', my_tasks=my_tasks, unpaid_requests=unpaid_requests)

@app.route('/business-dashboard')
@login_required
def business_dashboard():
    if current_user.role != 'business':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    return "<h2>Business Dashboard</h2><p>Manage bulk waste requests.</p>"

# ---------- Admin Dashboard ----------
@app.route('/admin-dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    total_requests = WasteRequest.query.count()
    pending = WasteRequest.query.filter_by(status='pending').count()
    assigned = WasteRequest.query.filter_by(status='assigned').count()
    in_progress = WasteRequest.query.filter_by(status='in_progress').count()
    completed = WasteRequest.query.filter_by(status='completed').count()
    delayed = WasteRequest.query.filter_by(status='delayed').count()
    pending_requests = WasteRequest.query.filter_by(status='pending').order_by(WasteRequest.created_at.desc()).all()
    collectors = User.query.filter_by(role='collector').all()
    collector_data = []
    for c in collectors:
        active_count = WasteRequest.query.filter_by(collector_id=c.id).filter(WasteRequest.status != 'completed').count()
        total_assigned = WasteRequest.query.filter_by(collector_id=c.id).count()
        collector_data.append({'id': c.id, 'name': c.full_name, 'email': c.email, 'phone': c.phone, 'active_count': active_count, 'total_assigned': total_assigned})
    week_ago = datetime.utcnow() - timedelta(days=7)
    recent_completed = WasteRequest.query.filter(WasteRequest.status == 'completed', WasteRequest.created_at >= week_ago).count()
    return render_template('admin_dashboard.html',
                           total_requests=total_requests,
                           pending=pending,
                           assigned=assigned,
                           in_progress=in_progress,
                           completed=completed,
                           delayed=delayed,
                           pending_requests=pending_requests,
                           collector_data=collector_data,
                           recent_completed=recent_completed)

@app.route('/admin-assign-request', methods=['POST'])
@login_required
def admin_assign_request():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    request_id = request.form.get('request_id')
    collector_id = request.form.get('collector_id')
    req = WasteRequest.query.get_or_404(request_id)
    if collector_id:
        collector = User.query.get(collector_id)
        if collector and collector.role == 'collector':
            req.collector_id = collector_id
            req.status = 'assigned'
            db.session.commit()
            notify_admins(f"Request #{request_id} assigned to {collector.full_name} by admin {current_user.full_name}.", request_id)
            flash(f'Request #{request_id} assigned to {collector.full_name}.', 'success')
        else:
            flash('Invalid collector.', 'danger')
    else:
        flash('Please select a collector.', 'danger')
    return redirect(url_for('admin_dashboard'))

# ----------  Admin User Management (all roles) ----------
@app.route('/admin/manage-users')
@login_required
def admin_manage_users():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    role_filter = request.args.get('role', 'all')
    if role_filter == 'resident':
        users = User.query.filter_by(role='resident').all()
    elif role_filter == 'collector':
        users = User.query.filter_by(role='collector').all()
    elif role_filter == 'business':
        users = User.query.filter_by(role='business').all()
    else:
        users = User.query.all()
    return render_template('admin_manage_users.html', users=users, current_filter=role_filter)

@app.route('/admin/add-user', methods=['GET', 'POST'])
@login_required
def admin_add_user():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        full_name = request.form.get('full_name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        role = request.form.get('role')
        password = request.form.get('password')
        if not all([full_name, email, phone, role, password]):
            flash('All fields required.', 'danger')
            return redirect(url_for('admin_add_user'))
        existing = User.query.filter_by(email=email).first()
        if existing:
            flash('Email already exists.', 'danger')
            return redirect(url_for('admin_add_user'))
        hashed = generate_password_hash(password)
        new_user = User(
            full_name=full_name,
            email=email,
            phone=phone,
            location='Juja',
            password_hash=hashed,
            role=role
        )
        db.session.add(new_user)
        db.session.commit()
        flash(f'{role.capitalize()} {full_name} added successfully.', 'success')
        return redirect(url_for('admin_manage_users'))
    return render_template('admin_add_user.html')

@app.route('/admin/edit-user/<int:id>', methods=['GET', 'POST'])
@login_required
def admin_edit_user(id):
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    user = User.query.get_or_404(id)
    if user.id == current_user.id:
        flash('You cannot edit your own account here. Use profile page.', 'warning')
        return redirect(url_for('admin_manage_users'))
    if request.method == 'POST':
        user.full_name = request.form.get('full_name')
        user.email = request.form.get('email')
        user.phone = request.form.get('phone')
        user.role = request.form.get('role')
        new_password = request.form.get('password')
        if new_password:
            user.password_hash = generate_password_hash(new_password)
        db.session.commit()
        flash(f'User {user.full_name} updated.', 'success')
        return redirect(url_for('admin_manage_users'))
    return render_template('admin_edit_user.html', user=user)

# ------  Delete user with message cleanup -
@app.route('/admin/delete-user/<int:id>')
@login_required
def admin_delete_user(id):
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    
    user = User.query.get_or_404(id)
    if user.id == current_user.id:
        flash('You cannot delete yourself.', 'danger')
        return redirect(url_for('admin_manage_users'))
    
    # Delete all messages where user is sender or receiver (to avoid FK constraint)
    Message.query.filter((Message.sender_id == user.id) | (Message.receiver_id == user.id)).delete()
    
    db.session.delete(user)
    db.session.commit()
    flash(f'User {user.full_name} deleted.', 'success')
    return redirect(url_for('admin_manage_users'))

# ---------- Admin API for charts ----------
@app.route('/api/completion-trend')
@login_required
def api_completion_trend():
    if current_user.role != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    data = []
    for i in range(6, -1, -1):
        day = datetime.utcnow() - timedelta(days=i)
        day_start = datetime(day.year, day.month, day.day, 0, 0, 0)
        day_end = day_start + timedelta(days=1)
        count = WasteRequest.query.filter(WasteRequest.status == 'completed', WasteRequest.created_at >= day_start, WasteRequest.created_at < day_end).count()
        data.append(count)
    return jsonify(data)

@app.route('/api/waste-type-distribution')
@login_required
def api_waste_type_distribution():
    if current_user.role != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    results = db.session.query(WasteRequest.waste_type, func.count(WasteRequest.id)).group_by(WasteRequest.waste_type).all()
    types = [r[0].capitalize() for r in results]
    counts = [r[1] for r in results]
    return jsonify({'types': types, 'counts': counts})

# ---------- Admin Collector Management  ----------
@app.route('/admin/manage-collectors')
@login_required
def admin_manage_collectors():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    collectors = User.query.filter_by(role='collector').all()
    return render_template('admin_manage_collectors.html', collectors=collectors)

@app.route('/admin/add-collector', methods=['GET', 'POST'])
@login_required
def admin_add_collector():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        name = request.form.get('full_name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        password = request.form.get('password')
        if not all([name, email, phone, password]):
            flash('All fields required.', 'danger')
            return redirect(url_for('admin_add_collector'))
        existing = User.query.filter_by(email=email).first()
        if existing:
            flash('Email already exists.', 'danger')
            return redirect(url_for('admin_add_collector'))
        hashed = generate_password_hash(password)
        collector = User(full_name=name, email=email, phone=phone, location='Juja', password_hash=hashed, role='collector')
        db.session.add(collector)
        db.session.commit()
        flash(f'Collector {name} added.', 'success')
        return redirect(url_for('admin_manage_collectors'))
    return render_template('admin_add_collector.html')

@app.route('/admin/edit-collector/<int:id>', methods=['GET', 'POST'])
@login_required
def admin_edit_collector(id):
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    collector = User.query.get_or_404(id)
    if collector.role != 'collector':
        flash('Not a collector.', 'danger')
        return redirect(url_for('admin_manage_collectors'))
    if request.method == 'POST':
        collector.full_name = request.form.get('full_name')
        collector.phone = request.form.get('phone')
        if request.form.get('password'):
            collector.password_hash = generate_password_hash(request.form.get('password'))
        db.session.commit()
        flash('Collector updated.', 'success')
        return redirect(url_for('admin_manage_collectors'))
    return render_template('admin_edit_collector.html', collector=collector)

@app.route('/admin/delete-collector/<int:id>')
@login_required
def admin_delete_collector(id):
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    collector = User.query.get_or_404(id)
    if collector.id == current_user.id:
        flash('Cannot delete yourself.', 'danger')
        return redirect(url_for('admin_manage_collectors'))
    Message.query.filter((Message.sender_id == collector.id) | (Message.receiver_id == collector.id)).delete()
    db.session.delete(collector)
    db.session.commit()
    flash('Collector deleted.', 'success')
    return redirect(url_for('admin_manage_collectors'))

# ---------- Export CSV ----------
@app.route('/export/requests.csv')
@login_required
def export_requests_csv():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    requests = WasteRequest.query.order_by(WasteRequest.created_at.desc()).all()
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(['ID', 'Type', 'Resident', 'Location', 'Preferred Date', 'Status', 'Created At', 'Collector'])
    for r in requests:
        collector_name = r.collector.full_name if r.collector else 'Unassigned'
        cw.writerow([r.id, r.waste_type, r.resident.full_name, r.location, r.preferred_date.strftime('%Y-%m-%d %H:%M'), r.status, r.created_at.strftime('%Y-%m-%d %H:%M'), collector_name])
    output = si.getvalue()
    return Response(output, mimetype='text/csv', headers={'Content-Disposition': 'attachment;filename=wastewise_requests.csv'})

# ---------- Payment-Enabled Waste Request Routes ----------
@app.route('/submit-request', methods=['GET', 'POST'])
@login_required
def submit_request():
    if current_user.role != 'resident':
        flash('Access denied. Only residents can submit waste requests.', 'danger')
        return redirect(url_for('dashboard'))
    form = WasteRequestForm()
    if request.method == 'GET' and not form.location.data:
        ward_names = {'kalimoni': 'Kalimoni', 'juja_town': 'Juja Town', 'theta': 'Theta', 'witethie': 'Witeithie', 'murera': 'Murera'}
        ward_display = ward_names.get(current_user.location, current_user.location)
        form.location.data = f"{ward_display} Ward, Juja" if ward_display else ''
    if form.validate_on_submit():
        combined_datetime = datetime.combine(form.preferred_date.data, form.preferred_time.data)
        quantity = form.quantity.data
        unit_price = PRICE_PER_UNIT.get(form.waste_type.data, 0)
        amount = unit_price * quantity
        new_request = WasteRequest(
            resident_id=current_user.id,
            waste_type=form.waste_type.data,
            location=form.location.data,
            preferred_date=combined_datetime,
            notes=form.notes.data,
            quantity=quantity,
            amount=amount,
            payment_status='pending',
            status='pending'
        )
        db.session.add(new_request)
        db.session.commit()
        flash('Request created! Please complete payment to activate.', 'info')
        return redirect(url_for('payment_page', request_id=new_request.id))
    return render_template('submit_request.html', form=form, PRICE_PER_UNIT=PRICE_PER_UNIT)

@app.route('/payment/<int:request_id>')
@login_required
def payment_page(request_id):
    req = WasteRequest.query.get_or_404(request_id)
    if req.resident_id != current_user.id:
        flash('Access denied.', 'danger')
        return redirect(url_for('resident_dashboard'))
    if req.payment_status == 'paid':
        flash('Payment already completed.', 'info')
        return redirect(url_for('resident_dashboard'))
    phone = current_user.phone
    if phone.startswith('0'):
        phone = '254' + phone[1:]
    elif phone.startswith('+'):
        phone = phone[1:]
    return render_template('payment_form.html', request=req, phone=phone)

@app.route('/initiate-payment/<int:request_id>', methods=['POST'])
@login_required
def initiate_payment(request_id):
    req = WasteRequest.query.get_or_404(request_id)
    if req.resident_id != current_user.id:
        flash('Access denied.', 'danger')
        return redirect(url_for('resident_dashboard'))
    if req.payment_status == 'paid':
        flash('This request has already been paid.', 'info')
        return redirect(url_for('resident_dashboard'))
    phone = request.form.get('phone')
    if not phone:
        flash('Phone number is required.', 'danger')
        return redirect(url_for('payment_page', request_id=request_id))
    if phone.startswith('+'):
        phone = phone[1:]
    if phone.startswith('0'):
        phone = '254' + phone[1:]
    amount = int(req.amount)
    shortcode = env_config('DARAJA_API_SHORT_CODE')
    passkey = env_config('DARAJA_API_PASS_KEY')
    consumer_key = env_config('DARAJA_API_CONSUMER_KEY')
    consumer_secret = env_config('DARAJA_API_CONSUMER_SECRET')
    callback_url = env_config('CALLBACK_URL')
    auth_url = 'https://sandbox.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials'
    auth_response = requests.get(auth_url, auth=(consumer_key, consumer_secret))
    if auth_response.status_code != 200:
        flash('Payment gateway authentication failed.', 'danger')
        return redirect(url_for('payment_page', request_id=request_id))
    auth_data = auth_response.json()
    access_token = auth_data.get('access_token')
    if not access_token:
        flash('Invalid access token from payment gateway.', 'danger')
        return redirect(url_for('payment_page', request_id=request_id))
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    password_str = shortcode + passkey + timestamp
    password = base64.b64encode(password_str.encode()).decode()
    stk_url = 'https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest'
    headers = {'Authorization': f'Bearer {access_token}', 'Content-Type': 'application/json'}
    payload = {
        'BusinessShortCode': shortcode,
        'Password': password,
        'Timestamp': timestamp,
        'TransactionType': 'CustomerPayBillOnline',
        'Amount': amount,
        'PartyA': phone,
        'PartyB': shortcode,
        'PhoneNumber': phone,
        'CallBackURL': callback_url,
        'AccountReference': f'WASTE-{req.id}',
        'TransactionDesc': f'Payment for Waste Request #{req.id}'
    }
    response = requests.post(stk_url, json=payload, headers=headers)
    if response.status_code != 200:
        flash('Payment gateway error. Please try again later.', 'danger')
        return redirect(url_for('payment_page', request_id=request_id))
    result = response.json()
    if result.get('ResponseCode') == '0':
        req.stkpush_id = result.get('CheckoutRequestID')
        db.session.commit()
        flash('STK Push sent. Please check your phone and enter your M-Pesa PIN.', 'info')
        return render_template('payment_pending.html', request=req)
    else:
        flash(f'Payment initiation failed: {result.get("errorMessage", "Unknown error")}', 'danger')
        return redirect(url_for('payment_page', request_id=request_id))

@app.route('/mpesa-callback', methods=['POST'])
def mpesa_callback():
    data = request.json
    if not data or 'Body' not in data:
        return jsonify({'ResultCode': 1, 'ResultDesc': 'Invalid callback data'}), 400
    stkpush_id = data['Body']['stkCallback']['CheckoutRequestID']
    result_code = data['Body']['stkCallback']['ResultCode']
    req = WasteRequest.query.filter_by(stkpush_id=stkpush_id).first()
    if not req:
        return jsonify({'ResultCode': 1, 'ResultDesc': 'Request not found'}), 404
    if result_code == 0:
        req.payment_status = 'paid'
        collectors = User.query.filter_by(role='collector').all()
        if collectors:
            collectors_sorted = sorted(collectors, key=lambda c: c.workload_count())
            best_collector = collectors_sorted[0]
            req.collector_id = best_collector.id
            req.status = 'assigned'
        db.session.commit()
        notify_admins(f"Request #{req.id} has been PAID and assigned to {best_collector.full_name if collectors else 'no collector'}.", req.id)
    else:
        req.payment_status = 'failed'
        db.session.commit()
    return jsonify({'ResultCode': 0, 'ResultDesc': 'Callback processed successfully'})

# ---------- Fallback dummy payment ----------
@app.route('/process-payment/<int:request_id>', methods=['POST'])
@login_required
def process_payment(request_id):
    req = WasteRequest.query.get_or_404(request_id)
    if req.resident_id != current_user.id:
        flash('Access denied.', 'danger')
        return redirect(url_for('resident_dashboard'))
    if req.payment_status == 'paid':
        flash('Already paid.', 'info')
        return redirect(url_for('resident_dashboard'))
    req.payment_status = 'paid'
    collectors = User.query.filter_by(role='collector').all()
    if collectors:
        collectors_sorted = sorted(collectors, key=lambda c: c.workload_count())
        best_collector = collectors_sorted[0]
        req.collector_id = best_collector.id
        req.status = 'assigned'
    db.session.commit()
    notify_admins(f"Request #{request_id} (paid) assigned to collector {best_collector.full_name if collectors else 'unassigned'}.", request_id)
    flash('Payment successful! Your request has been assigned to a collector.', 'success')
    return redirect(url_for('resident_dashboard'))

# ---------- Other existing routes ----------
@app.route('/request/<int:request_id>')
@login_required
def view_request(request_id):
    request_obj = WasteRequest.query.get_or_404(request_id)
    if request_obj.resident_id != current_user.id and current_user.role not in ['admin', 'collector']:
        flash('Access denied.', 'danger')
        return redirect(url_for('resident_dashboard'))
    return render_template('request_detail.html', request=request_obj)

@app.route('/my-requests')
@login_required
def my_requests():
    if current_user.role != 'resident':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    requests = WasteRequest.query.filter_by(resident_id=current_user.id).order_by(WasteRequest.created_at.desc()).all()
    return render_template('my_requests.html', requests=requests)

@app.route('/track-request/<int:request_id>')
@login_required
def track_request(request_id):
    request_obj = WasteRequest.query.get_or_404(request_id)
    if request_obj.resident_id != current_user.id and current_user.role not in ['admin', 'collector']:
        flash('Access denied.', 'danger')
        return redirect(url_for('resident_dashboard'))
    return render_template('track_request.html', request=request_obj)

@app.route('/rate-requests')
@login_required
def rate_requests():
    if current_user.role != 'resident':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    completed_requests = WasteRequest.query.filter_by(resident_id=current_user.id, status='completed').all()
    needs_feedback = [req for req in completed_requests if not req.feedback]
    return render_template('rate_requests.html', requests=needs_feedback)

@app.route('/give-feedback', methods=['POST'])
@login_required
def give_feedback():
    data = request.get_json()
    request_id = data.get('request_id')
    rating = data.get('rating')
    comment = data.get('comment', '')
    if not request_id or not rating:
        return jsonify({'error': 'Missing request ID or rating'}), 400
    req = WasteRequest.query.get_or_404(request_id)
    if req.resident_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    if req.status != 'completed':
        return jsonify({'error': 'Feedback only allowed for completed requests'}), 400
    existing = Feedback.query.filter_by(request_id=request_id).first()
    if existing:
        return jsonify({'error': 'Feedback already submitted'}), 400
    feedback = Feedback(request_id=request_id, rating=int(rating), comment=comment)
    db.session.add(feedback)
    db.session.commit()
    return jsonify({'message': 'Feedback saved'}), 200

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    form = ProfileForm()
    if form.validate_on_submit():
        current_user.full_name = form.full_name.data
        current_user.phone = form.phone.data
        current_user.location = form.location.data
        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('profile'))
    elif request.method == 'GET':
        form.full_name.data = current_user.full_name
        form.phone.data = current_user.phone
        form.location.data = current_user.location
    return render_template('profile.html', form=form)

@app.route('/claim-request/<int:request_id>')
@login_required
def claim_request(request_id):
    if current_user.role != 'collector':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    req = WasteRequest.query.get_or_404(request_id)
    if req.payment_status != 'paid':
        flash('This request is not yet paid or already processed.', 'warning')
        return redirect(url_for('collector_dashboard'))
    if req.collector_id is not None:
        flash('This request has already been claimed.', 'warning')
    elif req.status != 'pending':
        flash('This request is no longer available.', 'warning')
    else:
        req.collector_id = current_user.id
        req.status = 'assigned'
        db.session.commit()
        flash(f'You have claimed request #{request_id}.', 'success')
    return redirect(url_for('collector_dashboard'))

@app.route('/update-request-status/<int:request_id>', methods=['POST'])
@login_required
def update_request_status(request_id):
    req = WasteRequest.query.get_or_404(request_id)
    if req.collector_id != current_user.id and current_user.role != 'admin':
        flash('Unauthorized.', 'danger')
        return redirect(url_for('collector_dashboard'))
    new_status = request.form.get('status')
    if new_status in ['assigned', 'in_progress', 'completed', 'delayed']:
        req.status = new_status
        db.session.commit()
        if new_status == 'delayed':
            notify_admins(f"Request #{request_id} has been marked as DELAYED by collector {current_user.full_name}.", request_id)
        flash(f'Request #{request_id} status updated to {new_status}.', 'success')
    else:
        flash('Invalid status.', 'danger')
    return redirect(url_for('collector_dashboard'))

@app.route('/route-map')
@login_required
def route_map():
    if current_user.role != 'collector':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    tasks = WasteRequest.query.filter_by(collector_id=current_user.id).order_by(WasteRequest.preferred_date).all()
    return render_template('route_map.html', tasks=tasks)

@app.route('/api/request-status/<int:request_id>')
@login_required
def api_request_status(request_id):
    req = WasteRequest.query.get_or_404(request_id)
    if req.resident_id != current_user.id and current_user.role not in ['admin', 'collector']:
        return jsonify({'error': 'Unauthorized'}), 403
    return jsonify({
        'id': req.id,
        'status': req.status,
        'payment_status': req.payment_status,
        'updated_at': req.updated_at.strftime('%Y-%m-%d %H:%M:%S') if hasattr(req, 'updated_at') else None
    })

@app.route('/messages')
@login_required
def messages():
    received = Message.query.filter_by(receiver_id=current_user.id).order_by(Message.created_at.desc()).all()
    sent = Message.query.filter_by(sender_id=current_user.id).order_by(Message.created_at.desc()).all()
    return render_template('messages.html', received=received, sent=sent)

@app.route('/send-message', methods=['POST'])
@login_required
def send_message():
    receiver_id = request.form.get('receiver_id')
    message_text = request.form.get('message')
    request_id = request.form.get('request_id')
    if not receiver_id or not message_text:
        flash('Message cannot be empty.', 'danger')
        return redirect(request.referrer or url_for('messages'))
    msg = Message(sender_id=current_user.id, receiver_id=int(receiver_id), request_id=int(request_id) if request_id else None, message=message_text, is_read=False)
    db.session.add(msg)
    db.session.commit()
    flash('Message sent.', 'success')
    return redirect(request.referrer or url_for('messages'))

@app.route('/mark-message-read/<int:message_id>')
@login_required
def mark_message_read(message_id):
    msg = Message.query.get_or_404(message_id)
    if msg.receiver_id == current_user.id:
        msg.is_read = True
        db.session.commit()
    return redirect(url_for('messages'))

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('home'))

if __name__ == '__main__':
    app.run(debug=True)