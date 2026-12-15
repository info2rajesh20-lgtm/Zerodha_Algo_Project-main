"""
Authentication routes for user login/registration, broker selection, and broker login.
"""

import os
import hashlib
import secrets
import logging
import re
import requests
import smtplib
import ssl
from email.message import EmailMessage
from datetime import datetime, timedelta
from functools import wraps

from flask import Blueprint, request, jsonify, render_template, session, redirect, url_for

logger = logging.getLogger(__name__)

auth_bp = Blueprint('auth', __name__)

# Supported brokers list
SUPPORTED_BROKERS = [
    # Major discount brokers
    {'id': 'zerodha', 'name': 'Zerodha (Kite)', 'login_fields': ['user_id', 'password', 'totp']},
    {'id': 'groww', 'name': 'Groww', 'login_fields': ['user_id', 'password']},
    {'id': 'angelone', 'name': 'Angel One', 'login_fields': ['client_id', 'password', 'totp']},
    {'id': 'upstox', 'name': 'Upstox', 'login_fields': ['user_id', 'password', 'totp']},
    {'id': 'fyers', 'name': 'Fyers', 'login_fields': ['user_id', 'password', 'totp']},
    {'id': '5paisa', 'name': '5Paisa', 'login_fields': ['user_id', 'password']},
    {'id': 'dhan', 'name': 'Dhan', 'login_fields': ['client_id', 'password']},
    {'id': 'paytm_money', 'name': 'Paytm Money', 'login_fields': []},
    {'id': 'mstock', 'name': 'mStock (Mirae Asset)', 'login_fields': ['user_id', 'password', 'totp']},
    {'id': 'alice_blue', 'name': 'Alice Blue', 'login_fields': ['user_id', 'password', 'totp']},
    {'id': 'flattrade', 'name': 'Flattrade', 'login_fields': ['user_id', 'password', 'totp']},
    {'id': 'finvasia', 'name': 'Finvasia (Shoonya)', 'login_fields': ['user_id', 'password', 'totp']},
    {'id': 'goodwill', 'name': 'Goodwill Commodities', 'login_fields': ['user_id', 'password']},
    {'id': 'firstock', 'name': 'Firstock', 'login_fields': ['user_id', 'password', 'totp']},
    {'id': 'mastertrust', 'name': 'MasterTrust', 'login_fields': ['user_id', 'password', 'totp']},
    # Full-service / bank-backed brokers
    {'id': 'icici_direct', 'name': 'ICICI Direct', 'login_fields': ['user_id', 'password', 'dob']},
    {'id': 'hdfc_securities', 'name': 'HDFC Securities', 'login_fields': ['user_id', 'password']},
    {'id': 'kotak_securities', 'name': 'Kotak Securities (Neo)', 'login_fields': ['user_id', 'password', 'otp']},
    {'id': 'axis_direct', 'name': 'Axis Direct', 'login_fields': ['user_id', 'password', 'otp']},
    {'id': 'sbi_securities', 'name': 'SBI Securities', 'login_fields': ['user_id', 'password', 'otp']},
    {'id': 'idbi_capital', 'name': 'IDBI Capital', 'login_fields': ['user_id', 'password']},
    {'id': 'bob_capital', 'name': 'BOB Capital', 'login_fields': ['user_id', 'password']},
    {'id': 'yes_securities', 'name': 'YES Securities', 'login_fields': ['user_id', 'password', 'otp']},
    {'id': 'hsbc_investdirect', 'name': 'HSBC InvestDirect', 'login_fields': ['user_id', 'password']},
    # Traditional / full-service brokers
    {'id': 'motilal_oswal', 'name': 'Motilal Oswal', 'login_fields': ['user_id', 'password', 'totp']},
    {'id': 'sharekhan', 'name': 'Sharekhan (BNP Paribas)', 'login_fields': ['user_id', 'password']},
    {'id': 'iifl_securities', 'name': 'IIFL Securities', 'login_fields': ['user_id', 'password', 'otp']},
    {'id': 'geojit', 'name': 'Geojit Financial', 'login_fields': ['user_id', 'password']},
    {'id': 'edelweiss', 'name': 'Edelweiss', 'login_fields': ['user_id', 'password', 'otp']},
    {'id': 'religare', 'name': 'Religare Broking', 'login_fields': ['user_id', 'password']},
    {'id': 'choice_broking', 'name': 'Choice Broking', 'login_fields': ['user_id', 'password']},
    {'id': 'smc_global', 'name': 'SMC Global', 'login_fields': ['user_id', 'password']},
    {'id': 'anand_rathi', 'name': 'Anand Rathi', 'login_fields': ['user_id', 'password']},
    {'id': 'prabhudas_lilladher', 'name': 'Prabhudas Lilladher', 'login_fields': ['user_id', 'password']},
    {'id': 'jm_financial', 'name': 'JM Financial', 'login_fields': ['user_id', 'password']},
    {'id': 'karvy', 'name': 'Karvy (Kfin)', 'login_fields': ['user_id', 'password']},
    {'id': 'ventura', 'name': 'Ventura Securities', 'login_fields': ['user_id', 'password']},
    {'id': 'samco', 'name': 'Samco Securities', 'login_fields': ['user_id', 'password', 'totp']},
    {'id': 'tradejini', 'name': 'TradeJini', 'login_fields': ['user_id', 'password', 'totp']},
    {'id': 'stoxkart', 'name': 'Stoxkart', 'login_fields': ['user_id', 'password']},
    {'id': 'wisdomcapital', 'name': 'Wisdom Capital', 'login_fields': ['user_id', 'password']},
    {'id': 'prostocks', 'name': 'ProStocks', 'login_fields': ['user_id', 'password']},
    {'id': 'tradingbells', 'name': 'TradingBells', 'login_fields': ['user_id', 'password']},
    {'id': 'swastika', 'name': 'Swastika Investmart', 'login_fields': ['user_id', 'password']},
    {'id': 'arihant_capital', 'name': 'Arihant Capital', 'login_fields': ['user_id', 'password']},
    {'id': 'indira_securities', 'name': 'Indira Securities', 'login_fields': ['user_id', 'password']},
    {'id': 'nuvama', 'name': 'Nuvama (Edelweiss Wealth)', 'login_fields': ['user_id', 'password', 'otp']},
    {'id': 'sbicap_securities', 'name': 'SBICAP Securities', 'login_fields': ['user_id', 'password', 'otp']},
    {'id': 'trustline', 'name': 'Trustline Securities', 'login_fields': ['user_id', 'password']},
    {'id': 'canara_robeco', 'name': 'Canara HSBC', 'login_fields': ['user_id', 'password']},
    {'id': 'bonanza', 'name': 'Bonanza Portfolio', 'login_fields': ['user_id', 'password']},
    {'id': 'lkp_securities', 'name': 'LKP Securities', 'login_fields': ['user_id', 'password']},
    {'id': 'centrum', 'name': 'Centrum Broking', 'login_fields': ['user_id', 'password']},
    {'id': 'nirmal_bang', 'name': 'Nirmal Bang', 'login_fields': ['user_id', 'password']},
    {'id': 'astha_trade', 'name': 'Astha Trade', 'login_fields': ['user_id', 'password']},
    {'id': 'integrated_enterprise', 'name': 'Integrated Enterprises', 'login_fields': ['user_id', 'password']},
    {'id': 'profitmart', 'name': 'ProfitMart', 'login_fields': ['user_id', 'password']},
    {'id': 'rupeezy', 'name': 'Rupeezy', 'login_fields': ['user_id', 'password']},
    {'id': 'mandot_securities', 'name': 'Mandot Securities', 'login_fields': ['user_id', 'password']},
]

OTP_EXPIRY_MINUTES = 5
OTP_LENGTH = 6


def _generate_otp():
    """Generate a secure numeric OTP."""
    return ''.join([str(secrets.randbelow(10)) for _ in range(OTP_LENGTH)])


def _hash_otp(otp):
    """Hash OTP for storage."""
    return hashlib.sha256(otp.encode('utf-8')).hexdigest()


def _validate_email(email):
    return bool(re.match(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$', email))


def _validate_phone(phone):
    # Indian phone: 10 digits, optionally prefixed with +91
    cleaned = re.sub(r'[\s\-]', '', phone)
    return bool(re.match(r'^(\+91)?[6-9]\d{9}$', cleaned))


def _normalize_indian_phone(phone):
    """Convert supported Indian numbers into E.164 format for SMS delivery."""
    digits = re.sub(r'\D', '', phone or '')
    if len(digits) == 10:
        return f'+91{digits}'
    if len(digits) == 12 and digits.startswith('91'):
        return f'+{digits}'
    if phone and str(phone).startswith('+'):
        return '+' + digits
    return phone


def _sms_provider_configured():
    """Return True when a real SMS gateway is configured."""
    provider = os.getenv('SMS_PROVIDER', '').strip().lower()
    if provider != 'twilio':
        return False
    return bool(
        os.getenv('TWILIO_ACCOUNT_SID', '').strip()
        and os.getenv('TWILIO_AUTH_TOKEN', '').strip()
        and (
            os.getenv('TWILIO_FROM_NUMBER', '').strip()
            or os.getenv('TWILIO_MESSAGING_SERVICE_SID', '').strip()
        )
    )


def _show_dev_otp(method):
    """Expose development OTPs only when the selected delivery method is not configured."""
    if os.getenv('FLASK_ENV') == 'production':
        return False
    if method == 'phone':
        return not _sms_provider_configured()
    return not os.getenv('SMTP_HOST', '').strip()


def login_required(f):
    """Decorator to protect routes that require authentication."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user_id'):
            if request.is_json or request.path.startswith('/api/'):
                return jsonify({'status': 'error', 'message': 'Authentication required'}), 401
            return redirect('/login')
        return f(*args, **kwargs)
    return decorated


def broker_required(f):
    """Decorator to ensure broker is connected."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user_id'):
            if request.is_json or request.path.startswith('/api/'):
                return jsonify({'status': 'error', 'message': 'Authentication required'}), 401
            return redirect('/login')
        if not session.get('broker_connected'):
            if request.is_json or request.path.startswith('/api/'):
                return jsonify({'status': 'error', 'message': 'Broker not connected'}), 403
            return redirect('/broker-select')
        return f(*args, **kwargs)
    return decorated


# ────────────────────── Page Routes ──────────────────────

@auth_bp.route('/login', methods=['GET'])
def login_page():
    """Render login/registration page."""
    if session.get('user_id') and session.get('broker_connected'):
        return redirect('/')
    return render_template('login_mobile.html')


@auth_bp.route('/broker-select', methods=['GET'])
def broker_select_page():
    """Render broker selection page."""
    if not session.get('user_id'):
        return redirect('/login')
    return render_template('broker_select.html')


@auth_bp.route('/broker-login', methods=['GET'])
def broker_login_page():
    """Render broker login page."""
    if not session.get('user_id'):
        return redirect('/login')
    if not session.get('selected_broker'):
        return redirect('/broker-select')
    return render_template('broker_login.html')


@auth_bp.route('/api/auth/switch-broker', methods=['POST'])
def switch_broker():
    """Clear broker connection but keep user logged in."""
    if not session.get('user_id'):
        return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
    session.pop('broker_connected', None)
    session.pop('selected_broker', None)
    session.pop('broker_user', None)
    return jsonify({'status': 'success', 'next': '/broker-select'}), 200


@auth_bp.route('/logout', methods=['GET', 'POST'])
def logout():
    """Clear session and redirect to login."""
    session.clear()
    if request.is_json:
        return jsonify({'status': 'success', 'message': 'Logged out'}), 200
    return redirect('/login')


# ────────────────────── API Routes ──────────────────────

@auth_bp.route('/api/auth/send-otp', methods=['POST'])
def send_otp():
    """Send OTP to email or phone for registration/login."""
    from flask import current_app
    data = request.get_json(silent=True) or {}

    method = data.get('method', '').strip().lower()  # 'email' or 'phone'
    identifier = data.get('identifier', '').strip()

    if method == 'email':
        if not identifier or not _validate_email(identifier):
            return jsonify({'status': 'error', 'message': 'Invalid email address'}), 400
    elif method == 'phone':
        if not identifier or not _validate_phone(identifier):
            return jsonify({'status': 'error', 'message': 'Invalid phone number'}), 400
        identifier = _normalize_indian_phone(identifier)
    else:
        return jsonify({'status': 'error', 'message': 'Method must be email or phone'}), 400

    otp = _generate_otp()
    otp_hash = _hash_otp(otp)
    expires = datetime.utcnow() + timedelta(minutes=OTP_EXPIRY_MINUTES)

    # Find or create user
    try:
        from src.utils.database import User
        db = current_app.db_manager
        db_session = db.get_session()

        if method == 'email':
            user = db_session.query(User).filter_by(email=identifier).first()
            if not user:
                user = User(email=identifier)
                db_session.add(user)
        else:
            user = db_session.query(User).filter_by(phone=identifier).first()
            if not user:
                user = User(phone=identifier)
                db_session.add(user)

        user.otp_hash = otp_hash
        user.otp_expires = expires
        db_session.commit()
        user_id = user.id
        db_session.close()
    except Exception as e:
        logger.error(f"OTP save failed: {e}")
        return jsonify({'status': 'error', 'message': 'Server error. Please retry.'}), 500

    try:
        if method == 'email':
            _send_email_otp(identifier, otp)
        else:
            _send_sms_otp(identifier, otp)
    except (OSError, smtplib.SMTPException, requests.RequestException, ValueError, RuntimeError) as exc:
        logger.error("OTP delivery failed for %s (%s)", method, type(exc).__name__)
        return jsonify({
            'status': 'error',
            'message': f'Could not send OTP by {method}. Please try again.'
        }), 502

    return jsonify({
        'status': 'success',
        'message': f'OTP sent to your {method}. Valid for {OTP_EXPIRY_MINUTES} minutes.',
        'dev_otp': otp if _show_dev_otp(method) else None,
    }), 200


@auth_bp.route('/api/auth/verify-otp', methods=['POST'])
def verify_otp():
    """Verify OTP and create session."""
    from flask import current_app
    data = request.get_json(silent=True) or {}

    method = data.get('method', '').strip().lower()
    identifier = data.get('identifier', '').strip()
    otp = data.get('otp', '').strip()

    if not otp or len(otp) != OTP_LENGTH or not otp.isdigit():
        return jsonify({'status': 'error', 'message': 'Invalid OTP format'}), 400

    try:
        from src.utils.database import User
        db = current_app.db_manager
        db_session = db.get_session()

        if method == 'email':
            user = db_session.query(User).filter_by(email=identifier).first()
        else:
            normalized_phone = _normalize_indian_phone(identifier)
            user = db_session.query(User).filter_by(phone=normalized_phone).first()

        if not user:
            db_session.close()
            return jsonify({'status': 'error', 'message': 'User not found. Send OTP first.'}), 404

        # Check expiry
        if not user.otp_expires or datetime.utcnow() > user.otp_expires:
            db_session.close()
            return jsonify({'status': 'error', 'message': 'OTP expired. Request a new one.'}), 400

        # Check hash
        if user.otp_hash != _hash_otp(otp):
            db_session.close()
            return jsonify({'status': 'error', 'message': 'Incorrect OTP'}), 400

        # OTP valid — clear it and set session
        user.otp_hash = None
        user.otp_expires = None
        user.last_login = datetime.utcnow()
        db_session.commit()

        session['user_id'] = user.id
        session['user_identifier'] = identifier
        session['auth_method'] = method
        session['broker_connected'] = user.is_broker_linked
        session['selected_broker'] = user.broker

        db_session.close()

        # Determine next step
        next_url = '/broker-select'
        if user.is_broker_linked and user.broker:
            next_url = '/'

        return jsonify({
            'status': 'success',
            'message': 'OTP verified',
            'next': next_url,
            'broker_linked': user.is_broker_linked,
        }), 200

    except Exception as e:
        logger.error(f"OTP verify error: {e}")
        return jsonify({'status': 'error', 'message': 'Server error'}), 500


@auth_bp.route('/api/auth/brokers', methods=['GET'])
def list_brokers():
    """Return list of supported brokers."""
    return jsonify({'status': 'success', 'data': SUPPORTED_BROKERS}), 200


@auth_bp.route('/api/auth/select-broker', methods=['POST'])
def select_broker():
    """Store selected broker in session."""
    if not session.get('user_id'):
        return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401

    data = request.get_json(silent=True) or {}
    broker_id = data.get('broker', '').strip().lower()

    broker = next((b for b in SUPPORTED_BROKERS if b['id'] == broker_id), None)
    if not broker:
        return jsonify({'status': 'error', 'message': 'Unsupported broker'}), 400

    session['selected_broker'] = broker_id
    return jsonify({
        'status': 'success',
        'broker': broker,
        'next': '/broker-login',
    }), 200


@auth_bp.route('/api/auth/broker-login', methods=['POST'])
def broker_login():
    """Authenticate with the selected broker's API."""
    from flask import current_app

    if not session.get('user_id'):
        return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401

    broker_id = session.get('selected_broker')
    if not broker_id:
        return jsonify({'status': 'error', 'message': 'No broker selected'}), 400

    data = request.get_json(silent=True) or {}

    # Route to broker-specific handler
    handler = _BROKER_HANDLERS.get(broker_id)
    if handler:
        return handler(data, current_app)
    # Generic handler for all other brokers
    return _generic_broker_login(broker_id, data, current_app)


@auth_bp.route('/api/auth/send-broker-otp', methods=['POST'])
def send_broker_otp():
    """Send OTP for broker login (simulated in dev, real API in production)."""
    if not session.get('user_id'):
        return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
    if os.getenv('FLASK_ENV') == 'production':
        return jsonify({'status': 'error', 'message': 'Simulated broker OTP is unavailable in production.'}), 503

    data = request.get_json(silent=True) or {}
    broker_id = data.get('broker', '').strip().lower() or session.get('selected_broker', '')
    user_id = data.get('user_id', '').strip()

    if not broker_id:
        return jsonify({'status': 'error', 'message': 'No broker selected'}), 400
    if not user_id:
        return jsonify({'status': 'error', 'message': 'User ID is required to send OTP'}), 400

    broker_def = next((b for b in SUPPORTED_BROKERS if b['id'] == broker_id), None)
    if not broker_def:
        return jsonify({'status': 'error', 'message': 'Unknown broker'}), 400

    # Generate a 6-digit OTP and store it in session for verification
    otp = _generate_otp()
    session['broker_otp'] = _hash_otp(otp)
    session['broker_otp_expires'] = (datetime.utcnow() + timedelta(minutes=OTP_EXPIRY_MINUTES)).isoformat()
    session['broker_otp_user'] = user_id

    broker_name = broker_def.get('name', broker_id)

    # In production this would call the broker's API to trigger OTP delivery
    # For development, we return the OTP for testing
    resp = {
        'status': 'success',
        'message': f'OTP sent to mobile number registered with {broker_name}',
    }
    if os.getenv('FLASK_ENV') != 'production':
        resp['dev_otp'] = otp

    return jsonify(resp), 200


def _generic_broker_login(broker_id, data, app):
    """Generic handler for brokers without dedicated API integration.

    Validates that all required login_fields have been supplied,
    stores them in the session, and marks the broker as connected.
    When the real SDK/API for a broker is integrated later, it can
    be added to _BROKER_HANDLERS to override this.
    """
    if os.getenv('FLASK_ENV') == 'production':
        return jsonify({'status': 'error', 'message': 'This broker integration is unavailable in production.'}), 503
    # Look up broker definition for required fields
    broker_def = next((b for b in SUPPORTED_BROKERS if b['id'] == broker_id), None)
    if not broker_def:
        return jsonify({'status': 'error', 'message': 'Unknown broker'}), 400

    required_fields = broker_def.get('login_fields', ['user_id', 'password'])
    missing = [f for f in required_fields if not data.get(f, '').strip()]
    if missing:
        labels = [f.replace('_', ' ').title() for f in missing]
        return jsonify({
            'status': 'error',
            'message': f'Missing required fields: {", ".join(labels)}'
        }), 400

    # Verify broker OTP if the broker requires an 'otp' field
    if 'otp' in required_fields:
        submitted_otp = data.get('otp', '').strip()
        stored_hash = session.get('broker_otp')
        expires_str = session.get('broker_otp_expires')
        if not stored_hash or not expires_str:
            return jsonify({
                'status': 'error',
                'message': 'Please click Send OTP first'
            }), 400
        if datetime.utcnow() > datetime.fromisoformat(expires_str):
            session.pop('broker_otp', None)
            session.pop('broker_otp_expires', None)
            return jsonify({
                'status': 'error',
                'message': 'OTP expired. Please send a new one.'
            }), 400
        if _hash_otp(submitted_otp) != stored_hash:
            return jsonify({
                'status': 'error',
                'message': 'Incorrect OTP. Please try again.'
            }), 400
        # OTP verified — clear it
        session.pop('broker_otp', None)
        session.pop('broker_otp_expires', None)
        session.pop('broker_otp_user', None)

    # Determine primary user identifier from the submitted fields
    broker_user = (data.get('user_id') or data.get('client_id') or '').strip()

    # Update user record in DB
    try:
        from src.utils.database import User
        db_session = app.db_manager.get_session()
        user = db_session.query(User).filter_by(id=session['user_id']).first()
        if user:
            user.broker = broker_id
            user.broker_user_id = broker_user
            user.is_broker_linked = True
            db_session.commit()
        db_session.close()
    except Exception as db_err:
        logger.warning(f"Could not update user broker info: {db_err}")

    session['broker_connected'] = True
    session['broker_user'] = broker_user

    broker_name = broker_def.get('name', broker_id)
    return jsonify({
        'status': 'success',
        'message': f'Connected to {broker_name} as {broker_user}',
        'user': broker_user,
        'next': '/',
    }), 200



def _zerodha_broker_login(data, app):
    """Handle Zerodha broker login using enctoken approach."""
    import requests as http_requests

    user_id = data.get('user_id', '').strip()
    password = data.get('password', '').strip()
    totp_code = data.get('totp', '').strip()

    if not user_id or not password:
        return jsonify({'status': 'error', 'message': 'User ID and Password are required'}), 400

    try:
        sess = http_requests.Session()
        sess.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'X-Kite-Version': '3'
        })

        # Step 1: Login
        login_resp = sess.post('https://kite.zerodha.com/api/login', data={
            'user_id': user_id,
            'password': password
        })
        login_data = login_resp.json()

        if login_data.get('status') != 'success':
            return jsonify({
                'status': 'error',
                'message': login_data.get('message', 'Invalid credentials'),
            }), 401

        request_id = login_data['data']['request_id']
        twofa_types = login_data['data'].get('twofa_types', [])
        twofa_type = twofa_types[0] if twofa_types else login_data['data'].get('twofa_type', 'totp')

        # If no TOTP provided yet, ask for it
        if not totp_code:
            return jsonify({
                'status': 'need_totp',
                'message': 'Credentials verified. Enter your TOTP code.',
                'request_id': request_id,
                'twofa_type': twofa_type,
            }), 200

        # Step 2: 2FA
        twofa_resp = sess.post('https://kite.zerodha.com/api/twofa', data={
            'request_id': request_id,
            'twofa_value': totp_code,
            'user_id': user_id,
            'twofa_type': twofa_type
        })
        twofa_data = twofa_resp.json()

        if twofa_data.get('status') != 'success':
            return jsonify({
                'status': 'error',
                'message': twofa_data.get('message', 'Invalid TOTP'),
            }), 401

        # Step 3: Extract enctoken
        enctoken = sess.cookies.get('enctoken')
        if not enctoken:
            return jsonify({
                'status': 'error',
                'message': 'Login succeeded but session token not received.',
            }), 500

        clean_token = enctoken.strip()

        # Step 4: Setup API client with enctoken
        from main import _setup_enctoken_auth, _save_access_token, _fetch_and_cache_wishlists
        success = _setup_enctoken_auth(app.api_client, clean_token)
        if not success:
            return jsonify({
                'status': 'error',
                'message': 'API validation failed after login',
            }), 500

        app.api_connected = True
        _save_access_token(clean_token)

        # Save session cookies
        try:
            import json as _json
            cookie_dict = {c.name: c.value for c in sess.cookies}
            cookie_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'data', 'session_cookies.json')
            os.makedirs(os.path.dirname(cookie_path), exist_ok=True)
            with open(cookie_path, 'w') as cf:
                _json.dump(cookie_dict, cf)
            _fetch_and_cache_wishlists(app, sess)
        except Exception as ck_err:
            logger.warning(f"Could not save session cookies: {ck_err}")

        # Update user record
        try:
            from src.utils.database import User
            db_session = app.db_manager.get_session()
            user = db_session.query(User).filter_by(id=session['user_id']).first()
            if user:
                user.broker = 'zerodha'
                user.broker_user_id = user_id
                user.is_broker_linked = True
                db_session.commit()
            db_session.close()
        except Exception as db_err:
            logger.warning(f"Could not update user broker info: {db_err}")

        session['broker_connected'] = True
        session['broker_user'] = user_id

        user_name = getattr(app.api_client, '_enctoken_user', user_id)

        return jsonify({
            'status': 'success',
            'message': f'Connected to Zerodha as {user_name}',
            'user': user_name,
            'next': '/',
        }), 200

    except Exception as e:
        logger.error(f"Broker login failed: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


# Map broker IDs to dedicated handlers (all others fall through to _generic_broker_login)

# --- Paytm Money Broker Login Handler ---
from src.api.paytm_money_client import PaytmMoneyAPIClient
from src.utils.broker_keys import get_broker_api_credentials

def _paytm_money_broker_login(data, app):
    """Handle Paytm Money broker login via redirect + request token exchange."""
    request_token = data.get('request_token', '').strip()
    state = data.get('state', '').strip()
    creds = get_broker_api_credentials('paytm_money')
    client = PaytmMoneyAPIClient(
        api_key=creds['api_key'],
        api_secret=creds['api_secret']
    )

    if not request_token:
        state = secrets.token_urlsafe(24)
        session['paytm_state'] = state
        login_url = client.get_login_url(state_key=state)
        return jsonify({
            'status': 'need_login',
            'login_url': login_url,
            'message': 'Redirecting to Paytm Money login.',
            'state': state,
        }), 200

    try:
        expected_state = session.get('paytm_state')
        if not expected_state or not state or not secrets.compare_digest(state, expected_state):
            return jsonify({'status': 'error', 'message': 'Invalid Paytm login state'}), 400

        session_data = client.generate_session(request_token)
        access_token = session_data.get('access_token')
        if not access_token:
            return jsonify({'status': 'error', 'message': 'Login failed: No access token received'}), 401

        # Store in session
        session['broker_connected'] = True
        session['broker_user'] = session_data.get('user_id', '')
        session['broker_access_token'] = access_token
        session.pop('paytm_state', None)

        # Update user record in DB
        try:
            from src.utils.database import User
            db_session = app.db_manager.get_session()
            user = db_session.query(User).filter_by(id=session['user_id']).first()
            if user:
                user.broker = 'paytm_money'
                user.broker_user_id = session_data.get('user_id', '')
                user.is_broker_linked = True
                db_session.commit()
            db_session.close()
        except Exception as db_err:
            logger.warning(f"Could not update user broker info: {db_err}")
        return jsonify({
            'status': 'success',
            'message': f"Connected to Paytm Money as {session_data.get('user_id', '')}",
            'user': session_data.get('user_id', ''),
            'next': '/',
        }), 200
    except Exception as e:
        logger.error(f"Paytm Money login failed: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

_BROKER_HANDLERS = {
    'zerodha': _zerodha_broker_login,
    'paytm_money': _paytm_money_broker_login,
}


@auth_bp.route('/api/auth/session', methods=['GET'])
def get_session_info():
    """Return current session state."""
    return jsonify({
        'authenticated': bool(session.get('user_id')),
        'user': session.get('user_identifier'),
        'broker': session.get('selected_broker'),
        'broker_connected': bool(session.get('broker_connected')),
    }), 200


# ────────────────────── OTP Delivery ──────────────────────

def _send_email_otp(email, otp):
    """Send OTP using authenticated SMTP with STARTTLS."""
    host = os.getenv('SMTP_HOST', '').strip()
    username = os.getenv('SMTP_USERNAME', '').strip()
    password = os.getenv('SMTP_PASSWORD', '')
    sender = os.getenv('SMTP_FROM', '').strip()
    if not all((host, username, password, sender)):
        if os.getenv('FLASK_ENV') == 'production' or any((host, username, password, sender)):
            raise ValueError('SMTP settings are incomplete.')
        return
    port = int(os.getenv('SMTP_PORT', '587'))
    message = EmailMessage()
    message['Subject'] = 'Your login verification code'
    message['From'] = sender
    message['To'] = email
    message.set_content(f'Your verification code is {otp}. It expires in {OTP_EXPIRY_MINUTES} minutes.')
    with smtplib.SMTP(host, port, timeout=15) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(username, password)
        smtp.send_message(message)


def _send_sms_otp(phone, otp):
    """Send OTP via SMS using Twilio when configured, otherwise log in development."""
    normalized_phone = _normalize_indian_phone(phone)
    provider = os.getenv('SMS_PROVIDER', '').strip().lower()

    if provider == 'twilio':
        account_sid = os.getenv('TWILIO_ACCOUNT_SID', '').strip()
        auth_token = os.getenv('TWILIO_AUTH_TOKEN', '').strip()
        from_number = os.getenv('TWILIO_FROM_NUMBER', '').strip()
        messaging_service_sid = os.getenv('TWILIO_MESSAGING_SERVICE_SID', '').strip()

        if not account_sid or not auth_token:
            raise ValueError('Twilio SMS is enabled but credentials are missing.')
        if not from_number and not messaging_service_sid:
            raise ValueError('Twilio SMS requires TWILIO_FROM_NUMBER or TWILIO_MESSAGING_SERVICE_SID.')

        payload = {
            'To': normalized_phone,
            'Body': f'Your Zerodha Trading Agent OTP is {otp}. It expires in {OTP_EXPIRY_MINUTES} minutes.'
        }
        if messaging_service_sid:
            payload['MessagingServiceSid'] = messaging_service_sid
        else:
            payload['From'] = from_number

        response = requests.post(
            f'https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json',
            data=payload,
            auth=(account_sid, auth_token),
            timeout=15,
        )

        if response.status_code >= 400:
            try:
                error_data = response.json()
                error_message = error_data.get('message', response.text)
            except Exception:
                error_message = response.text
            raise RuntimeError(f'Twilio SMS failed: {error_message}')

        data = response.json()
        logger.info(
            "SMS OTP sent via Twilio to %s (sid=%s, status=%s)",
            normalized_phone,
            data.get('sid'),
            data.get('status'),
        )
        return

    if os.getenv('FLASK_ENV') == 'production':
        raise ValueError('A configured SMS provider is required in production.')
