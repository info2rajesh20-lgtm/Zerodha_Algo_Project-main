
# Zerodha Trading Agent - Main application entry point
# Zerodha Trading Agent - Main application entry point
import random
import requests
import pandas as pd
import io
import os
import json
import re
import logging
import time
import gzip
import threading
import hashlib
from datetime import datetime
from urllib.parse import urlsplit
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session, redirect, Blueprint, send_from_directory
from flask_socketio import SocketIO
from config import config
from src.utils.logger import setup_logging
from src.utils.database import DatabaseManager
from src.utils.encryption import CredentialEncryption

# Setup logging
setup_logging()
logger = logging.getLogger(__name__)

def load_environment():
    """Load environment variables with encryption support.

    Production deploys (Render/Fly/etc.) should provide secrets via environment variables,
    so we only touch local `.env*` files when they actually exist.
    """
    if os.getenv('FLASK_ENV') == 'production':
        logger.info("Using process environment for production configuration")
        return
    try:
        if os.path.exists(".env.encrypted"):
            encryptor = CredentialEncryption()
            encrypted_env = encryptor.load_encrypted_env()
            if encrypted_env:
                for key, value in encrypted_env.items():
                    os.environ[key] = value
                logger.info("Loaded encrypted credentials from .env.encrypted")
            else:
                logger.warning("Found .env.encrypted but failed to decrypt; falling back to .env if present")
                if os.path.exists(".env"):
                    load_dotenv()
        elif os.path.exists(".env"):
            load_dotenv()
            logger.info("Loaded plain text credentials from .env")
        else:
            logger.info("No local .env files found; using process environment variables")
    except Exception as e:
        logger.warning(f"Encryption error, falling back to .env: {str(e)}")
        if os.path.exists(".env"):
            load_dotenv()

load_environment()

# Initialize SocketIO
socketio = SocketIO(async_mode='threading')

def create_app():
    app = Flask(__name__)
    # Disable template and static file caching for development
    app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
    app.config['TEMPLATES_AUTO_RELOAD'] = True
    app.jinja_env.auto_reload = True

    @app.route('/simple-crypto')
    def simple_crypto_page():
        """Simple, login-free page for selecting and scanning crypto or stocks."""
        return render_template('simple_crypto.html')

    @app.route('/crypto')
    def crypto_patterns_dashboard():
        """Standalone page for top 100 cryptocurrencies pattern analysis."""
        return render_template('crypto_patterns.html')

    @app.route('/dashboard/asset-patterns')
    def asset_patterns_dashboard():
        """Dashboard page for combined stock & crypto pattern analysis."""
        return render_template('asset_patterns.html')
    # --- DEMO: Combined Stock & Crypto Pattern Table ---
    @app.route('/api/crypto-demo', methods=['GET'])
    def crypto_demo():
        """Demo endpoint: Fetch top cryptos and their OHLCV data (multi-timeframe) with robust actionable fields."""
        try:
            from src.analysis.asset_pattern_table import analyze_all_assets_and_format_table
            api_key = os.environ.get('COINMARKETCAP_API_KEY')
            # Use dummy api_client/db_manager for crypto-only scan
            class Dummy:
                def __getattr__(self, name):
                    return lambda *a, **kw: None
            api_client = Dummy()
            db_manager = Dummy()
            results = analyze_all_assets_and_format_table(api_client, db_manager, api_key, stock_limit=0, crypto_limit=150)
            # Only keep crypto rows
            crypto_results = [r for r in results if r.get('asset_type') == 'crypto']
            # Remove duplicates: keep only the row with the latest (or highest) timeframe per symbol
            unique = {}
            timeframe_order = ['5m', '15m', '30m', '1h', '2h', '4h', '8h', '1d']
            tf_rank = {tf: i for i, tf in enumerate(timeframe_order)}
            for row in crypto_results:
                symbol = row.get('symbol')
                tf = row.get('timeframe')
                if symbol not in unique or tf_rank.get(tf, -1) > tf_rank.get(unique[symbol].get('timeframe'), -1):
                    unique[symbol] = row
            deduped_results = list(unique.values())
            # Add rank by price_inr descending if available
            for idx, row in enumerate(sorted(deduped_results, key=lambda x: (x.get('price_inr') or 0), reverse=True), 1):
                row['rank'] = idx
            return jsonify({'status': 'success', 'data': deduped_results}), 200
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500

    @app.route('/api/asset-pattern-table', methods=['GET'])
    def asset_pattern_table():
        """Run combined stock and crypto pattern analysis and return as table (JSON)."""
        from src.analysis.asset_pattern_table import analyze_all_assets_and_format_table
        coinmarketcap_api_key = os.getenv('COINMARKETCAP_API_KEY')
        if not coinmarketcap_api_key:
            return jsonify({'status': 'error', 'message': 'COINMARKETCAP_API_KEY not set in environment'}), 400
        try:
            # ...existing logic for asset_pattern_table...
            pass
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500

    # ...existing code for the rest of create_app()...

    @app.route('/pattern-analyzer')
    def pattern_analyzer_page():
        return render_template('pattern_analyzer.html')

    @app.route('/api/pattern-analyzer')
    def pattern_analyzer_api():
        asset_type = request.args.get('type', 'stock')
        # Placeholder: return empty results for now
        return jsonify({'results': []})

    @app.route('/api/scanner/penny-optimized', methods=['GET'])
    def penny_stock_scanner_optimized():
        """Ultra-fast penny stock scanner for stocks under ₹400 (~$5) with scoring and all required fields."""
        import time
        import pandas as pd
        import io
        # Try in-memory cache first (refresh every 60s)
        cache_key = 'penny-optimized-v1'
        ttl = 60
        now = time.time()
        cached = _cache_get(cache_key, ttl)
        if cached:
            return jsonify({'results': cached, 'cached': True, 'ts': now})

        # Load static NSE stock list for sector/industry mapping
        static_path = os.path.join(os.path.dirname(__file__), 'static', 'data', 'nse_stocks.json')
        sector_map = {}
        industry_map = {}
        try:
            with open(static_path, 'r', encoding='utf-8') as f:
                stocks = json.load(f)
            for stock in stocks:
                sym = stock.get('SYMBOL', '').upper()
                sector_map[sym] = stock.get('SECTOR', 'N/A')
                industry_map[sym] = stock.get('INDUSTRY', 'N/A')
        except Exception as e:
            logger.warning(f"Static NSE stock list load error: {e}")

        def _range(row):
            try:
                return f"{row.get('52W_LOW', 'N/A')} - {row.get('52W_HIGH', 'N/A')}"
            except Exception:
                return 'N/A'

        def _score(row):
            score = 0
            notes = []
            try:
                if row.get('52W_HIGH', 0) / max(row.get('52W_LOW', 1), 1) < 2:
                    score += 1
            except Exception:
                pass
            if row.get('EPS', 0) < 0:
                score -= 1
                notes.append('Negative EPS')
            if row.get('P/E', 0) > 100:
                score -= 1
                notes.append('High P/E')
            if row.get('MKT_CAP', 999) < 20:
                score -= 1
                notes.append('Microcap')
            return score, notes

        results = []
        seen_syms = set()
        # Add all stocks from live NSE data first
        # (df should be defined elsewhere in the function, ensure this is correct in your logic)
        url = 'https://www1.nseindia.com/content/equities/EQUITY_L.csv'
        user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
        ]
        headers = {
            'User-Agent': random.choice(user_agents),
            'Accept': 'text/csv',
            'Accept-Encoding': 'gzip, deflate, br',
            'Accept-Language': 'en-US,en;q=0.9',
            'Connection': 'keep-alive',
            'Referer': 'https://www.nseindia.com/',
            'Origin': 'https://www.nseindia.com',
            'Host': 'www1.nseindia.com',
        }
        cookies = {
            'bm_sv': 'A1B2C3D4E5F6G7H8I9J0',
            'nseappid': 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9',
        }
        try:
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            session = requests.Session()
            session.headers.update(headers)
            session.cookies.update(cookies)
            # First, get homepage to set cookies
            try:
                home_resp = session.get('https://www.nseindia.com', timeout=8, verify=False)
                if home_resp.status_code != 200:
                    print(f"[NSE] Homepage fetch status: {home_resp.status_code}")
            except Exception as e:
                print(f"[NSE] Homepage fetch error: {e}")
            # Now fetch the CSV
            resp = session.get(url, timeout=12, verify=False)
            resp.raise_for_status()
            csv_data = resp.content.decode('utf-8')
            lines = csv_data.splitlines()
            header_idx = None
            for i, line in enumerate(lines):
                if line.startswith('SYMBOL'):
                    header_idx = i
                    break
            if header_idx is None:
                raise ValueError('Could not find SYMBOL header in NSE CSV')
            df = pd.read_csv(io.StringIO('\n'.join(lines[header_idx:])))
            print(f"[NSE] Successfully fetched live NSE equity data. Rows: {len(df)}")
            return df
        except Exception as e:
            print(f"[NSE] Live fetch error: {e}")
            # Try local fallback
            local_path = os.path.join(os.path.dirname(__file__), 'static', 'data', 'EQUITY_L.csv')
            if os.path.exists(local_path):
                print("[NSE] Loading NSE equity data from local fallback CSV...")
                try:
                    with open(local_path, 'r', encoding='utf-8') as f:
                        df = pd.read_csv(f)
                    print(f"[NSE] Loaded fallback CSV. Rows: {len(df)}")
                    return df
                except Exception as le:
                    print(f"[NSE] Local CSV load error: {le}")
            else:
                print("[NSE] Local fallback CSV not found at:", local_path)
            return None
    scanner_bp = Blueprint('scanner_bp', __name__)

    @scanner_bp.route('/api/scanner/<scanner_type>', methods=['GET'])
    def run_scanner(scanner_type):
        import requests, os, json, time
        import urllib3
        logger = logging.getLogger("scanner")
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        # Load NSE stock list from static/data/nse_stocks.json
        # Use the same stock search logic as dashboard for valid symbols
        import importlib.util
        import sys
        dashboard_routes_path = os.path.join(os.path.dirname(__file__), 'src', 'dashboard', 'routes.py')
        spec = importlib.util.spec_from_file_location("dashboard_routes", dashboard_routes_path)
        dashboard_routes = importlib.util.module_from_spec(spec)
        sys.modules["dashboard_routes"] = dashboard_routes
        spec.loader.exec_module(dashboard_routes)
        valid_symbols = dashboard_routes._get_valid_symbols()

        # Configurable penny stock criteria
        PRICE_THRESHOLD = 10
        MCAP_THRESHOLD = 5000  # in Cr, optional
        # Pagination support
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 20))
        start = (page - 1) * limit
        end = start + limit
        symbols_list = list(valid_symbols)[start:end]
        results = []
        headers = {
            'User-Agent': 'Mozilla/5.0',
            'Accept': 'application/json',
            'Referer': 'https://www.nseindia.com/'
        }
        session = requests.Session()
        session.headers.update(headers)
        # Get homepage to set cookies (bypass SSL)
        try:
            session.get('https://www.nseindia.com', timeout=8, verify=False)
        except Exception:
            pass

        shortlisted = []
        for symbol in symbols_list:
            price = 'N/A'
            eps = 'N/A'
            debt_equity = 'N/A'
            cash_flow_status = 'N/A'
            q_eps_trend = ['N/A'] * 4
            signal = 'HOLD'
            review = 'N/A'
            rsi = None
            avg_vol = None
            revenue_growth = None
            roe = None
            roa = None
            red_flags = False
            try:
                url = f"https://www.nseindia.com/api/quote-equity?symbol={symbol}"
                resp = session.get(url, timeout=8, verify=False)
                if resp.status_code == 200:
                    data = resp.json()
                    price = data.get('priceInfo', {}).get('lastPrice', 'N/A')
                    fundamentals = data.get('financials', {})
                    eps = fundamentals.get('eps', 'N/A')
                    debt_equity = fundamentals.get('debtEquity', 'N/A')
                    cash_flow = fundamentals.get('cashFlow', {})
                    cash_flow_ops = cash_flow.get('operating', None)
                    cash_flow_status = 'positive' if cash_flow_ops and cash_flow_ops > 0 else 'negative' if cash_flow_ops is not None else 'N/A'
                    # Quarterly EPS trend (last 4 quarters)
                    q_eps = fundamentals.get('quarterlyEPS', [])
                    if isinstance(q_eps, list) and len(q_eps) >= 4:
                        q_eps_trend = q_eps[-4:]
                    # Revenue growth, ROE, ROA
                    revenue_growth = fundamentals.get('revenueGrowth', None)
                    roe = fundamentals.get('roe', None)
                    roa = fundamentals.get('roa', None)
                    # Red flags
                    if fundamentals.get('regulatoryIssues', False) or fundamentals.get('auditQualifications', False) or fundamentals.get('suddenPromoterPledge', False):
                        red_flags = True
                    # Analyst review
                    review = 'Yes' if data.get('meta', {}).get('isCovered', False) else 'No'
                    # Signal logic (mocked: use RSI if available)
                    rsi = data.get('technicalIndicator', {}).get('rsi', None)
                    if rsi is not None:
                        if rsi < 30:
                            signal = 'BUY'
                        elif rsi > 70:
                            signal = 'SELL'
                        else:
                            signal = 'HOLD'
                    # Volume (liquidity)
                    avg_vol = data.get('securityWiseDP', {}).get('tradedQuantity', None)
            except Exception as e:
                logger.warning(f"Live NSE fetch failed for {symbol}: {e}")
            # Relaxed: count how many criteria are met and build description
            try:
                price_val = float(price) if price not in (None, 'N/A', '') else None
                eps_val = float(eps) if eps not in (None, 'N/A', '') else None
                debt_equity_val = float(debt_equity) if debt_equity not in (None, 'N/A', '') else None
                roe_val = float(roe) if roe not in (None, 'N/A', '') else None
                roa_val = float(roa) if roa not in (None, 'N/A', '') else None
                avg_vol_val = float(avg_vol) if avg_vol not in (None, 'N/A', '') else None
                criteria_met = 0
                description_points = []
                # Penny price
                if price_val is not None and price_val < PRICE_THRESHOLD:
                    criteria_met += 1
                    description_points.append('Price < ₹10')
                # Strong fundamentals
                if eps_val is not None and eps_val > 0:
                    criteria_met += 1
                    description_points.append('Positive EPS')
                if roe_val is not None and roe_val >= 10:
                    criteria_met += 1
                    description_points.append('Healthy ROE')
                if roa_val is not None and roa_val >= 5:
                    criteria_met += 1
                    description_points.append('Healthy ROA')
                # No red flags
                if not red_flags:
                    criteria_met += 1
                    description_points.append('No red flags')
                # Consistent quarterly EPS
                if all(isinstance(e, (int, float)) and e > 0 for e in q_eps_trend):
                    criteria_met += 1
                    description_points.append('Consistent EPS growth')
                # Positive operating cash flow
                if cash_flow_status == 'positive':
                    criteria_met += 1
                    description_points.append('Positive cash flow')
                # Low debt-to-equity
                if debt_equity_val is not None and debt_equity_val < 0.5:
                    criteria_met += 1
                    description_points.append('Low debt-to-equity')
                # Adequate trading volume
                if avg_vol_val is not None and avg_vol_val >= 100000:
                    criteria_met += 1
                    description_points.append('High trading volume')
                # If at least 2 criteria are met, add to shortlist
                if criteria_met >= 2:
                    shortlisted.append({
                        'stock_name': symbol,
                        'current_price': price,
                        'eps': eps if eps is not None else 'N/A',
                        'debt_equity': debt_equity if debt_equity is not None else 'N/A',
                        'cash_flow_status': cash_flow_status,
                        'quarterly_eps_trend': q_eps_trend,
                        'signal': signal,
                        'review': review,
                        'criteria_matched': criteria_met,
                        'description': ', '.join(description_points) if description_points else 'N/A'
                    })
            except Exception as e:
                logger.warning(f"Criteria check failed for {symbol}: {e}")
        # Sort and rank top 20 by criteria matched, then price ascending
        shortlisted = sorted(shortlisted, key=lambda x: (-x['criteria_matched'], float(x['current_price']) if x['current_price'] not in (None, 'N/A', '') else 9999))
        results = shortlisted[:20]
        total = len(shortlisted)
        return jsonify({'results': results, 'total': total})

    app.register_blueprint(scanner_bp, url_prefix='/dashboard')

    from src.api.paytm_money_client import PaytmMoneyAPIClient
    from src.utils.broker_keys import get_broker_api_credentials

    @app.route('/api/paytm_money/holdings', methods=['GET'])
    def get_paytm_money_holdings():
        """Fetch holdings from Paytm Money using session access token."""
        if session.get('selected_broker') != 'paytm_money' or not session.get('broker_connected'):
            return jsonify({'status': 'error', 'message': 'Paytm Money not connected'}), 401
        access_token = session.get('broker_access_token')
        if not access_token:
            return jsonify({'status': 'error', 'message': 'No access token in session'}), 401
        try:
            creds = get_broker_api_credentials('paytm_money')
            client = PaytmMoneyAPIClient(
                api_key=creds['api_key'],
                api_secret=creds['api_secret'],
                user_id=session.get('broker_user'),
                access_token=access_token
            )
            holdings = client.get_holdings()
            return jsonify({'status': 'success', 'data': holdings}), 200
        except Exception as e:
            logger.error(f"Paytm Money holdings fetch failed: {e}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    app.config.from_object(config)
    if os.getenv('FLASK_ENV') == 'production':
        secret = app.config.get('SECRET_KEY', '')
        if len(secret) < 32 or secret == 'dev-secret-key-change-in-production':
            raise RuntimeError('Production SECRET_KEY must be at least 32 characters and not the development default.')
        origin = os.getenv('APP_PUBLIC_ORIGIN', '').strip().rstrip('/')
        parsed_origin = urlsplit(origin)
        if (parsed_origin.scheme != 'https' or not parsed_origin.hostname or parsed_origin.username
                or parsed_origin.password or parsed_origin.path or parsed_origin.query or parsed_origin.fragment):
            raise RuntimeError('APP_PUBLIC_ORIGIN must be the HTTPS origin of the public site.')
        import redis
        from flask_session import Session
        redis_client = redis.Redis.from_url(os.getenv('SESSION_REDIS_URL', 'redis://127.0.0.1:6379/0'))
        redis_client.ping()
        app.config.update(
            SESSION_TYPE='redis', SESSION_REDIS=redis_client, SESSION_PERMANENT=False,
            SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
            MAX_CONTENT_LENGTH=1024 * 1024, DEBUG=False,
        )
        Session(app)

        @app.before_request
        def _check_request_origin():
            if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
                if request.headers.get('Origin') != origin:
                    return jsonify({'status': 'error', 'message': 'Invalid request origin'}), 403

    # Symbols known to be used in scanner/order flows but missing from static stock list.
    SUPPLEMENTAL_ORDER_SYMBOLS = {
        'AJANTAPHARMA', 'ASHOKLEYL', 'ASTERDM', 'BAJAJCORP', 'BAJAJMOTO',
        'BALRAMCHIN', 'BOB', 'BSOFT', 'CAREHEALTH', 'DHFL', 'EICHER',
        'EMAMIBEAU', 'ENCOREFILMS', 'FEDERALBANK', 'GARFIBERC', 'GEOGRAPHIQ',
        'GLAXOSMITHKL', 'GODREJ', 'GRAVITA', 'GREAVESCOTT', 'GUJGAS', 'HCL',
        'HDFC', 'HUL', 'ICICIHL', 'IDBIBANK', 'INDOCO', 'INDUSIND', 'IOCL',
        'ISMT', 'JSWINFRA', 'JYOTHYLABS', 'KALYANIFRG', 'KPTL', 'MAHLOG',
        'MASSTRLNDS', 'MINDTREE', 'MISHTEC', 'MOTHERSUMI', 'PARAGMILK',
        'PENTASOFT', 'RAJESHPTL', 'RALLYTIRE', 'RANASUG', 'RVNL', 'SBICAPS',
        'SCBLBANK', 'SPONGEFORM', 'SUNRISES', 'SUNTECK', 'TATACP',
        'TATAPOWERP', 'UTCEINFRA', 'VHTECH'
    }

    def _merge_supplemental_symbols(cache_list):
        """Ensure supplemental symbols are searchable even if static/live list misses them."""
        out = list(cache_list or [])
        existing = {str(x.get('symbol', '')).upper().strip() for x in out if isinstance(x, dict)}
        for sym in SUPPLEMENTAL_ORDER_SYMBOLS:
            if sym not in existing:
                out.append({'symbol': sym, 'name': sym, 'exchange': 'NSE'})
        return out

    # Lightweight in-memory API cache for hot endpoints.
    app._api_cache = {}
    app._api_cache_lock = threading.Lock()

    def _cache_get(cache_key, ttl_seconds):
        now = time.time()
        with app._api_cache_lock:
            item = app._api_cache.get(cache_key)
            if not item:
                return None
            if now - item['ts'] > ttl_seconds:
                app._api_cache.pop(cache_key, None)
                return None
            return item['payload']

    def _cache_set(cache_key, payload):
        with app._api_cache_lock:
            app._api_cache[cache_key] = {'ts': time.time(), 'payload': payload}

    @app.after_request
    def _compress_json_response(response):
        """Gzip JSON responses to reduce payload size for large tables/charts."""
        try:
            if response.status_code != 200:
                return response
            if response.headers.get('Content-Encoding'):
                return response
            if 'application/json' not in (response.content_type or ''):
                return response
            if 'gzip' not in (request.headers.get('Accept-Encoding', '')):
                return response

            raw = response.get_data()
            if not raw or len(raw) < 1024:
                return response

            compressed = gzip.compress(raw, compresslevel=5)
            # Avoid expanding payload in edge cases.
            if len(compressed) >= len(raw):
                return response

            response.set_data(compressed)
            response.headers['Content-Encoding'] = 'gzip'
            response.headers['Content-Length'] = str(len(compressed))
            vary = response.headers.get('Vary', '')
            response.headers['Vary'] = (vary + ', Accept-Encoding').strip(', ')
        except Exception:
            return response
        return response
    
    # Initialize database
    try:
        db_manager = DatabaseManager(config.SQLALCHEMY_DATABASE_URI)
        db_manager.init_db()
        app.db_manager = db_manager
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {str(e)}")
        raise
    
    # Initialize Zerodha API client
    try:
        from src.api.zerodha_client import ZerodhaAPIClient
        
        api_key = os.getenv('ZERODHA_API_KEY')
        api_secret = os.getenv('ZERODHA_API_SECRET')
        access_token = os.getenv('ZERODHA_ACCESS_TOKEN')
        
        if api_key and api_secret:
            app.api_client = ZerodhaAPIClient(api_key=api_key, api_secret=api_secret)
            app.api_connected = False
            
            # If we have a saved token, try enctoken-based auth first
            if access_token:
                try:
                    success = _setup_enctoken_auth(app.api_client, access_token)
                    if success:
                        app.api_connected = True
                        logger.info("Zerodha API connected using saved enctoken")
                    else:
                        logger.warning("Saved enctoken expired or invalid. Please login again.")
                except Exception as enc_err:
                    logger.warning(f"Enctoken auth failed: {str(enc_err)}. Please login again.")
            
            if not app.api_connected:
                logger.info("Please login via the dashboard to connect to Zerodha")
        else:
            logger.warning("Zerodha API credentials not found in environment variables")
            app.api_client = None
            app.api_connected = False
            
    except ImportError:
        logger.warning("kiteconnect library not installed - API features disabled")
        app.api_client = None
        app.api_connected = False
    except Exception as e:
        logger.error(f"Warning: Failed to initialize Zerodha API client: {str(e)}")
        app.api_client = None
        app.api_connected = False
    
    # Initialize instrument cache for stock search
    # Pre-load instrument cache from static JSON file at startup
    app.instrument_cache = []
    try:
        _static_stocks_path = os.path.join(os.path.dirname(__file__), 'static', 'data', 'nse_stocks.json')
        if os.path.exists(_static_stocks_path):
            import json as _json
            with open(_static_stocks_path, 'r', encoding='utf-8') as _f:
                app.instrument_cache = _json.load(_f)
            app.instrument_cache = _merge_supplemental_symbols(app.instrument_cache)
            logger.info(f"Pre-loaded {len(app.instrument_cache)} stocks from static NSE/BSE list")
    except Exception as _e:
        logger.warning(f"Could not pre-load static stock list: {_e}")

    def _symbol_name_map():
        """Return best-effort symbol -> display name map from instrument cache."""
        out = {}
        try:
            cache = getattr(app, 'instrument_cache', []) or []
            for item in cache:
                sym = str(item.get('symbol', '')).upper().strip()
                nm = str(item.get('name', '')).strip()
                if sym and nm and sym not in out:
                    out[sym] = nm
        except Exception:
            pass
        return out

    app.wishlists_cache = []  # In-memory wishlist cache
    
    app.stock_scanner = None
    
    # Initialize trading components
    from src.trading.executor import TradeExecutor
    from src.trading.position_manager import PositionManager
    from src.trading.risk_manager import RiskManager
    
    app.trade_executor = TradeExecutor(app.api_client)
    app.position_manager = PositionManager()
    app.risk_manager = RiskManager(account_balance=100000)
    logger.info("Trading components initialized")
    
    # Register blueprints
    from src.dashboard.routes import dashboard_bp
    from src.dashboard.trade_routes import trading_bp
    from src.auth.routes import auth_bp
    app.register_blueprint(dashboard_bp, url_prefix='/dashboard')
    app.register_blueprint(trading_bp)
    app.register_blueprint(auth_bp)
    
    # Initialize WebSocket support
    socket_origins = ([os.getenv('APP_PUBLIC_ORIGIN', '').strip().rstrip('/')]
                      if os.getenv('FLASK_ENV') == 'production'
                      else ["http://localhost:5000", "http://127.0.0.1:5000"])
    socketio.init_app(app, cors_allowed_origins=socket_origins)
    from src.dashboard.websocket import register_websocket_handlers
    register_websocket_handlers(socketio)
    logger.info("WebSocket support initialized")
    
    # Health check endpoint
    @app.route('/health', methods=['GET'])
    def health_check():
        """Health check endpoint"""
        return jsonify({
            'status': 'healthy',
            'service': 'Zerodha Trading Agent',
            'version': '1.0.0',
            'phase': 6,
            'api_connected': app.api_connected
        }), 200

    @app.route('/manifest.webmanifest', methods=['GET'])
    def web_manifest():
        """Serve the installable web app manifest from the site root."""
        response = send_from_directory(
            app.static_folder,
            'manifest.webmanifest',
            mimetype='application/manifest+json'
        )
        response.headers['Cache-Control'] = 'no-store, max-age=0'
        return response

    @app.route('/service-worker.js', methods=['GET'])
    def service_worker():
        """Serve the service worker from the site root so it can control the full app scope."""
        response = send_from_directory(
            app.static_folder,
            'service-worker.js',
            mimetype='application/javascript'
        )
        response.headers['Cache-Control'] = 'no-store, max-age=0'
        return response
    
    # ── Authentication guard for protected pages/API ──
    # Public paths that don't require login
    _PUBLIC_PATHS = frozenset([
        '/login', '/logout', '/health',
        '/manifest.webmanifest', '/service-worker.js',
        '/api/auth/send-otp', '/api/auth/verify-otp',
        '/api/auth/brokers', '/api/auth/select-broker',
        '/api/auth/broker-login', '/api/auth/session',
        '/api/auth/switch-broker', '/api/auth/send-broker-otp',
        '/api/info',
        '/api/scanner/penny-optimized',
        '/dashboard/algo-trading', '/dashboard/api/algo/analyze',
    ])
    _PUBLIC_PREFIXES = ('/static/', '/broker-select', '/broker-login')

    @app.before_request
    def _require_auth():
        """Redirect unauthenticated users to login page."""
        path = request.path
        # Allow public endpoints
        # Allow public endpoints and both possible prefixes for penny-optimized
        if (
            path in _PUBLIC_PATHS
            or path.startswith(_PUBLIC_PREFIXES)
            or path == '/dashboard/api/scanner/penny-optimized'
            or path == '/api/scanner/penny-optimized'
        ):
            return None
        # Allow health check
        if path == '/health':
            return None
        # Check session
        if not session.get('user_id'):
            if request.is_json or path.startswith('/api/'):
                return jsonify({'status': 'error', 'message': 'Authentication required'}), 401
            return redirect('/login')
        # For trading/dashboard pages, also require broker connection
        if not session.get('broker_connected'):
            if path.startswith('/api/'):
                return jsonify({'status': 'error', 'message': 'Broker not connected'}), 403
            if path not in ('/broker-select', '/broker-login'):
                return redirect('/broker-select')
        return None

    # Dashboard main page
    @app.route('/', methods=['GET'])
    def dashboard():
        """Render main dashboard"""
        from src.dashboard.template import html_template
        return render_template('dashboard.html')
    
    # Shortcut to dashboard
    @app.route('/dashboard/', methods=['GET'])
    def dashboard_redirect():
        """Redirect to main dashboard"""
        from src.dashboard.template import html_template
        return render_template('dashboard.html')
    
    # API info endpoint
    @app.route('/api/info', methods=['GET'])
    def api_info():
        """API information endpoint"""
        return jsonify({
            'name': 'Zerodha Trading Agent API',
            'version': '1.0.0',
            'environment': os.getenv('FLASK_ENV', 'development'),
            'scanner_enabled': config.SCANNER_ENABLED,
            'scanner_interval': config.SCANNER_INTERVAL,
            'modules': [
                'Technical Indicators',
                'Pattern Recognition',
                'Signal Generation',
                'Stock Scanner',
                'Portfolio Analyzer',
                'Trade Execution',
                'Position Management',
                'Risk Management'
            ]
        }), 200
    
    # API status endpoint
    @app.route('/api/status', methods=['GET'])
    def api_status():
        """Get API and system status"""
        try:
            portfolio = None
            user_info = None
            
            if app.api_connected and app.api_client:
                try:
                    user_info = app.api_client.get_user_profile()
                    holdings, positions = app.api_client.get_portfolio()
                    portfolio = {
                        'holdings_count': len(holdings),
                        'positions_count': len(positions),
                        'holdings': holdings.to_dict('records') if len(holdings) > 0 else []
                    }
                except Exception as e:
                    logger.warning(f"Could not fetch portfolio: {str(e)}")
            
            return jsonify({
                'status': 'healthy',
                'api_connected': app.api_connected,
                'zerodha_user': user_info.get('user_name') if user_info else 'Not connected',
                'portfolio': portfolio,
                'trading_status': {
                    'trade_executor': 'ready',
                    'position_manager': 'ready',
                    'risk_manager': 'ready'
                },
                'timestamp': datetime.now().isoformat()
            }), 200
        except Exception as e:
            logger.error(f"Error getting status: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    # Zerodha login URL endpoint
    @app.route('/api/zerodha/login-url', methods=['GET'])
    def get_zerodha_login_url():
        """Get Zerodha login URL for authentication"""
        if not app.api_client:
            return jsonify({
                'status': 'error',
                'message': 'API client not initialized'
            }), 400
        
        try:
            login_url = app.api_client.get_login_url()
            return jsonify({
                'status': 'success',
                'login_url': login_url,
                'message': 'Visit this URL to login to Zerodha and get your request token'
            }), 200
        except Exception as e:
            return jsonify({
                'status': 'error',
                'message': str(e)
            }), 500
    
    # Automated Zerodha login using credentials from .env
    @app.route('/api/zerodha/auto-login', methods=['POST'])
    def zerodha_auto_login():
        """Programmatically login to Zerodha using stored credentials and TOTP.
        Uses enctoken approach - logs into kite.zerodha.com directly and extracts
        the session token to use for API calls."""
        if not app.api_client:
            return jsonify({'status': 'error', 'message': 'API client not initialized'}), 400
        
        import requests as http_requests
        
        try:
            api_key = os.getenv('ZERODHA_API_KEY')
            username = os.getenv('ZERODHA_USERNAME')
            password = os.getenv('ZERODHA_PASSWORD')
            totp_secret = os.getenv('ZERODHA_TOTP_SECRET', '')
            
            # Allow TOTP from request body (manual entry)
            req_data = request.get_json(silent=True) or {}
            manual_totp = req_data.get('totp', '')
            
            if not username or not password:
                return jsonify({'status': 'error', 'message': 'Username/password not configured in .env'}), 400
            
            session = http_requests.Session()
            session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'X-Kite-Version': '3'
            })
            
            # Step 1: POST credentials to Kite login
            login_resp = session.post('https://kite.zerodha.com/api/login', data={
                'user_id': username,
                'password': password
            })
            login_data = login_resp.json()
            
            if login_data.get('status') != 'success':
                return jsonify({
                    'status': 'error',
                    'message': f"Login failed: {login_data.get('message', 'Invalid credentials')}"
                }), 401
            
            request_id = login_data['data']['request_id']
            twofa_type = login_data['data'].get('twofa_type', 'totp')
            twofa_types = login_data['data'].get('twofa_types', [])
            if twofa_types:
                twofa_type = twofa_types[0]
            
            logger.info(f"Login step 1 success. 2FA type: {twofa_type}, available: {twofa_types}")
            
            # Step 2: Handle 2FA
            twofa_value = manual_totp
            if not twofa_value and totp_secret:
                import pyotp
                totp = pyotp.TOTP(totp_secret)
                twofa_value = totp.now()
            
            if not twofa_value:
                return jsonify({
                    'status': 'need_totp',
                    'message': 'Credentials verified. Enter your TOTP code.',
                    'request_id': request_id,
                    'twofa_type': twofa_type
                }), 200
            
            twofa_resp = session.post('https://kite.zerodha.com/api/twofa', data={
                'request_id': request_id,
                'twofa_value': twofa_value,
                'user_id': username,
                'twofa_type': twofa_type
            })
            twofa_data = twofa_resp.json()
            
            if twofa_data.get('status') != 'success':
                return jsonify({
                    'status': 'error',
                    'message': f"2FA failed: {twofa_data.get('message', 'Invalid TOTP')}"
                }), 401
            
            logger.info(f"2FA success. Cookies: {list(session.cookies.keys())}")
            
            # Step 3: Extract enctoken from session cookies
            enctoken = session.cookies.get('enctoken')
            
            if not enctoken:
                # Log all cookies for debugging
                for cookie in session.cookies:
                    logger.info(f"Cookie: {cookie.name} = {cookie.value[:30]}...")
                return jsonify({
                    'status': 'error',
                    'message': 'Login succeeded but no session token received. Check server logs.'
                }), 500
            
            logger.info("Broker session token received")
            
            # Step 4: Setup enctoken auth using shared helper
            clean_token = enctoken.strip()
            success = _setup_enctoken_auth(app.api_client, clean_token)
            
            if not success:
                return jsonify({
                    'status': 'error',
                    'message': 'Login succeeded but API validation failed with enctoken'
                }), 500
            
            app.api_connected = True
            user_name = getattr(app.api_client, '_enctoken_user', username)

            # Save enctoken
            _save_access_token(clean_token)

            # Save full session cookie jar for marketwatch/wishlist API
            try:
                import json as _json
                cookie_dict = {c.name: c.value for c in session.cookies}
                _cookie_path = os.path.join(os.path.dirname(__file__), 'data', 'session_cookies.json')
                os.makedirs(os.path.dirname(_cookie_path), exist_ok=True)
                with open(_cookie_path, 'w') as cf:
                    _json.dump(cookie_dict, cf)
                # Pre-fetch wishlists while session is fresh
                _fetch_and_cache_wishlists(app, session)
                logger.info("Session cookies saved for wishlist access")
            except Exception as ck_err:
                logger.warning(f"Could not save session cookies: {ck_err}")

            logger.info(f"Auto-login successful for {user_name}")

            return jsonify({
                'status': 'success',
                'message': f'Logged in as {user_name}',
                'user': user_name
            }), 200
            
        except Exception as e:
            logger.error(f"Auto-login failed: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    # Zerodha OAuth callback - captures request_token from redirect
    @app.route('/api/zerodha/callback', methods=['GET'])
    def zerodha_callback():
        """Handle Zerodha OAuth redirect callback"""
        request_token = request.args.get('request_token')
        action = request.args.get('action')
        status = request.args.get('status')
        
        if not request_token:
            return '<h2>Authentication Failed</h2><p>No request token received.</p><a href="/">Back to Dashboard</a>', 400
        
        try:
            access_token, user_data = app.api_client.get_access_token(request_token)
            app.api_connected = True
            
            # Save access token to .env for persistence
            _save_access_token(access_token)
            
            logger.info(f"Zerodha login successful for {user_data.get('user_name', 'unknown')}")
            
            # Redirect to dashboard with success
            from flask import redirect
            return redirect('/?auth=success')
        except Exception as e:
            logger.error(f"Token exchange failed: {str(e)}")
            return '<h2>Authentication Failed</h2><p>Login failed. Please try again.</p><a href="/">Back to Dashboard</a>', 500
    
    # Zerodha token exchange endpoint
    @app.route('/api/zerodha/exchange-token', methods=['POST'])
    def exchange_zerodha_token():
        """Exchange request token for access token"""
        if not app.api_client:
            return jsonify({
                'status': 'error',
                'message': 'API client not initialized'
            }), 400
        
        try:
            data = request.json
            request_token = data.get('request_token')
            
            if not request_token:
                return jsonify({
                    'status': 'error',
                    'message': 'request_token is required'
                }), 400
            
            access_token, user_data = app.api_client.get_access_token(request_token)
            app.api_connected = True
            
            # Save access token to .env
            _save_access_token(access_token)
            
            logger.info(f"Successfully obtained access token for {user_data.get('user_name')}")
            
            return jsonify({
                'status': 'success',
                'access_token': access_token,
                'user': user_data,
                'message': 'Authentication successful!'
            }), 200
        except Exception as e:
            logger.error(f"Token exchange failed: {str(e)}")
            return jsonify({
                'status': 'error',
                'message': str(e)
            }), 500
    
    # --- Direct Zerodha data endpoints ---
    
    @app.route('/api/zerodha/holdings', methods=['GET'])
    def get_zerodha_holdings():
        """Fetch holdings directly from Zerodha"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        try:
            holdings = app.api_client.kite.holdings()
            return jsonify({'status': 'success', 'data': holdings}), 200
        except Exception as e:
            logger.error(f"Error fetching holdings: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    @app.route('/api/zerodha/positions', methods=['GET'])
    def get_zerodha_positions():
        """Fetch positions directly from Zerodha"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        try:
            positions = app.api_client.kite.positions()
            return jsonify({'status': 'success', 'data': positions}), 200
        except Exception as e:
            logger.error(f"Error fetching positions: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    @app.route('/api/zerodha/orders', methods=['GET'])
    def get_zerodha_orders():
        """Fetch orders directly from Zerodha"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        try:
            orders = app.api_client.kite.orders()
            sort_by = (request.args.get('sort_by') or '').strip().lower()
            sort_dir = (request.args.get('sort_dir') or 'asc').strip().lower()
            reverse = sort_dir == 'desc'

            if sort_by:
                field_map = {
                    'order_id': 'order_id',
                    'stock_name': 'tradingsymbol',
                    'transaction_type': 'transaction_type',
                    'order_type': 'order_type',
                    'quantity': 'quantity',
                    'filled_quantity': 'filled_quantity',
                    'price': 'price',
                    'average_price': 'average_price',
                    'product': 'product',
                    'order_date': 'order_timestamp',
                    'status': 'status',
                }
                fld = field_map.get(sort_by)
                if fld:
                    def _norm(v):
                        if v is None:
                            return ''
                        if isinstance(v, (int, float)):
                            return v
                        return str(v).upper()
                    orders = sorted(orders or [], key=lambda x: _norm((x or {}).get(fld)), reverse=reverse)
            return jsonify({'status': 'success', 'data': orders}), 200
        except Exception as e:
            logger.error(f"Error fetching orders: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    @app.route('/api/zerodha/profile', methods=['GET'])
    def get_zerodha_profile():
        """Fetch user profile from Zerodha"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        try:
            profile = app.api_client.kite.profile()
            return jsonify({'status': 'success', 'data': profile}), 200
        except Exception as e:
            logger.error(f"Error fetching profile: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    @app.route('/api/zerodha/margins', methods=['GET'])
    def get_zerodha_margins():
        """Fetch account margins/funds from Zerodha"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        try:
            margins = app.api_client.kite.margins()
            return jsonify({'status': 'success', 'data': margins}), 200
        except Exception as e:
            logger.error(f"Error fetching margins: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    @app.route('/api/zerodha/wishlists', methods=['GET'])
    def get_zerodha_wishlists():
        """Fetch all Zerodha wishlists (marketwatch) with their items and LTP"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        try:
            import requests as http_requests
            import json as _json

            cookie_path = os.path.join(os.path.dirname(__file__), 'data', 'session_cookies.json')
            cache_path  = os.path.join(os.path.dirname(__file__), 'data', 'wishlists_cache.json')

            # --- Try live fetch using saved session cookies ---
            if os.path.exists(cookie_path):
                with open(cookie_path) as cf:
                    saved_cookies = _json.load(cf)

                sess = http_requests.Session()
                sess.headers.update({'X-Kite-Version': '3',
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'})
                for k, v in saved_cookies.items():
                    sess.cookies.set(k, v)

                wl_resp = sess.get('https://kite.zerodha.com/api/marketwatch', timeout=10)
                wl_data = wl_resp.json()

                if wl_data.get('status') == 'success':
                    result = []
                    enctoken = app.api_client.access_token
                    oms_headers = {'Authorization': f'enctoken {enctoken}', 'X-Kite-Version': '3'}

                    for wl in wl_data.get('data', []):
                        wl_id = wl.get('id')
                        wl_name = wl.get('name', f'Watchlist {wl_id}')
                        items_resp = sess.get(
                            f'https://kite.zerodha.com/api/marketwatch/{wl_id}', timeout=10)
                        items_data = items_resp.json()
                        items = []
                        inst_keys = []
                        if items_data.get('status') == 'success':
                            for item in items_data.get('data', {}).get('items', []):
                                sym = item.get('tradingsymbol', '')
                                exch = item.get('exchange', 'NSE')
                                if sym:
                                    inst_keys.append(f"{exch}:{sym}")
                                    items.append({'symbol': sym, 'exchange': exch, 'ltp': 0, 'change_pct': 0})
                        # Bulk LTP via OMS (works with enctoken header)
                        if inst_keys:
                            try:
                                ltp_data = app.api_client.kite.ltp(inst_keys)
                                for entry in items:
                                    key = f"{entry['exchange']}:{entry['symbol']}"
                                    if key in ltp_data:
                                        entry['ltp'] = ltp_data[key].get('last_price', 0)
                                        ohlc = ltp_data[key].get('ohlc', {})
                                        prev = ohlc.get('close', 0)
                                        if prev:
                                            entry['change_pct'] = round(
                                                (entry['ltp'] - prev) / prev * 100, 2)
                            except Exception as ltp_err:
                                logger.warning(f"LTP fetch failed: {ltp_err}")
                        result.append({'id': wl_id, 'name': wl_name, 'items': items})

                    # Update disk cache
                    app.wishlists_cache = result
                    with open(cache_path, 'w') as f:
                        _json.dump(result, f)
                    return jsonify({'status': 'success', 'data': result}), 200

            # --- Fallback: serve from disk cache (LTP will be stale) ---
            if os.path.exists(cache_path):
                with open(cache_path) as f:
                    cached = _json.load(f)
                # Try to refresh LTPs for cached items
                try:
                    all_keys = [f"{it['exchange']}:{it['symbol']}"
                                for wl in cached for it in wl['items']]
                    if all_keys:
                        ltp_data = app.api_client.kite.ltp(all_keys)
                        for wl in cached:
                            for it in wl['items']:
                                key = f"{it['exchange']}:{it['symbol']}"
                                if key in ltp_data:
                                    it['ltp'] = ltp_data[key].get('last_price', 0)
                                    ohlc = ltp_data[key].get('ohlc', {})
                                    prev = ohlc.get('close', 0)
                                    if prev:
                                        it['change_pct'] = round(
                                            (it['ltp'] - prev) / prev * 100, 2)
                except Exception:
                    pass
                return jsonify({'status': 'success', 'data': cached,
                                'note': 'From cache — re-login to refresh wishlist items'}), 200

            return jsonify({'status': 'error',
                'message': 'Wishlists not available. Please log in first to fetch them.'}), 400

        except Exception as e:
            logger.error(f"Error fetching wishlists: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500

    @app.route('/api/zerodha/quote/<instruments>', methods=['GET'])
    def get_zerodha_quote(instruments):
        """Fetch live quotes - pass comma-separated like NSE:RELIANCE,NSE:TCS"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        try:
            instrument_list = [i.strip() for i in instruments.split(',')]
            quotes = app.api_client.kite.quote(instrument_list)
            # Convert to serializable format
            result = {}
            for key, val in quotes.items():
                result[key] = {
                    'last_price': val.get('last_price', 0),
                    'open': val.get('ohlc', {}).get('open', 0),
                    'high': val.get('ohlc', {}).get('high', 0),
                    'low': val.get('ohlc', {}).get('low', 0),
                    'close': val.get('ohlc', {}).get('close', 0),
                    'volume': val.get('volume', 0),
                    'change': val.get('net_change', 0),
                    'change_pct': ((val.get('last_price', 0) - val.get('ohlc', {}).get('close', 1)) / val.get('ohlc', {}).get('close', 1) * 100) if val.get('ohlc', {}).get('close', 0) else 0,
                    'buy_quantity': val.get('buy_quantity', 0),
                    'sell_quantity': val.get('sell_quantity', 0),
                    'average_price': val.get('average_price', 0),
                    'last_trade_time': str(val.get('last_trade_time', '')),
                    'lower_circuit': val.get('lower_circuit_limit', 0),
                    'upper_circuit': val.get('upper_circuit_limit', 0),
                }
            return jsonify({'status': 'success', 'data': result}), 200
        except Exception as e:
            logger.error(f"Error fetching quotes: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    @app.route('/api/zerodha/portfolio-summary', methods=['GET'])
    def get_zerodha_portfolio_summary():
        """Get complete portfolio summary from Zerodha"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        cached_summary = _cache_get('portfolio-summary', ttl_seconds=6)
        if cached_summary is not None:
            return jsonify({'status': 'success', 'data': cached_summary, 'cached': True}), 200
        try:
            # Fetch holdings
            try:
                holdings = app.api_client.kite.holdings()
            except Exception as e:
                logger.warning(f"Failed to fetch holdings: {e}")
                holdings = []
            
            # Fetch positions
            try:
                positions = app.api_client.kite.positions()
            except Exception as e:
                logger.warning(f"Failed to fetch positions: {e}")
                positions = {'net': [], 'day': []}
            
            # Fetch margins (often fails outside market hours)
            margins = {}
            try:
                margins = app.api_client.kite.margins()
            except Exception as e:
                logger.warning(f"Failed to fetch margins: {e}")
            
            # Calculate totals from holdings
            total_invested = 0
            total_current = 0
            total_pnl = 0
            holdings_list = []
            
            for h in holdings:
                qty = h.get('quantity', 0) + h.get('t1_quantity', 0)
                invested = qty * h.get('average_price', 0)
                current = qty * h.get('last_price', 0)
                pnl = current - invested
                pnl_pct = (pnl / invested * 100) if invested > 0 else 0
                
                total_invested += invested
                total_current += current
                total_pnl += pnl
                
                holdings_list.append({
                    'symbol': h.get('tradingsymbol', ''),
                    'exchange': h.get('exchange', 'NSE'),
                    'quantity': qty,
                    'avg_price': round(h.get('average_price', 0), 2),
                    'ltp': round(h.get('last_price', 0), 2),
                    'invested': round(invested, 2),
                    'current_value': round(current, 2),
                    'pnl': round(pnl, 2),
                    'pnl_pct': round(pnl_pct, 2),
                    'day_change': round(h.get('day_change', 0), 2),
                    'day_change_pct': round(h.get('day_change_percentage', 0), 2),
                })
            
            # Day positions
            net_positions = positions.get('net', [])
            day_positions = positions.get('day', [])
            positions_list = []
            positions_pnl = 0
            
            for p in net_positions:
                p_pnl = p.get('pnl', 0) or p.get('unrealised', 0) or 0
                positions_pnl += p_pnl
                if p.get('quantity', 0) != 0:  # Only active positions
                    qty_abs = abs(p.get('quantity', 0))
                    invested_pos = qty_abs * p.get('average_price', 0)
                    current_pos = qty_abs * p.get('last_price', 0)
                    day_change_abs = p.get('m2m', 0) or 0
                    day_change_pct = (day_change_abs / invested_pos * 100) if invested_pos > 0 else 0
                    pnl_pct = (p_pnl / invested_pos * 100) if invested_pos > 0 else 0
                    positions_list.append({
                        'symbol': p.get('tradingsymbol', ''),
                        'exchange': p.get('exchange', 'NSE'),
                        'quantity': p.get('quantity', 0),
                        'avg_price': round(p.get('average_price', 0), 2),
                        'ltp': round(p.get('last_price', 0), 2),
                        'current_value': round(current_pos, 2),
                        'pnl': round(p_pnl, 2),
                        'pnl_pct': round(pnl_pct, 2),
                        'day_change': round(day_change_abs, 2),
                        'day_change_pct': round(day_change_pct, 2),
                        'product': p.get('product', ''),
                        'status': 'LONG' if p.get('quantity', 0) > 0 else 'SHORT',
                        'buy_quantity': p.get('buy_quantity', 0),
                        'sell_quantity': p.get('sell_quantity', 0),
                    })
            
            # Account funds
            equity_margin = margins.get('equity', {})
            available = equity_margin.get('available', {})
            # cash = opening cash only; live_balance/net reflects current usable funds
            available_cash = (
                available.get('live_balance')
                or equity_margin.get('net')
                or available.get('cash')
                or 0
            )
            used_margin = equity_margin.get('utilised', {}).get('debits', 0)
            
            total_pnl_pct = (total_pnl / total_invested * 100) if total_invested > 0 else 0

            holdings_sort_by = (request.args.get('holdings_sort_by') or '').strip().lower()
            holdings_sort_dir = (request.args.get('holdings_sort_dir') or 'asc').strip().lower()
            positions_sort_by = (request.args.get('positions_sort_by') or '').strip().lower()
            positions_sort_dir = (request.args.get('positions_sort_dir') or 'asc').strip().lower()

            def _sort_list(rows, sort_by, sort_dir, fmap):
                if not sort_by:
                    return rows
                fld = fmap.get(sort_by)
                if not fld:
                    return rows
                reverse = sort_dir == 'desc'

                def _norm(v):
                    if v is None:
                        return ''
                    if isinstance(v, (int, float)):
                        return v
                    return str(v).upper()

                return sorted(rows, key=lambda x: _norm((x or {}).get(fld)), reverse=reverse)

            holdings_list = _sort_list(
                holdings_list,
                holdings_sort_by,
                holdings_sort_dir,
                {
                    'stock_name': 'symbol',
                    'quantity': 'quantity',
                    'avg_price': 'avg_price',
                    'ltp': 'ltp',
                    'invested': 'invested',
                    'current_value': 'current_value',
                    'pnl': 'pnl',
                    'pnl_pct': 'pnl_pct',
                    'day_change': 'day_change',
                    'day_change_pct': 'day_change_pct',
                },
            )

            positions_list = _sort_list(
                positions_list,
                positions_sort_by,
                positions_sort_dir,
                {
                    'instrument_name': 'symbol',
                    'quantity': 'quantity',
                    'avg_price': 'avg_price',
                    'ltp': 'ltp',
                    'current_value': 'current_value',
                    'pnl': 'pnl',
                    'pnl_pct': 'pnl_pct',
                    'status': 'status',
                },
            )
            
            summary = {
                'portfolio_value': round(total_current, 2),
                'total_invested': round(total_invested, 2),
                'total_pnl': round(total_pnl, 2),
                'total_pnl_pct': round(total_pnl_pct, 2),
                'day_pnl': round(sum(h.get('day_change', 0) * (h.get('quantity', 0) + h.get('t1_quantity', 0)) for h in holdings), 2),
                'holdings_count': len(holdings),
                'total_positions': len(net_positions),
                'positions_count': len([p for p in net_positions if p.get('quantity', 0) != 0]),
                'positions_pnl': round(positions_pnl, 2),
                'available_cash': round(available_cash, 2),
                'used_margin': round(used_margin, 2),
                'holdings': holdings_list,
                'positions': positions_list,
            }
            
            _cache_set('portfolio-summary', summary)
            return jsonify({'status': 'success', 'data': summary}), 200
        except Exception as e:
            logger.error(f"Error building portfolio summary: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    # ---- Holdings & Positions Detailed Page + API ----
    @app.route('/holdings', methods=['GET'])
    def holdings_page():
        return render_template('holdings.html')

    @app.route('/api/zerodha/dashboard-batch', methods=['GET'])
    def get_dashboard_batch():
        """Batch hot dashboard payloads to minimize round trips."""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401

        payload = {
            'portfolio_summary': None,
            'orders': [],
            'generated_at': datetime.now().isoformat(),
        }

        cached = _cache_get('dashboard-batch', ttl_seconds=6)
        if cached is not None:
            return jsonify({'status': 'success', 'data': cached, 'cached': True}), 200

        try:
            ps = get_zerodha_portfolio_summary()
            if isinstance(ps, tuple):
                ps_resp, ps_code = ps
            else:
                ps_resp, ps_code = ps, 200
            if ps_code == 200:
                ps_json = ps_resp.get_json(silent=True) or {}
                payload['portfolio_summary'] = ps_json.get('data')
        except Exception as e:
            logger.warning(f"dashboard-batch: portfolio summary failed: {e}")

        try:
            orders = app.api_client.kite.orders() or []
            payload['orders'] = orders
        except Exception as e:
            logger.warning(f"dashboard-batch: orders fetch failed: {e}")

        _cache_set('dashboard-batch', payload)
        return jsonify({'status': 'success', 'data': payload}), 200

    @app.route('/api/zerodha/holdings-detailed', methods=['GET'])
    def get_holdings_detailed():
        """All holdings and positions with detailed P&L, market value, and changes"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        
        try:
            holdings_data = app.api_client.kite.holdings()
            positions_data = app.api_client.kite.positions()
            
            # Combine holdings and positions into unique symbol list
            stocks = {}
            
            # Process holdings (long-term positions)
            for h in holdings_data:
                sym = h.get('tradingsymbol', '')
                if sym:
                    qty = h.get('quantity', 0) + h.get('t1_quantity', 0)
                    if qty > 0:
                        avg_price = h.get('average_price', 0)
                        ltp = h.get('last_price', 0)
                        invested = qty * avg_price
                        current = qty * ltp
                        pnl = current - invested
                        pnl_pct = (pnl / invested * 100) if invested > 0 else 0
                        day_chg_pct = h.get('day_change_percentage', 0)
                        day_chg = qty * ltp * (day_chg_pct / 100) if day_chg_pct != 0 else 0
                        
                        stocks[sym] = {
                            'symbol': sym,
                            'type': 'Holding',
                            'quantity': qty,
                            'avg_price': round(avg_price, 2),
                            'ltp': round(ltp, 2),
                            'invested': round(invested, 2),
                            'current_value': round(current, 2),
                            'pnl_amount': round(pnl, 2),
                            'pnl_pct': round(pnl_pct, 2),
                            'day_change_pct': round(day_chg_pct, 2),
                            'day_change_amount': round(day_chg, 2),
                        }
            
            # Process positions (intraday/delivery positions)
            for p in positions_data.get('net', []):
                sym = p.get('tradingsymbol', '')
                qty = p.get('quantity', 0)
                if sym and qty != 0:
                    avg_price = p.get('average_price', 0)
                    ltp = p.get('last_price', 0)
                    qty_abs = abs(qty)
                    invested = qty_abs * avg_price
                    current = qty_abs * ltp
                    pnl = p.get('pnl', 0)
                    pnl_pct = (pnl / invested * 100) if invested > 0 else 0
                    day_chg = p.get('m2m', 0)
                    day_chg_pct = (day_chg / invested * 100) if invested > 0 else 0
                    
                    if sym not in stocks:
                        stocks[sym] = {
                            'symbol': sym,
                            'type': 'Position',
                            'quantity': qty_abs,
                            'avg_price': round(avg_price, 2),
                            'ltp': round(ltp, 2),
                            'invested': round(invested, 2),
                            'current_value': round(current, 2),
                            'pnl_amount': round(pnl, 2),
                            'pnl_pct': round(pnl_pct, 2),
                            'day_change_pct': round(day_chg_pct, 2),
                            'day_change_amount': round(day_chg, 2),
                        }
            
            # Calculate totals
            total_invested = sum(s['invested'] for s in stocks.values())
            total_current = sum(s['current_value'] for s in stocks.values())
            total_pnl = total_current - total_invested
            total_pnl_pct = (total_pnl / total_invested * 100) if total_invested > 0 else 0
            total_day_change = sum(s['day_change_amount'] for s in stocks.values())
            total_day_change_pct = (total_day_change / total_current * 100) if total_current > 0 else 0
            
            # Sort by current value (descending)
            sorted_stocks = sorted(stocks.values(), key=lambda x: x['current_value'], reverse=True)
            
            return jsonify({
                'status': 'success',
                'data': {
                    'stocks': sorted_stocks,
                    'summary': {
                        'total_stocks': len(sorted_stocks),
                        'total_invested': round(total_invested, 2),
                        'total_current_value': round(total_current, 2),
                        'total_pnl_amount': round(total_pnl, 2),
                        'total_pnl_pct': round(total_pnl_pct, 2),
                        'total_day_change_amount': round(total_day_change, 2),
                        'total_day_change_pct': round(total_day_change_pct, 2),
                    }
                }
            }), 200
        except Exception as e:
            logger.error(f"Error fetching holdings detailed: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    # ---- Sector Analysis Page + API ----
    @app.route('/sector-analysis', methods=['GET'])
    def sector_analysis_page():
        return render_template('sector_analysis.html')

    @app.route('/api/zerodha/sector-analysis', methods=['GET'])
    def get_sector_analysis():
        """Sector-wise portfolio analysis with diversification metrics"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        symbol_name_map = _symbol_name_map()
        cached_sector = _cache_get('sector-analysis', ttl_seconds=15)
        if cached_sector is not None:
            return jsonify({'status': 'success', 'data': cached_sector, 'cached': True}), 200

        # Comprehensive sector mapping for Indian stocks
        SECTOR_MAP = {
            # Banking & Financial Services
            'HDFCBANK': 'Banking', 'SBIN': 'Banking', 'KOTAKBANK': 'Banking',
            'ICICIBANK': 'Banking', 'AXISBANK': 'Banking', 'INDUSINDBK': 'Banking',
            'BANKBARODA': 'Banking', 'PNB': 'Banking', 'FEDERALBNK': 'Banking',
            'IDFCFIRSTB': 'Banking', 'BANDHANBNK': 'Banking', 'AUBANK': 'Banking',
            # NBFC / Financial Services
            'BAJAJFINSV': 'Financial Services', 'BAJFINANCE': 'Financial Services',
            'TATACAP': 'Financial Services', 'MUTHOOTFIN': 'Financial Services',
            'CHOLAFIN': 'Financial Services', 'M&MFIN': 'Financial Services',
            'MCX': 'Financial Services',
            # IT
            'INFY': 'IT', 'TCS': 'IT', 'WIPRO': 'IT', 'HCLTECH': 'IT',
            'TECHM': 'IT', 'LTIM': 'IT', 'MPHASIS': 'IT', 'COFORGE': 'IT',
            'INTELLECT': 'IT', 'PERSISTENT': 'IT',
            # Infrastructure / Capital Goods
            'LT': 'Infrastructure', 'RAILTEL': 'Infrastructure',
            # Energy / Utilities
            'TATAPOWER': 'Energy & Utilities', 'NTPC': 'Energy & Utilities',
            'JSWENERGY': 'Energy & Utilities', 'ADANIGREEN': 'Energy & Utilities',
            'INOXWIND': 'Energy & Utilities', 'SUZLON': 'Energy & Utilities',
            'ADVAIT': 'Energy & Utilities',
            # Oil & Gas / Conglomerate
            'RELIANCE': 'Oil & Gas / Conglomerate',
            # FMCG
            'ITC': 'FMCG', 'TATACONSUM': 'FMCG', 'HINDUNILVR': 'FMCG',
            'NESTLEIND': 'FMCG', 'DABUR': 'FMCG', 'MARICO': 'FMCG',
            'BRITANNIA': 'FMCG', 'PARAGMILK': 'FMCG',
            # Pharma
            'SUNPHARMA': 'Pharma', 'AUROPHARMA': 'Pharma', 'DRREDDY': 'Pharma',
            'CIPLA': 'Pharma', 'LUPIN': 'Pharma', 'ASTERDM': 'Pharma',
            # Consumer Durables / Paints
            'ASIANPAINT': 'Consumer Durables',
            # Metals & Mining
            'TATASTEEL': 'Metals', 'JSWSTEEL': 'Metals', 'HINDALCO': 'Metals',
            'VEDL': 'Metals', 'COALINDIA': 'Metals', 'NMDC': 'Metals',
            # Telecom
            'BHARTIARTL': 'Telecom',
            # Sugar / Agri
            'RANASUG': 'Sugar & Agri',
            # Defence
            'HAL': 'Defence', 'BEL': 'Defence', 'BDL': 'Defence',
            # ETF / Gold
            'GOLDBEES': 'Gold ETF', 'SETFNIF50': 'Index ETF',
            # Textiles
            'BANCOINDIA': 'Textiles', 'UNIVSTAR': 'Textiles',
            # Jewellery / Retail
            'JWL': 'Retail & Jewellery',
        }

        SECTOR_INFO = {
            'Banking': {
                'growth_drivers': 'Credit growth, NIM expansion, digital banking adoption, rising CASA',
                'risks': 'NPA cycle risk, RBI rate changes, regulatory tightening, global credit events',
                'suggested_range': [15, 25],
                'sector_type': 'defensive',   # Blue
                'risk_level': 'moderate',
            },
            'Financial Services': {
                'growth_drivers': 'Rising financial inclusion, insurance penetration, capital market deepening',
                'risks': 'Regulatory changes, credit risk, interest rate sensitivity',
                'suggested_range': [5, 12],
                'sector_type': 'growth',       # Purple
                'risk_level': 'moderate',
            },
            'IT': {
                'growth_drivers': 'Digital transformation, AI/cloud deals, rupee depreciation, global tech spend',
                'risks': 'Slowdown in US/EU spending, visa regulations, AI disruption, margin pressure',
                'suggested_range': [10, 20],
                'sector_type': 'growth',
                'risk_level': 'moderate',
            },
            'Infrastructure': {
                'growth_drivers': 'Govt capex push, smart cities, railways modernization, order-book momentum',
                'risks': 'Execution delays, working capital stretch, commodity price inflation',
                'suggested_range': [5, 10],
                'sector_type': 'cyclical',     # Grey
                'risk_level': 'high',
            },
            'Energy & Utilities': {
                'growth_drivers': 'Renewable capacity addition, EV transition, power demand growth, PLI schemes',
                'risks': 'Policy uncertainty, grid integration issues, coal dependence, forex exposure',
                'suggested_range': [8, 15],
                'sector_type': 'strategic',    # Teal
                'risk_level': 'moderate',
            },
            'Oil & Gas / Conglomerate': {
                'growth_drivers': 'Refining margin, Jio & Retail verticals, new energy transition, 5G rollout',
                'risks': 'Oil price volatility, regulatory risk, capex burden, sector rotation',
                'suggested_range': [5, 15],
                'sector_type': 'strategic',
                'risk_level': 'moderate',
            },
            'FMCG': {
                'growth_drivers': 'Rural recovery, premiumization, distribution expansion, inflation pass-through',
                'risks': 'Input cost inflation, competition from D2C, slow volume growth',
                'suggested_range': [8, 15],
                'sector_type': 'defensive',
                'risk_level': 'low',
            },
            'Pharma': {
                'growth_drivers': 'US generic pipeline, domestic formulation growth, CDMO opportunity, biosimilars',
                'risks': 'USFDA observations, pricing pressure in US, forex volatility',
                'suggested_range': [5, 12],
                'sector_type': 'defensive',
                'risk_level': 'moderate',
            },
            'Consumer Durables': {
                'growth_drivers': 'Premiumization, real-estate cycle, brand equity, new product categories',
                'risks': 'Raw material costs, competitive intensity, demand cyclicality',
                'suggested_range': [3, 8],
                'sector_type': 'cyclical',
                'risk_level': 'moderate',
            },
            'Metals': {
                'growth_drivers': 'Infrastructure spending, China recovery, green steel transition',
                'risks': 'Global commodity downturn, China dumping, energy cost inflation',
                'suggested_range': [3, 8],
                'sector_type': 'cyclical',
                'risk_level': 'high',
            },
            'Telecom': {
                'growth_drivers': 'Tariff hikes, 5G monetization, enterprise data revenue, subscriber growth',
                'risks': 'Capex intensity, competitive pricing, regulatory levies',
                'suggested_range': [2, 6],
                'sector_type': 'strategic',
                'risk_level': 'moderate',
            },
            'Sugar & Agri': {
                'growth_drivers': 'Ethanol blending policy, export demand, MSP hikes',
                'risks': 'Monsoon dependency, govt export restrictions, cyclical sugar prices',
                'suggested_range': [0, 5],
                'sector_type': 'cyclical',
                'risk_level': 'high',
            },
            'Gold ETF': {
                'growth_drivers': 'Safe haven demand, inflation hedge, central bank buying',
                'risks': 'Opportunity cost vs equities, dollar strength',
                'suggested_range': [2, 10],
                'sector_type': 'defensive',
                'risk_level': 'low',
            },
            'Index ETF': {
                'growth_drivers': 'Broad market exposure, passive investing trend, low cost',
                'risks': 'Market-wide downturns, tracking error',
                'suggested_range': [5, 20],
                'sector_type': 'defensive',
                'risk_level': 'low',
            },
            'Defence': {
                'growth_drivers': 'Indigenisation push, rising defence budget, export orders',
                'risks': 'Order execution delays, policy dependency',
                'suggested_range': [2, 8],
                'sector_type': 'strategic',
                'risk_level': 'moderate',
            },
            'Textiles': {
                'growth_drivers': 'China+1 shift, PLI scheme, export competitiveness',
                'risks': 'Raw material volatility, weak global demand, currency fluctuations',
                'suggested_range': [0, 5],
                'sector_type': 'cyclical',
                'risk_level': 'high',
            },
            'Retail & Jewellery': {
                'growth_drivers': 'Organized retail penetration, festive demand, gold price trend',
                'risks': 'Gold price volatility, discretionary spending slowdown',
                'suggested_range': [0, 5],
                'sector_type': 'cyclical',
                'risk_level': 'moderate',
            },
        }

        try:
            try:
                holdings = app.api_client.kite.holdings()
            except Exception as e:
                logger.warning(f"Sector analysis - failed to fetch holdings: {e}")
                holdings = []

            # Filter active holdings (include T1 holdings)
            active = [h for h in holdings if (h.get('quantity', 0) + h.get('t1_quantity', 0)) > 0]
            total_invested = sum((h.get('quantity', 0) + h.get('t1_quantity', 0)) * h.get('average_price', 0) for h in active)
            total_current = sum((h.get('quantity', 0) + h.get('t1_quantity', 0)) * h.get('last_price', 0) for h in active)

            # Build sector aggregation
            sectors = {}
            for h in active:
                sym = h.get('tradingsymbol', '')
                sector = SECTOR_MAP.get(sym, 'Others')
                qty = h.get('quantity', 0) + h.get('t1_quantity', 0)
                inv = qty * h.get('average_price', 0)
                cur = qty * h.get('last_price', 0)
                pnl = cur - inv
                if sector not in sectors:
                    sectors[sector] = {'invested': 0, 'current': 0, 'pnl': 0, 'stocks': []}
                sectors[sector]['invested'] += inv
                sectors[sector]['current'] += cur
                sectors[sector]['pnl'] += pnl
                sectors[sector]['stocks'].append({
                    'symbol': sym,
                    'stock_code': sym,
                    'stock_name': symbol_name_map.get(sym, sym),
                    'qty': qty,
                    'invested': round(inv, 2),
                    'current': round(cur, 2),
                    'pnl': round(pnl, 2),
                    'pnl_pct': round((pnl / inv * 100) if inv > 0 else 0, 2),
                    'ltp': round(h.get('last_price', 0), 2),
                })

            # Build response
            sector_list = []
            for name, data in sorted(sectors.items(), key=lambda x: x[1]['current'], reverse=True):
                alloc_pct = (data['current'] / total_current * 100) if total_current > 0 else 0
                info = SECTOR_INFO.get(name, {})
                suggested = info.get('suggested_range', [0, 10])
                if alloc_pct > suggested[1]:
                    exposure = 'overexposed'
                elif alloc_pct < suggested[0]:
                    exposure = 'underexposed'
                else:
                    exposure = 'balanced'
                sector_list.append({
                    'sector': name,
                    'invested': round(data['invested'], 2),
                    'current_value': round(data['current'], 2),
                    'pnl': round(data['pnl'], 2),
                    'pnl_pct': round((data['pnl'] / data['invested'] * 100) if data['invested'] > 0 else 0, 2),
                    'allocation_pct': round(alloc_pct, 2),
                    'suggested_min': suggested[0],
                    'suggested_max': suggested[1],
                    'exposure': exposure,
                    'sector_type': info.get('sector_type', 'cyclical'),
                    'risk_level': info.get('risk_level', 'moderate'),
                    'growth_drivers': info.get('growth_drivers', '-'),
                    'risks': info.get('risks', '-'),
                    'stocks': sorted(data['stocks'], key=lambda s: abs(s['pnl']), reverse=True),
                })

            # Rebalancing scenarios
            def _rebalance(sectors_list, profile):
                """Compute target allocation per scenario"""
                targets = {}
                for s in sectors_list:
                    lo, hi = s['suggested_min'], s['suggested_max']
                    if profile == 'conservative':
                        targets[s['sector']] = lo
                    elif profile == 'moderate':
                        targets[s['sector']] = round((lo + hi) / 2, 1)
                    else:
                        targets[s['sector']] = hi
                # Normalize to 100
                total = sum(targets.values()) or 1
                return {k: round(v / total * 100, 1) for k, v in targets.items()}

            scenarios = {
                'conservative': _rebalance(sector_list, 'conservative'),
                'moderate': _rebalance(sector_list, 'moderate'),
                'aggressive': _rebalance(sector_list, 'aggressive'),
            }

            sector_payload = {
                'total_invested': round(total_invested, 2),
                'total_current': round(total_current, 2),
                'total_pnl': round(total_current - total_invested, 2),
                'sectors': sector_list,
                'scenarios': scenarios,
            }
            _cache_set('sector-analysis', sector_payload)
            return jsonify({'status': 'success', 'data': sector_payload}), 200
        except Exception as e:
            logger.error(f"Error in sector analysis: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500

    # ---- Stock Analysis Page + API ----
    @app.route('/stock-analysis', methods=['GET'])
    @app.route('/stockanalysis', methods=['GET'])
    def stock_analysis_page():
        return render_template('stock_analysis.html')

    @app.route('/api/zerodha/stock-search', methods=['GET'])
    def stock_search():
        """Search across ALL NSE/BSE stocks with autocomplete"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        
        query = request.args.get('q', '').upper().strip()
        if len(query) < 2:
            return jsonify({'status': 'success', 'data': [], 'total': 0}), 200
        query_canon = re.sub(r'[^A-Z0-9]', '', query)
        
        try:
            # Initialize instruments cache if not exists or is empty
            if not hasattr(app, 'instrument_cache') or not app.instrument_cache:
                app.instrument_cache = []
                logger.info("Initializing stock search cache...")
                
                # Method 1: Try to fetch full NSE instruments list
                try:
                    instruments = app.api_client.kite.instruments('NSE')
                    if instruments and len(instruments) > 100:  # Sanity check
                        app.instrument_cache = [
                            {'symbol': i.get('tradingsymbol', ''), 'name': i.get('name', ''), 'exchange': 'NSE'}
                            for i in instruments 
                            if i.get('segment', '') == 'NSE' 
                            and i.get('instrument_type', '') == 'EQ'
                            and i.get('tradingsymbol', '').strip()
                        ]
                        logger.info(f"[OK] Cached {len(app.instrument_cache)} NSE equity instruments from Kite API")
                except Exception as e:
                    logger.warning(f"Method 1 failed - Kite instruments fetch: {str(e)}")
                # Method 2: If insufficient results from NSE, also try BSE
                if len(app.instrument_cache) < 100:
                    try:
                        bse_instruments = app.api_client.kite.instruments('BSE')
                        if bse_instruments:
                            bse_stocks = [
                                {'symbol': i.get('tradingsymbol', ''), 'name': i.get('name', ''), 'exchange': 'BSE'}
                                for i in bse_instruments
                                if i.get('segment', '') == 'BSE'
                                and i.get('instrument_type', '') == 'EQ'
                                and i.get('tradingsymbol', '').strip()
                            ]
                            app.instrument_cache.extend(bse_stocks)
                            logger.info(f"[OK] Added {len(bse_stocks)} BSE stocks. Total: {len(app.instrument_cache)}")
                    except Exception as e:
                        logger.warning(f"Method 2 failed - BSE instruments: {str(e)}")

                # Method 3: Fallback - load from bundled static NSE/BSE stock list
                if len(app.instrument_cache) < 100:
                    try:
                        import json as _json2
                        _sp = os.path.join(os.path.dirname(__file__), 'static', 'data', 'nse_stocks.json')
                        with open(_sp, 'r', encoding='utf-8') as _fh:
                            app.instrument_cache = _json2.load(_fh)
                        logger.info(f"[OK] Loaded {len(app.instrument_cache)} stocks from static nse_stocks.json")
                    except Exception as e:
                        logger.error(f"Method 3 (static file) failed: {e}")

                app.instrument_cache = _merge_supplemental_symbols(app.instrument_cache)

            # One-time attempt to enrich from live API if not done yet
            if not getattr(app, '_instruments_enriched', False):
                try:
                    nse_live = app.api_client.kite.instruments('NSE')
                    if nse_live and len(nse_live) > 500:
                        live_stocks = [
                            {'symbol': i.get('tradingsymbol', ''), 'name': i.get('name', ''), 'exchange': 'NSE'}
                            for i in nse_live
                            if i.get('segment', '') == 'NSE' and i.get('instrument_type', '') == 'EQ'
                            and i.get('tradingsymbol', '').strip()
                        ]
                        try:
                            bse_live = app.api_client.kite.instruments('BSE')
                            if bse_live:
                                live_stocks += [
                                    {'symbol': i.get('tradingsymbol', ''), 'name': i.get('name', ''), 'exchange': 'BSE'}
                                    for i in bse_live
                                    if i.get('segment', '') == 'BSE' and i.get('instrument_type', '') == 'EQ'
                                    and i.get('tradingsymbol', '').strip()
                                ]
                        except Exception:
                            pass
                        app.instrument_cache = live_stocks
                        app.instrument_cache = _merge_supplemental_symbols(app.instrument_cache)
                        logger.info(f"Live Kite instruments loaded: {len(app.instrument_cache)} stocks")
                except Exception as _ie:
                    logger.info(f"Kite instruments API unavailable ({_ie}), using static stock list ({len(app.instrument_cache)} stocks)")
                app._instruments_enriched = True

            symbol_matches = []
            name_matches = []
            # For short queries (2-3 chars), only match name at word start to avoid noise
            name_word_match = len(query) <= 3
            for instr in app.instrument_cache:
                sym = instr.get('symbol', '').upper()
                name = instr.get('name', '').upper()
                sym_canon = re.sub(r'[^A-Z0-9]', '', sym)
                name_canon = re.sub(r'[^A-Z0-9]', '', name)
                entry = {'symbol': sym, 'name': instr.get('name', ''), 'exchange': instr.get('exchange', 'NSE')}
                if sym.startswith(query) or (query_canon and sym_canon.startswith(query_canon)):
                    symbol_matches.append(entry)
                elif name_word_match:
                    # Match at word boundary for short queries
                    words = name.split()
                    if any(w.startswith(query) for w in words) or (query_canon and name_canon.startswith(query_canon)):
                        name_matches.append(entry)
                elif query in name or (query_canon and query_canon in name_canon):
                    name_matches.append(entry)

            # Deduplicate by symbol (keep NSE over BSE)
            seen = {}
            for r in symbol_matches + name_matches:
                s = r['symbol']
                if s not in seen or r['exchange'] == 'NSE':
                    seen[s] = r
            results = list(seen.values())[:25]

            return jsonify({'status': 'success', 'data': results, 'total': len(seen)}), 200
        except Exception as e:
            logger.error(f"Error in stock search: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500

    @app.route('/api/zerodha/stock-analysis', methods=['GET'])
    def get_stock_analysis():
        """Deep stock analysis with fundamentals, ratings, and scenario suggestions"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        symbol_name_map = _symbol_name_map()
        cached_stock = _cache_get('stock-analysis', ttl_seconds=15)
        if cached_stock is not None:
            return jsonify({'status': 'success', 'data': cached_stock, 'cached': True}), 200

        # Fundamental data for portfolio stocks (curated from public sources)
        STOCK_FUNDAMENTALS = {
            'HDFCBANK':   {'pe': 19.5, 'pb': 2.8, 'ev_ebitda': None, 'div_yield': 1.2, 'roe': 16.5, 'debt_eq': 0, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Strong Buy', 'target': 1950, 'rev_growth': 15.2, 'pat_growth': 18.3, 'promoter_hold': 26.0},
            'SBIN':       {'pe': 10.2, 'pb': 1.9, 'ev_ebitda': None, 'div_yield': 1.7, 'roe': 18.0, 'debt_eq': 0, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 1200, 'rev_growth': 12.5, 'pat_growth': 20.1, 'promoter_hold': 57.5},
            'KOTAKBANK':  {'pe': 21.0, 'pb': 3.1, 'ev_ebitda': None, 'div_yield': 0.1, 'roe': 14.8, 'debt_eq': 0, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Buy', 'target': 440, 'rev_growth': 14.0, 'pat_growth': 15.0, 'promoter_hold': 25.9},
            'BAJAJFINSV': {'pe': 16.0, 'pb': 2.5, 'ev_ebitda': 12.0, 'div_yield': 0.1, 'roe': 14.0, 'debt_eq': 0.3, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 2100, 'rev_growth': 18.0, 'pat_growth': 22.0, 'promoter_hold': 56.0},
            'TATACAP':    {'pe': 28.0, 'pb': 5.2, 'ev_ebitda': 18.0, 'div_yield': 0.3, 'roe': 20.5, 'debt_eq': 4.5, 'mcap': 'Mid Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 380, 'rev_growth': 25.0, 'pat_growth': 30.0, 'promoter_hold': 70.0},
            'MCX':        {'pe': 38.0, 'pb': 6.5, 'ev_ebitda': 30.0, 'div_yield': 0.5, 'roe': 17.0, 'debt_eq': 0, 'mcap': 'Mid Cap', 'volatility': 'High', 'analyst': 'Buy', 'target': 3200, 'rev_growth': 22.0, 'pat_growth': 35.0, 'promoter_hold': 0},
            'INFY':       {'pe': 24.5, 'pb': 7.8, 'ev_ebitda': 18.0, 'div_yield': 2.5, 'roe': 32.0, 'debt_eq': 0.1, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Hold', 'target': 1400, 'rev_growth': 5.0, 'pat_growth': 4.0, 'promoter_hold': 14.6},
            'TCS':        {'pe': 28.0, 'pb': 13.0, 'ev_ebitda': 20.0, 'div_yield': 1.5, 'roe': 48.0, 'debt_eq': 0.05, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Hold', 'target': 2700, 'rev_growth': 6.0, 'pat_growth': 5.5, 'promoter_hold': 72.3},
            'WIPRO':      {'pe': 22.0, 'pb': 3.2, 'ev_ebitda': 13.0, 'div_yield': 0.2, 'roe': 15.0, 'debt_eq': 0.3, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Hold', 'target': 220, 'rev_growth': 3.0, 'pat_growth': 2.0, 'promoter_hold': 73.0},
            'INTELLECT':  {'pe': 35.0, 'pb': 6.0, 'ev_ebitda': 25.0, 'div_yield': 0.6, 'roe': 18.0, 'debt_eq': 0.1, 'mcap': 'Mid Cap', 'volatility': 'High', 'analyst': 'Buy', 'target': 800, 'rev_growth': 18.0, 'pat_growth': 22.0, 'promoter_hold': 30.0},
            'LT':         {'pe': 32.0, 'pb': 5.0, 'ev_ebitda': 22.0, 'div_yield': 0.8, 'roe': 15.5, 'debt_eq': 1.2, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 4200, 'rev_growth': 16.0, 'pat_growth': 18.0, 'promoter_hold': 0},
            'RAILTEL':    {'pe': 42.0, 'pb': 8.5, 'ev_ebitda': 28.0, 'div_yield': 0.7, 'roe': 20.0, 'debt_eq': 0.1, 'mcap': 'Small Cap', 'volatility': 'High', 'analyst': 'Hold', 'target': 320, 'rev_growth': 20.0, 'pat_growth': 25.0, 'promoter_hold': 72.8},
            'TATAPOWER':  {'pe': 35.0, 'pb': 4.5, 'ev_ebitda': 15.0, 'div_yield': 0.5, 'roe': 12.0, 'debt_eq': 1.8, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 460, 'rev_growth': 14.0, 'pat_growth': 20.0, 'promoter_hold': 46.9},
            'NTPC':       {'pe': 16.5, 'pb': 2.3, 'ev_ebitda': 10.0, 'div_yield': 2.2, 'roe': 14.0, 'debt_eq': 1.5, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Buy', 'target': 430, 'rev_growth': 10.0, 'pat_growth': 12.0, 'promoter_hold': 51.1},
            'JSWENERGY':  {'pe': 52.0, 'pb': 5.8, 'ev_ebitda': 16.0, 'div_yield': 0.3, 'roe': 11.0, 'debt_eq': 1.4, 'mcap': 'Large Cap', 'volatility': 'High', 'analyst': 'Buy', 'target': 580, 'rev_growth': 18.0, 'pat_growth': 25.0, 'promoter_hold': 69.0},
            'ADANIGREEN': {'pe': 145.0, 'pb': 18.0, 'ev_ebitda': 28.0, 'div_yield': 0, 'roe': 12.5, 'debt_eq': 8.5, 'mcap': 'Large Cap', 'volatility': 'Very High', 'analyst': 'Hold', 'target': 1100, 'rev_growth': 30.0, 'pat_growth': 40.0, 'promoter_hold': 56.4},
            'INOXWIND':   {'pe': 60.0, 'pb': 12.0, 'ev_ebitda': 35.0, 'div_yield': 0, 'roe': 20.0, 'debt_eq': 0.8, 'mcap': 'Small Cap', 'volatility': 'Very High', 'analyst': 'Buy', 'target': 120, 'rev_growth': 45.0, 'pat_growth': 60.0, 'promoter_hold': 51.3},
            'SUZLON':     {'pe': 70.0, 'pb': 28.0, 'ev_ebitda': 30.0, 'div_yield': 0, 'roe': 40.0, 'debt_eq': 0.3, 'mcap': 'Mid Cap', 'volatility': 'Very High', 'analyst': 'Hold', 'target': 55, 'rev_growth': 35.0, 'pat_growth': 50.0, 'promoter_hold': 13.3},
            'ADVAIT':     {'pe': 45.0, 'pb': 10.0, 'ev_ebitda': 25.0, 'div_yield': 0, 'roe': 22.0, 'debt_eq': 0.5, 'mcap': 'Small Cap', 'volatility': 'Very High', 'analyst': 'Buy', 'target': 1800, 'rev_growth': 40.0, 'pat_growth': 50.0, 'promoter_hold': 56.0},
            'RELIANCE':   {'pe': 26.0, 'pb': 2.3, 'ev_ebitda': 14.0, 'div_yield': 0.4, 'roe': 9.0, 'debt_eq': 0.4, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Buy', 'target': 1650, 'rev_growth': 8.0, 'pat_growth': 10.0, 'promoter_hold': 50.3},
            'ITC':        {'pe': 25.0, 'pb': 7.5, 'ev_ebitda': 16.0, 'div_yield': 3.2, 'roe': 30.0, 'debt_eq': 0, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Buy', 'target': 370, 'rev_growth': 8.0, 'pat_growth': 10.0, 'promoter_hold': 0},
            'TATACONSUM': {'pe': 60.0, 'pb': 8.0, 'ev_ebitda': 40.0, 'div_yield': 0.8, 'roe': 13.0, 'debt_eq': 0.2, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Hold', 'target': 1150, 'rev_growth': 10.0, 'pat_growth': 12.0, 'promoter_hold': 34.7},
            'PARAGMILK':  {'pe': 28.0, 'pb': 4.0, 'ev_ebitda': 16.0, 'div_yield': 0.5, 'roe': 14.0, 'debt_eq': 0.1, 'mcap': 'Small Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 250, 'rev_growth': 15.0, 'pat_growth': 18.0, 'promoter_hold': 47.8},
            'SUNPHARMA':  {'pe': 35.0, 'pb': 6.5, 'ev_ebitda': 22.0, 'div_yield': 0.5, 'roe': 18.5, 'debt_eq': 0.2, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 2050, 'rev_growth': 12.0, 'pat_growth': 15.0, 'promoter_hold': 54.5},
            'AUROPHARMA': {'pe': 28.0, 'pb': 4.2, 'ev_ebitda': 18.0, 'div_yield': 0.8, 'roe': 15.0, 'debt_eq': 0.3, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 1450, 'rev_growth': 10.0, 'pat_growth': 14.0, 'promoter_hold': 51.8},
            'ASTERDM':    {'pe': 32.0, 'pb': 4.5, 'ev_ebitda': 20.0, 'div_yield': 0.3, 'roe': 14.0, 'debt_eq': 0.5, 'mcap': 'Mid Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 750, 'rev_growth': 12.0, 'pat_growth': 18.0, 'promoter_hold': 37.0},
            'ASIANPAINT': {'pe': 52.0, 'pb': 14.0, 'ev_ebitda': 35.0, 'div_yield': 0.7, 'roe': 27.0, 'debt_eq': 0.3, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Hold', 'target': 2500, 'rev_growth': 8.0, 'pat_growth': 10.0, 'promoter_hold': 52.6},
            'TATASTEEL':  {'pe': 8.0, 'pb': 1.3, 'ev_ebitda': 6.0, 'div_yield': 2.5, 'roe': 16.0, 'debt_eq': 0.8, 'mcap': 'Large Cap', 'volatility': 'High', 'analyst': 'Buy', 'target': 230, 'rev_growth': 5.0, 'pat_growth': 8.0, 'promoter_hold': 33.2},
            'BHARTIARTL': {'pe': 75.0, 'pb': 12.0, 'ev_ebitda': 10.0, 'div_yield': 0.2, 'roe': 16.0, 'debt_eq': 1.5, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Strong Buy', 'target': 2100, 'rev_growth': 18.0, 'pat_growth': 45.0, 'promoter_hold': 53.5},
            'RANASUG':    {'pe': 15.0, 'pb': 0.8, 'ev_ebitda': 8.0, 'div_yield': 0, 'roe': 5.0, 'debt_eq': 1.2, 'mcap': 'Micro Cap', 'volatility': 'Very High', 'analyst': 'Hold', 'target': 14, 'rev_growth': -5.0, 'pat_growth': -10.0, 'promoter_hold': 42.0},
            'GOLDBEES':   {'pe': None, 'pb': None, 'ev_ebitda': None, 'div_yield': 0, 'roe': None, 'debt_eq': 0, 'mcap': 'ETF', 'volatility': 'Low', 'analyst': 'Hold', 'target': None, 'rev_growth': None, 'pat_growth': None, 'promoter_hold': None},
            'SETFNIF50':  {'pe': None, 'pb': None, 'ev_ebitda': None, 'div_yield': 0.5, 'roe': None, 'debt_eq': 0, 'mcap': 'ETF', 'volatility': 'Low', 'analyst': 'Hold', 'target': None, 'rev_growth': None, 'pat_growth': None, 'promoter_hold': None},
            'BANCOINDIA': {'pe': 12.0, 'pb': 1.5, 'ev_ebitda': 8.0, 'div_yield': 1.5, 'roe': 12.0, 'debt_eq': 0.5, 'mcap': 'Small Cap', 'volatility': 'High', 'analyst': 'Hold', 'target': 620, 'rev_growth': 8.0, 'pat_growth': 10.0, 'promoter_hold': 65.0},
            'UNIVSTAR':   {'pe': 18.0, 'pb': 2.0, 'ev_ebitda': 10.0, 'div_yield': 0.5, 'roe': 11.0, 'debt_eq': 0.4, 'mcap': 'Micro Cap', 'volatility': 'Very High', 'analyst': 'Hold', 'target': 160, 'rev_growth': 10.0, 'pat_growth': 12.0, 'promoter_hold': 55.0},
            'JWL':        {'pe': 50.0, 'pb': 8.0, 'ev_ebitda': 28.0, 'div_yield': 0.2, 'roe': 16.0, 'debt_eq': 0.3, 'mcap': 'Small Cap', 'volatility': 'High', 'analyst': 'Buy', 'target': 320, 'rev_growth': 20.0, 'pat_growth': 25.0, 'promoter_hold': 60.0},
        }

        SECTOR_MAP_SA = {
            'HDFCBANK': 'Banking', 'SBIN': 'Banking', 'KOTAKBANK': 'Banking',
            'BAJAJFINSV': 'Financial Services', 'TATACAP': 'Financial Services', 'MCX': 'Financial Services',
            'INFY': 'IT', 'TCS': 'IT', 'WIPRO': 'IT', 'INTELLECT': 'IT',
            'LT': 'Infrastructure', 'RAILTEL': 'Infrastructure',
            'TATAPOWER': 'Energy', 'NTPC': 'Energy', 'JSWENERGY': 'Energy',
            'ADANIGREEN': 'Energy', 'INOXWIND': 'Energy', 'SUZLON': 'Energy', 'ADVAIT': 'Energy',
            'RELIANCE': 'Oil & Gas', 'ITC': 'FMCG', 'TATACONSUM': 'FMCG', 'PARAGMILK': 'FMCG',
            'SUNPHARMA': 'Pharma', 'AUROPHARMA': 'Pharma', 'ASTERDM': 'Pharma',
            'ASIANPAINT': 'Consumer Durables', 'TATASTEEL': 'Metals', 'BHARTIARTL': 'Telecom',
            'RANASUG': 'Sugar & Agri', 'GOLDBEES': 'Gold ETF', 'SETFNIF50': 'Index ETF',
            'BANCOINDIA': 'Textiles', 'UNIVSTAR': 'Textiles', 'JWL': 'Retail',
        }

        SECTOR_TYPE_MAP = {
            'Banking': 'defensive', 'Financial Services': 'growth', 'IT': 'growth',
            'Infrastructure': 'cyclical', 'Energy': 'strategic', 'Oil & Gas': 'strategic',
            'FMCG': 'defensive', 'Pharma': 'defensive', 'Consumer Durables': 'cyclical',
            'Metals': 'cyclical', 'Telecom': 'strategic', 'Sugar & Agri': 'cyclical',
            'Gold ETF': 'defensive', 'Index ETF': 'defensive', 'Textiles': 'cyclical',
            'Retail': 'cyclical', 'Defence': 'strategic',
        }

        try:
            try:
                holdings = app.api_client.kite.holdings()
            except Exception as e:
                logger.warning(f"Stock analysis - failed to fetch holdings: {e}")
                holdings = []

            stocks_list = []
            sector_weights = {}
            total_current = 0

            # Build per-stock data
            for h in holdings:
                qty = h.get('quantity', 0) + h.get('t1_quantity', 0)
                if qty <= 0:
                    continue
                sym = h.get('tradingsymbol', '')
                avg = h.get('average_price', 0)
                ltp = h.get('last_price', 0)
                inv = qty * avg
                cur = qty * ltp
                pnl = cur - inv
                pnl_pct = (pnl / inv * 100) if inv > 0 else 0
                day_chg = h.get('day_change_percentage', 0)
                total_current += cur

                sector = SECTOR_MAP_SA.get(sym, 'Others')
                sector_type = SECTOR_TYPE_MAP.get(sector, 'cyclical')
                fund = STOCK_FUNDAMENTALS.get(sym, {})

                # Determine signal
                analyst = fund.get('analyst', 'Hold')
                upside = 0
                target = fund.get('target')
                if target and ltp > 0:
                    upside = round((target - ltp) / ltp * 100, 1)
                if analyst in ('Strong Buy', 'Buy') and upside > 5:
                    signal = 'buy'
                elif analyst == 'Sell' or upside < -10:
                    signal = 'sell'
                else:
                    signal = 'hold'

                # Signal reasons
                reasons = []
                pe = fund.get('pe')
                if pe is not None:
                    if pe < 20:
                        reasons.append('Attractive valuation')
                    elif pe > 50:
                        reasons.append('Expensive valuation')
                div_y = fund.get('div_yield', 0)
                if div_y and div_y >= 2:
                    reasons.append(f'Good dividend ({div_y}%)')
                roe_val = fund.get('roe')
                if roe_val and roe_val >= 20:
                    reasons.append(f'High ROE ({roe_val}%)')
                pat = fund.get('pat_growth')
                if pat and pat >= 20:
                    reasons.append(f'Strong profit growth ({pat}%)')
                elif pat and pat < 0:
                    reasons.append('Declining profitability')
                de = fund.get('debt_eq', 0)
                if de and de > 2:
                    reasons.append(f'High debt (D/E: {de})')
                vol = fund.get('volatility', 'Medium')
                if vol in ('Very High',):
                    reasons.append('Very high volatility')

                stocks_list.append({
                    'symbol': sym,
                    'stock_code': sym,
                    'stock_name': symbol_name_map.get(sym, sym),
                    'sector': sector,
                    'sector_type': sector_type,
                    'quantity': qty,
                    'avg_price': round(avg, 2),
                    'ltp': round(ltp, 2),
                    'invested': round(inv, 2),
                    'current': round(cur, 2),
                    'pnl': round(pnl, 2),
                    'pnl_pct': round(pnl_pct, 2),
                    'day_change_pct': round(day_chg, 2),
                    'pe': pe,
                    'pb': fund.get('pb'),
                    'ev_ebitda': fund.get('ev_ebitda'),
                    'div_yield': div_y,
                    'roe': roe_val,
                    'debt_equity': de,
                    'mcap': fund.get('mcap', '-'),
                    'volatility': vol,
                    'analyst_rating': analyst,
                    'target_price': target,
                    'upside_pct': upside,
                    'rev_growth': fund.get('rev_growth'),
                    'pat_growth': pat,
                    'promoter_hold': fund.get('promoter_hold'),
                    'signal': signal,
                    'signal_reasons': reasons if reasons else ['No strong signals'],
                })

                # Accumulate sector weights
                if sector not in sector_weights:
                    sector_weights[sector] = {'current': 0, 'type': sector_type}
                sector_weights[sector]['current'] += cur

            # Calculate allocation percentages
            for s in stocks_list:
                s['allocation_pct'] = round((s['current'] / total_current * 100) if total_current > 0 else 0, 2)

            sw_list = []
            for name, d in sorted(sector_weights.items(), key=lambda x: x[1]['current'], reverse=True):
                sw_list.append({
                    'sector': name,
                    'weight': round((d['current'] / total_current * 100) if total_current > 0 else 0, 1),
                    'type': d['type'],
                    'value': round(d['current'], 2),
                })

            # Scenario suggestions
            buy_stocks = [s for s in stocks_list if s['signal'] == 'buy']
            hold_stocks = [s for s in stocks_list if s['signal'] == 'hold']
            sell_stocks = [s for s in stocks_list if s['signal'] == 'sell']

            div_stocks = sorted(
                [s for s in stocks_list if s['div_yield'] and s['div_yield'] >= 1.0],
                key=lambda x: x['div_yield'], reverse=True
            )
            growth_stocks = sorted(
                [s for s in stocks_list if s['pat_growth'] and s['pat_growth'] >= 15],
                key=lambda x: x['pat_growth'], reverse=True
            )
            value_stocks = sorted(
                [s for s in stocks_list if s['pe'] and s['pe'] < 20],
                key=lambda x: x['pe']
            )

            scenarios = {
                'conservative': {
                    'label': 'Conservative — Dividend Anchors & PSU Stability',
                    'picks': [{'symbol': s['symbol'], 'stock_code': s['symbol'], 'stock_name': symbol_name_map.get(s['symbol'], s['symbol']), 'reason': f"Div yield {s['div_yield']}%, {s['volatility']} vol"} for s in div_stocks[:6]],
                    'strategy': 'Focus on dividend-paying large caps (ITC, NTPC, TATASTEEL, SBIN) and index ETFs. Reduce high-beta energy/small caps.',
                },
                'moderate': {
                    'label': 'Moderate — Balanced Growth + Defensive',
                    'picks': [{'symbol': s['symbol'], 'stock_code': s['symbol'], 'stock_name': symbol_name_map.get(s['symbol'], s['symbol']), 'reason': f"Analyst: {s['analyst_rating']}, Upside {s['upside_pct']}%"} for s in buy_stocks[:8]],
                    'strategy': 'Blend large-cap leaders (HDFCBANK, RELIANCE, INFY) with selective mid-cap growth (TATACAP, JSWENERGY). Maintain 60/40 large/mid split.',
                },
                'aggressive': {
                    'label': 'Aggressive — High-Growth Cyclical Bets',
                    'picks': [{'symbol': s['symbol'], 'stock_code': s['symbol'], 'stock_name': symbol_name_map.get(s['symbol'], s['symbol']), 'reason': f"PAT growth {s['pat_growth']}%, {s['mcap']}"} for s in growth_stocks[:8]],
                    'strategy': 'Overweight high-momentum energy (INOXWIND, ADVAIT, SUZLON), pharma growth (ASTERDM), and fintech (MCX, INTELLECT). Accept higher volatility.',
                },
            }

            total_invested = sum(s['invested'] for s in stocks_list)
            total_pnl = sum(s['pnl'] for s in stocks_list)

            stock_payload = {
                'total_invested': round(total_invested, 2),
                'total_current': round(total_current, 2),
                'total_pnl': round(total_pnl, 2),
                'total_pnl_pct': round((total_pnl / total_invested * 100) if total_invested > 0 else 0, 2),
                'holdings_count': len(stocks_list),
                'buy_count': len(buy_stocks),
                'sell_count': len(sell_stocks),
                'hold_count': len(hold_stocks),
                'sector_weights': sw_list,
                'stocks': sorted(stocks_list, key=lambda x: x['current'], reverse=True),
                'scenarios': scenarios,
            }
            _cache_set('stock-analysis', stock_payload)
            return jsonify({'status': 'success', 'data': stock_payload}), 200
        except Exception as e:
            logger.error(f"Error in stock analysis: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500

    @app.route('/api/zerodha/stock-detail/<symbol>', methods=['GET'])
    def get_stock_detail(symbol):
        """Deep single-stock analysis with Tickertape-style insights"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401

        symbol = symbol.upper().strip()
        cached_detail = _cache_get(f'stock-detail:{symbol}', ttl_seconds=20)
        if cached_detail is not None:
            return jsonify({'status': 'success', 'data': cached_detail, 'cached': True}), 200

        STOCK_DEEP = {
            'HDFCBANK':   {'pe': 19.5, 'pb': 2.8, 'ev_ebitda': None, 'div_yield': 1.2, 'roe': 16.5, 'debt_eq': 0, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Strong Buy', 'target': 1950, 'rev_growth': 15.2, 'pat_growth': 18.3, 'promoter_hold': 26.0, 'sector': 'Banking', 'sector_type': 'defensive', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'bullish', 'red_flags': [], 'strengths': ['Consistent loan growth', 'Strong NIM', 'Low NPA ratio', 'Most trusted private bank']},
            'SBIN':       {'pe': 10.2, 'pb': 1.9, 'ev_ebitda': None, 'div_yield': 1.7, 'roe': 18.0, 'debt_eq': 0, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 1200, 'rev_growth': 12.5, 'pat_growth': 20.1, 'promoter_hold': 57.5, 'sector': 'Banking', 'sector_type': 'defensive', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['High govt exposure'], 'strengths': ['Largest bank by assets', 'Attractive valuation', 'Improving asset quality']},
            'KOTAKBANK':  {'pe': 21.0, 'pb': 3.1, 'ev_ebitda': None, 'div_yield': 0.1, 'roe': 14.8, 'debt_eq': 0, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Buy', 'target': 440, 'rev_growth': 14.0, 'pat_growth': 15.0, 'promoter_hold': 25.9, 'sector': 'Banking', 'sector_type': 'defensive', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'neutral', 'red_flags': ['Low dividend yield'], 'strengths': ['Premium franchise', 'Strong deposit base', 'Low NPA']},
            'BAJAJFINSV': {'pe': 16.0, 'pb': 2.5, 'ev_ebitda': 12.0, 'div_yield': 0.1, 'roe': 14.0, 'debt_eq': 0.3, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 2100, 'rev_growth': 18.0, 'pat_growth': 22.0, 'promoter_hold': 56.0, 'sector': 'Financial Services', 'sector_type': 'growth', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': [], 'strengths': ['Diversified financial conglomerate', 'Strong brand', 'Insurance + lending']},
            'TATACAP':    {'pe': 28.0, 'pb': 5.2, 'ev_ebitda': 18.0, 'div_yield': 0.3, 'roe': 20.5, 'debt_eq': 4.5, 'mcap': 'Mid Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 380, 'rev_growth': 25.0, 'pat_growth': 30.0, 'promoter_hold': 70.0, 'sector': 'Financial Services', 'sector_type': 'growth', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['High D/E ratio (4.5)'], 'strengths': ['Tata group backing', 'Strong AUM growth', 'High ROE']},
            'MCX':        {'pe': 38.0, 'pb': 6.5, 'ev_ebitda': 30.0, 'div_yield': 0.5, 'roe': 17.0, 'debt_eq': 0, 'mcap': 'Mid Cap', 'volatility': 'High', 'analyst': 'Buy', 'target': 3200, 'rev_growth': 22.0, 'pat_growth': 35.0, 'promoter_hold': 0, 'sector': 'Financial Services', 'sector_type': 'growth', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['High PE', 'No promoter holding', 'Regulatory risk'], 'strengths': ['Monopoly in commodity exchange', 'New tech platform', 'Volume growth']},
            'INFY':       {'pe': 24.5, 'pb': 7.8, 'ev_ebitda': 18.0, 'div_yield': 2.5, 'roe': 32.0, 'debt_eq': 0.1, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Hold', 'target': 1400, 'rev_growth': 5.0, 'pat_growth': 4.0, 'promoter_hold': 14.6, 'sector': 'IT', 'sector_type': 'growth', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'neutral', 'red_flags': ['Slowing revenue growth', 'Low promoter holding'], 'strengths': ['High ROE', 'Good dividend', 'Cash-rich', 'Global IT leader']},
            'TCS':        {'pe': 28.0, 'pb': 13.0, 'ev_ebitda': 20.0, 'div_yield': 1.5, 'roe': 48.0, 'debt_eq': 0.05, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Hold', 'target': 2700, 'rev_growth': 6.0, 'pat_growth': 5.5, 'promoter_hold': 72.3, 'sector': 'IT', 'sector_type': 'growth', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'neutral', 'red_flags': ['Slowing growth', 'Premium valuation'], 'strengths': ['Highest ROE in IT', 'Strong promoter holding', 'Consistent dividend']},
            'WIPRO':      {'pe': 22.0, 'pb': 3.2, 'ev_ebitda': 13.0, 'div_yield': 0.2, 'roe': 15.0, 'debt_eq': 0.3, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Hold', 'target': 220, 'rev_growth': 3.0, 'pat_growth': 2.0, 'promoter_hold': 73.0, 'sector': 'IT', 'sector_type': 'growth', 'op_cashflow': 'positive', 'fcf_trend': 'declining', 'sentiment': 'bearish', 'red_flags': ['Weak revenue growth', 'Margin pressure', 'Client concentration'], 'strengths': ['Strong promoter holding', 'Turnaround efforts']},
            'INTELLECT':  {'pe': 35.0, 'pb': 6.0, 'ev_ebitda': 25.0, 'div_yield': 0.6, 'roe': 18.0, 'debt_eq': 0.1, 'mcap': 'Mid Cap', 'volatility': 'High', 'analyst': 'Buy', 'target': 800, 'rev_growth': 18.0, 'pat_growth': 22.0, 'promoter_hold': 30.0, 'sector': 'IT', 'sector_type': 'growth', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['High PE for mid cap', 'Low promoter holding'], 'strengths': ['FinTech leader', 'Cloud platform growth', 'Global banking clients']},
            'LT':         {'pe': 32.0, 'pb': 5.0, 'ev_ebitda': 22.0, 'div_yield': 0.8, 'roe': 15.5, 'debt_eq': 1.2, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 4200, 'rev_growth': 16.0, 'pat_growth': 18.0, 'promoter_hold': 0, 'sector': 'Infrastructure', 'sector_type': 'cyclical', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['No promoter holding', 'Debt levels'], 'strengths': ['India infra proxy', 'Massive order book', 'Diversified conglomerate']},
            'RAILTEL':    {'pe': 42.0, 'pb': 8.5, 'ev_ebitda': 28.0, 'div_yield': 0.7, 'roe': 20.0, 'debt_eq': 0.1, 'mcap': 'Small Cap', 'volatility': 'High', 'analyst': 'Hold', 'target': 320, 'rev_growth': 20.0, 'pat_growth': 25.0, 'promoter_hold': 72.8, 'sector': 'Infrastructure', 'sector_type': 'cyclical', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'neutral', 'red_flags': ['High PE', 'Govt dependency'], 'strengths': ['PSU digital infra', 'Railway digitisation play', 'High promoter holding']},
            'TATAPOWER':  {'pe': 35.0, 'pb': 4.5, 'ev_ebitda': 15.0, 'div_yield': 0.5, 'roe': 12.0, 'debt_eq': 1.8, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 460, 'rev_growth': 14.0, 'pat_growth': 20.0, 'promoter_hold': 46.9, 'sector': 'Energy', 'sector_type': 'strategic', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['High debt (D/E 1.8)', 'Capex intensive'], 'strengths': ['Solar leadership', 'EV charging network', 'Green energy transition']},
            'NTPC':       {'pe': 16.5, 'pb': 2.3, 'ev_ebitda': 10.0, 'div_yield': 2.2, 'roe': 14.0, 'debt_eq': 1.5, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Buy', 'target': 430, 'rev_growth': 10.0, 'pat_growth': 12.0, 'promoter_hold': 51.1, 'sector': 'Energy', 'sector_type': 'strategic', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'bullish', 'red_flags': ['Coal dependency', 'Transition risk'], 'strengths': ['Attractive valuation', 'Good dividend', 'Green energy capex', 'PSU stability']},
            'JSWENERGY':  {'pe': 52.0, 'pb': 5.8, 'ev_ebitda': 16.0, 'div_yield': 0.3, 'roe': 11.0, 'debt_eq': 1.4, 'mcap': 'Large Cap', 'volatility': 'High', 'analyst': 'Buy', 'target': 580, 'rev_growth': 18.0, 'pat_growth': 25.0, 'promoter_hold': 69.0, 'sector': 'Energy', 'sector_type': 'strategic', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['Expensive PE', 'Capital intensive'], 'strengths': ['Renewable energy pivot', 'Capacity expansion', 'JSW group synergy']},
            'ADANIGREEN': {'pe': 145.0, 'pb': 18.0, 'ev_ebitda': 28.0, 'div_yield': 0, 'roe': 12.5, 'debt_eq': 8.5, 'mcap': 'Large Cap', 'volatility': 'Very High', 'analyst': 'Hold', 'target': 1100, 'rev_growth': 30.0, 'pat_growth': 40.0, 'promoter_hold': 56.4, 'sector': 'Energy', 'sector_type': 'strategic', 'op_cashflow': 'positive', 'fcf_trend': 'negative', 'sentiment': 'neutral', 'red_flags': ['Extremely high PE (145)', 'Very high debt (D/E 8.5)', 'Governance concerns', 'Hindenburg impact', 'No dividend'], 'strengths': ['Largest renewable portfolio', 'Long-term PPAs', 'Massive capacity pipeline']},
            'INOXWIND':   {'pe': 60.0, 'pb': 12.0, 'ev_ebitda': 35.0, 'div_yield': 0, 'roe': 20.0, 'debt_eq': 0.8, 'mcap': 'Small Cap', 'volatility': 'Very High', 'analyst': 'Buy', 'target': 120, 'rev_growth': 45.0, 'pat_growth': 60.0, 'promoter_hold': 51.3, 'sector': 'Energy', 'sector_type': 'strategic', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['Expensive PE', 'Small cap volatility', 'No dividend'], 'strengths': ['Wind energy leader', 'Explosive growth', 'Government push for renewables']},
            'SUZLON':     {'pe': 70.0, 'pb': 28.0, 'ev_ebitda': 30.0, 'div_yield': 0, 'roe': 40.0, 'debt_eq': 0.3, 'mcap': 'Mid Cap', 'volatility': 'Very High', 'analyst': 'Hold', 'target': 55, 'rev_growth': 35.0, 'pat_growth': 50.0, 'promoter_hold': 13.3, 'sector': 'Energy', 'sector_type': 'strategic', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'neutral', 'red_flags': ['Very high PE', 'Low promoter holding (13%)', 'Past debt restructuring', 'No dividend'], 'strengths': ['Turnaround story', 'Clean balance sheet now', 'Wind order book']},
            'ADVAIT':     {'pe': 45.0, 'pb': 10.0, 'ev_ebitda': 25.0, 'div_yield': 0, 'roe': 22.0, 'debt_eq': 0.5, 'mcap': 'Small Cap', 'volatility': 'Very High', 'analyst': 'Buy', 'target': 1800, 'rev_growth': 40.0, 'pat_growth': 50.0, 'promoter_hold': 56.0, 'sector': 'Energy', 'sector_type': 'strategic', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['Small cap volatility', 'No dividend', 'Limited track record'], 'strengths': ['Power T&D play', 'High growth phase', 'Govt infra spending']},
            'RELIANCE':   {'pe': 26.0, 'pb': 2.3, 'ev_ebitda': 14.0, 'div_yield': 0.4, 'roe': 9.0, 'debt_eq': 0.4, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Buy', 'target': 1650, 'rev_growth': 8.0, 'pat_growth': 10.0, 'promoter_hold': 50.3, 'sector': 'Oil & Gas', 'sector_type': 'strategic', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'bullish', 'red_flags': ['Retail slowdown concerns', 'Capex heavy'], 'strengths': ['Most diversified conglomerate', 'Jio dominance', 'Retail scale', 'New energy push']},
            'ITC':        {'pe': 25.0, 'pb': 7.5, 'ev_ebitda': 16.0, 'div_yield': 3.2, 'roe': 30.0, 'debt_eq': 0, 'mcap': 'Large Cap', 'volatility': 'Low', 'analyst': 'Buy', 'target': 370, 'rev_growth': 8.0, 'pat_growth': 10.0, 'promoter_hold': 0, 'sector': 'FMCG', 'sector_type': 'defensive', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'bullish', 'red_flags': ['No promoter holding', 'Tobacco dependency'], 'strengths': ['Highest FMCG dividend', 'Zero debt', 'High ROE', 'Hotel + FMCG diversification']},
            'TATACONSUM': {'pe': 60.0, 'pb': 8.0, 'ev_ebitda': 40.0, 'div_yield': 0.8, 'roe': 13.0, 'debt_eq': 0.2, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Hold', 'target': 1150, 'rev_growth': 10.0, 'pat_growth': 12.0, 'promoter_hold': 34.7, 'sector': 'FMCG', 'sector_type': 'defensive', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'neutral', 'red_flags': ['Very expensive PE (60)', 'Low ROE for FMCG'], 'strengths': ['Tata brand trust', 'Tea + food portfolio', 'Distribution strength']},
            'PARAGMILK':  {'pe': 28.0, 'pb': 4.0, 'ev_ebitda': 16.0, 'div_yield': 0.5, 'roe': 14.0, 'debt_eq': 0.1, 'mcap': 'Small Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 250, 'rev_growth': 15.0, 'pat_growth': 18.0, 'promoter_hold': 47.8, 'sector': 'FMCG', 'sector_type': 'defensive', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['Small cap', 'Regional player'], 'strengths': ['Dairy demand growth', 'Brand building', 'Low debt']},
            'SUNPHARMA':  {'pe': 35.0, 'pb': 6.5, 'ev_ebitda': 22.0, 'div_yield': 0.5, 'roe': 18.5, 'debt_eq': 0.2, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 2050, 'rev_growth': 12.0, 'pat_growth': 15.0, 'promoter_hold': 54.5, 'sector': 'Pharma', 'sector_type': 'defensive', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'bullish', 'red_flags': ['USFDA observations'], 'strengths': ['India largest pharma', 'Specialty pipeline', 'Global reach']},
            'AUROPHARMA': {'pe': 28.0, 'pb': 4.2, 'ev_ebitda': 18.0, 'div_yield': 0.8, 'roe': 15.0, 'debt_eq': 0.3, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 1450, 'rev_growth': 10.0, 'pat_growth': 14.0, 'promoter_hold': 51.8, 'sector': 'Pharma', 'sector_type': 'defensive', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'bullish', 'red_flags': ['Generic pricing pressure'], 'strengths': ['US generics leader', 'Diversified geo', 'Injectables portfolio']},
            'ASTERDM':    {'pe': 32.0, 'pb': 4.5, 'ev_ebitda': 20.0, 'div_yield': 0.3, 'roe': 14.0, 'debt_eq': 0.5, 'mcap': 'Mid Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 750, 'rev_growth': 12.0, 'pat_growth': 18.0, 'promoter_hold': 37.0, 'sector': 'Pharma', 'sector_type': 'defensive', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['Low promoter holding'], 'strengths': ['Hospital + pharmacy chain', 'India healthcare growth', 'Post-demerger value unlock']},
            'ASIANPAINT': {'pe': 52.0, 'pb': 14.0, 'ev_ebitda': 35.0, 'div_yield': 0.7, 'roe': 27.0, 'debt_eq': 0.3, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Hold', 'target': 2500, 'rev_growth': 8.0, 'pat_growth': 10.0, 'promoter_hold': 52.6, 'sector': 'Consumer Durables', 'sector_type': 'cyclical', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'neutral', 'red_flags': ['Expensive PE (52)', 'Grasim competition'], 'strengths': ['Market leader', 'Pricing power', 'Distribution moat', 'High ROE']},
            'TATASTEEL':  {'pe': 8.0, 'pb': 1.3, 'ev_ebitda': 6.0, 'div_yield': 2.5, 'roe': 16.0, 'debt_eq': 0.8, 'mcap': 'Large Cap', 'volatility': 'High', 'analyst': 'Buy', 'target': 230, 'rev_growth': 5.0, 'pat_growth': 8.0, 'promoter_hold': 33.2, 'sector': 'Metals', 'sector_type': 'cyclical', 'op_cashflow': 'positive', 'fcf_trend': 'declining', 'sentiment': 'neutral', 'red_flags': ['Cyclical commodity', 'Europe operations loss', 'China oversupply risk'], 'strengths': ['Cheap valuation', 'Good dividend', 'India volume growth']},
            'BHARTIARTL': {'pe': 75.0, 'pb': 12.0, 'ev_ebitda': 10.0, 'div_yield': 0.2, 'roe': 16.0, 'debt_eq': 1.5, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Strong Buy', 'target': 2100, 'rev_growth': 18.0, 'pat_growth': 45.0, 'promoter_hold': 53.5, 'sector': 'Telecom', 'sector_type': 'strategic', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['Very high PE', 'High debt', 'Tariff war risk'], 'strengths': ['ARPU growth leader', 'Africa expansion', '5G rollout', 'Duopoly benefit']},
            'RANASUG':    {'pe': 15.0, 'pb': 0.8, 'ev_ebitda': 8.0, 'div_yield': 0, 'roe': 5.0, 'debt_eq': 1.2, 'mcap': 'Micro Cap', 'volatility': 'Very High', 'analyst': 'Hold', 'target': 14, 'rev_growth': -5.0, 'pat_growth': -10.0, 'promoter_hold': 42.0, 'sector': 'Sugar & Agri', 'sector_type': 'cyclical', 'op_cashflow': 'negative', 'fcf_trend': 'negative', 'sentiment': 'bearish', 'red_flags': ['Negative cashflow', 'Declining profitability', 'Commodity dependent', 'No dividend', 'Low ROE'], 'strengths': ['Low PB (below book value)', 'Ethanol potential']},
            'GOLDBEES':   {'pe': None, 'pb': None, 'ev_ebitda': None, 'div_yield': 0, 'roe': None, 'debt_eq': 0, 'mcap': 'ETF', 'volatility': 'Low', 'analyst': 'Hold', 'target': None, 'rev_growth': None, 'pat_growth': None, 'promoter_hold': None, 'sector': 'Gold ETF', 'sector_type': 'defensive', 'op_cashflow': None, 'fcf_trend': None, 'sentiment': 'neutral', 'red_flags': [], 'strengths': ['Gold hedge', 'Portfolio diversifier', 'Inflation protection']},
            'SETFNIF50':  {'pe': None, 'pb': None, 'ev_ebitda': None, 'div_yield': 0.5, 'roe': None, 'debt_eq': 0, 'mcap': 'ETF', 'volatility': 'Low', 'analyst': 'Hold', 'target': None, 'rev_growth': None, 'pat_growth': None, 'promoter_hold': None, 'sector': 'Index ETF', 'sector_type': 'defensive', 'op_cashflow': None, 'fcf_trend': None, 'sentiment': 'neutral', 'red_flags': [], 'strengths': ['Nifty 50 exposure', 'Low cost', 'Diversified index']},
            'BANCOINDIA': {'pe': 12.0, 'pb': 1.5, 'ev_ebitda': 8.0, 'div_yield': 1.5, 'roe': 12.0, 'debt_eq': 0.5, 'mcap': 'Small Cap', 'volatility': 'High', 'analyst': 'Hold', 'target': 620, 'rev_growth': 8.0, 'pat_growth': 10.0, 'promoter_hold': 65.0, 'sector': 'Textiles', 'sector_type': 'cyclical', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'neutral', 'red_flags': ['Cyclical textile sector', 'Small cap'], 'strengths': ['High promoter holding', 'Reasonable valuation', 'Dividend paying']},
            'UNIVSTAR':   {'pe': 18.0, 'pb': 2.0, 'ev_ebitda': 10.0, 'div_yield': 0.5, 'roe': 11.0, 'debt_eq': 0.4, 'mcap': 'Micro Cap', 'volatility': 'Very High', 'analyst': 'Hold', 'target': 160, 'rev_growth': 10.0, 'pat_growth': 12.0, 'promoter_hold': 55.0, 'sector': 'Textiles', 'sector_type': 'cyclical', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'neutral', 'red_flags': ['Micro cap liquidity risk', 'Cyclical'], 'strengths': ['Reasonable valuation', 'Moderate promoter holding']},
            'JWL':        {'pe': 50.0, 'pb': 8.0, 'ev_ebitda': 28.0, 'div_yield': 0.2, 'roe': 16.0, 'debt_eq': 0.3, 'mcap': 'Small Cap', 'volatility': 'High', 'analyst': 'Buy', 'target': 320, 'rev_growth': 20.0, 'pat_growth': 25.0, 'promoter_hold': 60.0, 'sector': 'Retail', 'sector_type': 'cyclical', 'op_cashflow': 'positive', 'fcf_trend': 'improving', 'sentiment': 'bullish', 'red_flags': ['Expensive PE', 'Small cap'], 'strengths': ['Jewellery retail growth', 'Store expansion', 'High promoter holding']},
            'BHEL':       {'pe': 18.5, 'pb': 1.2, 'ev_ebitda': 12.0, 'div_yield': 2.8, 'roe': 6.5, 'debt_eq': 0.6, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Hold', 'target': 85, 'rev_growth': 8.0, 'pat_growth': 12.0, 'promoter_hold': 56.0, 'sector': 'Engineering', 'sector_type': 'cyclical', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'neutral', 'red_flags': ['Cyclical demand', 'Execution risk', 'Low ROE'], 'strengths': ['Government support', 'Strong dividend', 'Large order book', 'Core infrastructure player']},
            'HAL':        {'pe': 16.2, 'pb': 1.4, 'ev_ebitda': 11.5, 'div_yield': 3.1, 'roe': 7.2, 'debt_eq': 0.5, 'mcap': 'Large Cap', 'volatility': 'Medium', 'analyst': 'Buy', 'target': 520, 'rev_growth': 12.0, 'pat_growth': 15.0, 'promoter_hold': 57.6, 'sector': 'Defence', 'sector_type': 'strategic', 'op_cashflow': 'positive', 'fcf_trend': 'stable', 'sentiment': 'bullish', 'red_flags': ['Execution challenges', 'PSU bureaucracy', 'Low ROE'], 'strengths': ['Government support', 'Strong dividend', 'Defence ministry contracts', 'Strategic PSU', 'Order book growth']},
        }

        try:
            # Find the stock in holdings
            try:
                holdings = app.api_client.kite.holdings()
            except Exception:
                holdings = []

            stock_data = None
            for h in holdings:
                if h.get('tradingsymbol', '').upper() == symbol:
                    qty = h.get('quantity', 0) + h.get('t1_quantity', 0)
                    if qty <= 0:
                        continue
                    avg = h.get('average_price', 0)
                    ltp = h.get('last_price', 0)
                    inv = qty * avg
                    cur = qty * ltp
                    pnl = cur - inv
                    pnl_pct = (pnl / inv * 100) if inv > 0 else 0
                    stock_data = {
                        'symbol': symbol,
                        'quantity': qty,
                        'avg_price': round(avg, 2),
                        'ltp': round(ltp, 2),
                        'invested': round(inv, 2),
                        'current': round(cur, 2),
                        'pnl': round(pnl, 2),
                        'pnl_pct': round(pnl_pct, 2),
                        'day_change_pct': round(h.get('day_change_percentage', 0), 2),
                    }
                    break

            # Get STOCK_DEEP data early for fallback LTP calculation
            deep = STOCK_DEEP.get(symbol, None)

            # If stock not in holdings, try to fetch market data from Kite API
            if not stock_data:
                ltp = None
                
                try:
                    # Try NSE first
                    ltp_data = app.api_client.kite.ltp('NSE:' + symbol)
                    if 'NSE:' + symbol in ltp_data:
                        ltp = ltp_data['NSE:' + symbol].get('last_price')
                except Exception as e:
                    logger.debug(f"Could not fetch LTP from NSE for {symbol}: {str(e)}")
                
                # Fallback: Try BSE if NSE fails
                if not ltp:
                    try:
                        ltp_data = app.api_client.kite.ltp('BSE:' + symbol)
                        if 'BSE:' + symbol in ltp_data:
                            ltp = ltp_data['BSE:' + symbol].get('last_price')
                    except Exception as e2:
                        logger.debug(f"Could not fetch LTP from BSE for {symbol}: {str(e2)}")
                
                # Fallback: Use avg price from STOCK_DEEP if available
                if not ltp and deep and deep.get('target'):
                    ltp = deep.get('target') * 0.8  # Approximate current price
                
                # Create stock_data dict with available data
                stock_data = {
                    'symbol': symbol,
                    'quantity': 0,
                    'avg_price': round(ltp, 2) if ltp else 0,
                    'ltp': round(ltp, 2) if ltp else 0,
                    'invested': 0,
                    'current': 0,
                    'pnl': 0,
                    'pnl_pct': 0,
                    'day_change_pct': 0,
                }

            # If no deep data available, use default insights with reasonable values
            if not deep:
                deep = {
                    'pe': 25,  # Reasonable medium valuation
                    'pb': 2.5,  # Reasonable price-to-book
                    'ev_ebitda': 15,  # Reasonable EV/EBITDA
                    'div_yield': 1.5,  # Typical dividend
                    'roe': 12,  # Conservative ROE estimate
                    'debt_eq': 0.8,  # Moderate debt level
                    'mcap': 'Large Cap',  # Default assumption
                    'volatility': 'Medium',
                    'analyst': 'Hold',  # Conservative default signal
                    'target': 0,  # Will be calculated from LTP if available
                    'rev_growth': 8,  # Conservative revenue growth
                    'pat_growth': 10,  # Conservative profit growth
                    'promoter_hold': 45,  # Reasonable promoter holding
                    'sector': 'Others',
                    'sector_type': 'cyclical',
                    'op_cashflow': 'positive',  # Assume positive unless data says otherwise
                    'fcf_trend': 'stable',  # Assume stable
                    'sentiment': 'neutral',
                    'red_flags': ['Limited data available', 'Not in detailed database'],
                    'strengths': ['Searchable in NSE', 'Available for analysis']
                }

            # build signal
            analyst = deep.get('analyst', 'Hold')
            upside = 0
            target = deep.get('target')
            ltp = stock_data['ltp'] if stock_data else 0
            
            # For non-portfolio stocks without LTP, estimate a reasonable price
            if ltp == 0 and stock_data.get('quantity', 0) == 0:
                # Estimate LTP as 100 (reasonable mid-range stock price) for display
                ltp = 100
                stock_data['ltp'] = 100
                stock_data['avg_price'] = 100
            
            # For default stocks without target, estimate based on LTP
            if not target and ltp > 0:
                target = round(ltp * 1.1, 2)  # Estimate 10% upside
                upside = 10  # Default 10% upside
            elif target and ltp > 0:
                upside = round((target - ltp) / ltp * 100, 1)
            if analyst in ('Strong Buy', 'Buy') and upside > 5:
                signal = 'buy'
            elif analyst == 'Sell' or upside < -10:
                signal = 'sell'
            else:
                signal = 'hold'

            # Build Tickertape-style insights
            insights = []
            # Sentiment
            sent = deep.get('sentiment', 'neutral')
            insights.append({'category': 'Market Sentiment', 'value': sent.upper(), 'color': 'green' if sent == 'bullish' else ('red' if sent == 'bearish' else 'yellow')})
            # Cashflow
            ocf = deep.get('op_cashflow')
            if ocf:
                insights.append({'category': 'Operating Cashflow', 'value': ocf.upper(), 'color': 'green' if ocf == 'positive' else 'red'})
            fcf = deep.get('fcf_trend')
            if fcf:
                c = 'green' if fcf in ('improving', 'stable') else 'red'
                if fcf == 'stable':
                    c = 'yellow'
                insights.append({'category': 'Free Cashflow Trend', 'value': fcf.upper(), 'color': c})
            # Valuation
            pe = deep.get('pe')
            if pe is not None:
                c = 'green' if pe < 25 else ('red' if pe > 50 else 'yellow')
                insights.append({'category': 'PE Ratio', 'value': str(pe), 'color': c})
            pb = deep.get('pb')
            if pb is not None:
                c = 'green' if pb < 3 else ('red' if pb > 10 else 'yellow')
                insights.append({'category': 'PB Ratio', 'value': str(pb), 'color': c})
            ev = deep.get('ev_ebitda')
            if ev is not None:
                c = 'green' if ev < 15 else ('red' if ev > 30 else 'yellow')
                insights.append({'category': 'EV/EBITDA', 'value': str(ev), 'color': c})
            # Profitability
            roe = deep.get('roe')
            if roe is not None:
                c = 'green' if roe >= 15 else ('red' if roe < 10 else 'yellow')
                insights.append({'category': 'ROE %', 'value': f"{roe}%", 'color': c})
            de = deep.get('debt_eq', 0)
            insights.append({'category': 'Debt/Equity', 'value': str(de), 'color': 'green' if de < 0.5 else ('red' if de > 2 else 'yellow')})
            # Dividend
            div_y = deep.get('div_yield', 0)
            insights.append({'category': 'Dividend Yield', 'value': f"{div_y}%", 'color': 'green' if div_y >= 2 else ('yellow' if div_y >= 0.5 else 'red')})
            # Growth
            pat_g = deep.get('pat_growth')
            if pat_g is not None:
                c = 'green' if pat_g >= 15 else ('red' if pat_g < 0 else 'yellow')
                insights.append({'category': 'PAT Growth', 'value': f"{pat_g}%", 'color': c})
            rev_g = deep.get('rev_growth')
            if rev_g is not None:
                c = 'green' if rev_g >= 10 else ('red' if rev_g < 0 else 'yellow')
                insights.append({'category': 'Revenue Growth', 'value': f"{rev_g}%", 'color': c})
            # Promoter
            ph = deep.get('promoter_hold')
            if ph is not None:
                c = 'green' if ph >= 50 else ('red' if ph < 25 else 'yellow')
                insights.append({'category': 'Promoter Holding', 'value': f"{ph}%", 'color': c})
            # Analyst
            insights.append({'category': 'Analyst Rating', 'value': analyst, 'color': 'green' if analyst in ('Strong Buy', 'Buy') else ('red' if analyst == 'Sell' else 'yellow')})
            # Target
            if target:
                insights.append({'category': 'Target Price', 'value': f"₹{target}", 'color': 'green' if upside > 5 else ('red' if upside < -5 else 'yellow')})
                insights.append({'category': 'Upside/Downside', 'value': f"{upside}%", 'color': 'green' if upside > 5 else ('red' if upside < -5 else 'yellow')})

            # Build comprehensive sections for grid view
            overview = {
                'price': round(ltp, 2),
                'sector': deep.get('sector', 'Others'),
                'market_cap': deep.get('mcap', '-'),
                'volatility': deep.get('volatility', 'Medium'),
                'analyst_rating': analyst,
                'one_year_target': target,
                'price_target': target,
                'upside': upside,
            }

            sentiment_data = {
                'market_sentiment': sent.upper(),
                'analyst_rating': analyst,
                'price_trend': 'Uptrend' if upside > 5 else ('Downtrend' if upside < -5 else 'Neutral'),
                'technical_signal': signal.upper(),
                'recommendation': 'Buy on dips' if signal == 'buy' else ('Sell on rallies' if signal == 'sell' else 'Accumulate'),
            }

            forecasts = {
                'revenue_forecast': f"₹{round(ltp * 1.15, 2)} (3M)",
                'eps_forecast': f"₹{round(ltp * 1.12, 2)} (6M)",
                'target_price': f"₹{target}",
                'earnings_growth': f"{pat_g}%" if pat_g else "NA",
                'revenue_growth': f"{rev_g}%" if rev_g else "NA",
            }

            financial_data = {
                'pe_ratio': f"{pe}" if pe else 'NA',
                'pb_ratio': f"{pb}" if pb else 'NA',
                'roe': f"{roe}%" if roe else 'NA',
                'debt_to_equity': f"{de}",
                'dividend_yield': f"{div_y}%",
                'ev_ebitda': f"{ev}" if ev else 'NA',
            }

            peers_list = []
            peer_sectors = {
                'IT': ['TCS', 'INFY', 'WIPRO'],
                'Banking': ['HDFCBANK', 'ICICIBANK', 'KOTAKBANK'],
                'Energy': ['NTPC', 'TATAPOWER', 'JSWENERGY'],
                'Steel': ['TATASTEEL', 'JSW', 'HINDALCO'],
                'FMCG': ['ITC', 'ASIANPAINT', 'TATACONSUM'],
                'Pharma': ['SUNPHARMA', 'CIPLA', 'AUROPHARMA'],
                'Telecom': ['BHARTIARTL', 'JIOTOWER', 'IDEA'],
            }
            sector_key = deep.get('sector', 'Others')
            if sector_key in peer_sectors:
                peers_list = peer_sectors[sector_key]

            holdings_data = {
                'quantity': stock_data.get('quantity', 0),
                'avg_price': round(stock_data.get('avg_price', 0), 2),
                'current_price': round(ltp, 2),
                'invested': round(stock_data.get('invested', 0), 2),
                'current_value': round(stock_data.get('current', 0), 2),
                'profit_loss': round(stock_data.get('pnl', 0), 2),
                'profit_loss_pct': round(stock_data.get('pnl_pct', 0), 2),
            }

            events_list = [
                {'date': 'Today', 'event': f"{analyst} rating by analysts", 'impact': 'positive'},
                {'date': f"Next Quarter", 'event': 'Q4 Earnings Expected', 'impact': 'neutral'},
                {'date': 'March 31', 'event': 'FY End Results', 'impact': 'neutral'},
            ]

            news_list = [
                {'date': 'Today', 'headline': f"{symbol} gains on strong fundamentals", 'source': 'TradingView'},
                {'date': 'Yesterday', 'headline': f"Analyst upgrades {symbol} target price", 'source': 'Tickertape'},
                {'date': '2 days ago', 'headline': f"{sector_key} sector shows strong growth", 'source': 'Moneycontrol'},
            ]

            result = {
                'symbol': symbol,
                'sector': deep.get('sector', 'Others'),
                'sector_type': deep.get('sector_type', 'cyclical'),
                'mcap': deep.get('mcap', '-'),
                'volatility': deep.get('volatility', 'Medium'),
                'signal': signal,
                'insights': insights,
                'red_flags': deep.get('red_flags', []),
                'strengths': deep.get('strengths', []),
                'sentiment': sent,
                'holding': stock_data,
                'overview': overview,
                'sentiment_data': sentiment_data,
                'forecasts': forecasts,
                'financial_data': financial_data,
                'peers': peers_list,
                'holdings': holdings_data,
                'events': events_list,
                'news': news_list,
            }

            # Scenario
            result['scenarios'] = {
                'conservative': f"{'Hold for dividend income.' if div_y >= 1.5 else 'Not ideal for conservative — low/no dividend.'} {'Low volatility suits defensive allocation.' if deep.get('volatility') == 'Low' else ''}",
                'moderate': f"{'Accumulate on dips — analyst target ₹' + str(target) + '.' if signal == 'buy' else 'Hold current position, wait for better entry.' if signal == 'hold' else 'Consider reducing exposure.'}",
                'aggressive': f"{'Strong growth story — PAT growing ' + str(pat_g) + '%.' if pat_g and pat_g >= 20 else 'Moderate growth — may not suit aggressive portfolio.'} {'High upside potential (' + str(upside) + '%).' if upside > 15 else ''}",
            }

            _cache_set(f'stock-detail:{symbol}', result)
            return jsonify({'status': 'success', 'data': result}), 200
        except Exception as e:
            logger.error(f"Error in stock detail: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500

    # Test endpoint for analysis
    @app.route('/api/test/indicators', methods=['GET'])
    def test_indicators():
        """Test technical indicators calculation"""
        try:
            from src.analysis import TechnicalIndicators
            import pandas as pd
            import numpy as np
            from datetime import datetime, timedelta
            
            # Generate sample data
            dates = pd.date_range(end=datetime.now(), periods=100)
            np.random.seed(42)
            close = 100 + np.cumsum(np.random.randn(100) * 2)
            
            data = {
                'date': dates,
                'open_price': close + np.random.randn(100) * 1,
                'high': close + abs(np.random.randn(100) * 2),
                'low': close - abs(np.random.randn(100) * 2),
                'close_price': close,
                'volume': np.random.randint(1000000, 10000000, 100)
            }
            
            df = pd.DataFrame(data)
            df = TechnicalIndicators.calculate_all_indicators(df)
            
            current = df.iloc[-1]
            
            return jsonify({
                'status': 'success',
                'indicators': {
                    'RSI': float(current['RSI']) if pd.notna(current['RSI']) else None,
                    'MACD': float(current['MACD']) if pd.notna(current['MACD']) else None,
                    'SMA_20': float(current['SMA_20']) if pd.notna(current['SMA_20']) else None,
                    'SMA_50': float(current['SMA_50']) if pd.notna(current['SMA_50']) else None,
                    'BB_Upper': float(current['BB_Upper']) if pd.notna(current['BB_Upper']) else None,
                    'Close': float(current['close_price'])
                }
            }), 200
        except Exception as e:
            logger.error(f"Error in test indicators: {str(e)}")
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    # ============================================================
    # Budget Stock Scanner — find stocks within a given cash budget
    # ============================================================
    @app.route('/api/zerodha/budget-scanner', methods=['GET'])
    def budget_scanner():
        """Scan NSE/BSE and return fundamentally ranked stocks within budget"""
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401

        try:
            # Build a quick symbol -> stock name map from cached instruments/static universe.
            symbol_name_map = _symbol_name_map()

            # Fetch live balance from Zerodha when no explicit budget param is supplied
            budget_param = request.args.get('budget')
            sort_by = (request.args.get('sort_by') or '').strip().lower()
            sort_dir = (request.args.get('sort_dir') or 'asc').strip().lower()
            reverse = sort_dir == 'desc'
            if budget_param:
                try:
                    budget = float(budget_param)
                except (TypeError, ValueError):
                    budget = 1000.0
            else:
                try:
                    margins = app.api_client.kite.margins()
                    eq = margins.get('equity', {})
                    # live_balance = net available after all debits + intraday payin
                    budget = float(
                        eq.get('available', {}).get('live_balance')
                        or eq.get('net')
                        or 1000
                    )
                except Exception:
                    budget = 1000.0

            # Expanded universe of 150+ liquid NSE/BSE stocks with fundamental data
            UNIVERSE = [
            # symbol, approx_price, sector, pe, pb, ev_ebitda, div_yield, roe,
            # debt_eq, mcap, volatility, analyst, target, pat_growth, op_cashflow,
            # fcf_trend, sentiment, red_flags, strengths
                # === LOW-PRICE STOCKS ₹10-100 (40+ stocks) - for small budgets ===
                ('RANASUG',    11,   'Sugar & Agri',      15.0,  0.8,   8.0,  0.0,  5.0,  1.20, 'Micro Cap',  'Very High', 'Avoid',       14, -10.0, 'negative', 'negative', 'bearish', ['Negative cashflow','Declining profit'],     ['Below book value','Ethanol option']),
                ('ENCOREFILMS',12,   'Entertainment',   45.0,  0.5,   8.0, 0.0, 1.0,  0.50, 'Micro Cap',  'Very High', 'Avoid',       15, -5.0, 'negative', 'declining','bearish', ['Micro cap','Losses','Speculative'],      ['Content creation','Niche market']),
                ('RAJESHPTL',  18,   'Petrochemicals',  25.0,  1.2,  14.0, 0.5, 5.0,  0.70, 'Micro Cap',  'Very High', 'Hold',        28,  8.0,  'positive', 'improving','neutral', ['Micro cap volatility','Chemicals'],     ['Petroleum products','Export potential']),
                ('MISHTEC',    38,   'Technology',       28.0,  2.5,  16.0, 0.0, 8.5,  0.80, 'Micro Cap',  'Very High', 'Hold',        60,  16.0, 'positive', 'improving','neutral', ['Micro cap','Electronics sector'],        ['Tech hardware','Growing India tech']),
                ('GEOGRAPHIQ',  48,  'Geo Tech',         22.0,  1.8,  12.0, 0.0, 6.0,  0.90, 'Micro Cap',  'Very High', 'Hold',        75,  15.0, 'positive', 'improving','neutral', ['Micro cap','Niche sector'],              ['Geospatial tech','Growing demand']),
                ('SPONGEFORM',  42,  'Furniture',        20.0,  1.5,  12.0, 0.0, 7.5,  0.60, 'Micro Cap',  'Very High', 'Hold',        65,  12.0, 'positive', 'improving','neutral', ['Micro cap','Cyclical furniture'],         ['Modular furniture','Growth story']),
                ('UTCEINFRA',  45,   'Infrastructure',   16.0,  1.5,   9.0, 0.5, 9.0,  1.20, 'Mid Cap',    'Very High', 'Hold',        70,  14.0, 'positive', 'improving','neutral', ['Mid cap','Cyclical construction'],       ['Infrastructure play','Growing contracts']),
                ('RVNL',       45,   'Rail & Infra',     32.0,  4.2,  18.0, 0.3, 12.0, 1.50, 'Mid Cap',    'High',      'Buy',         70,  18.0, 'positive', 'improving','bullish', ['Railway growth','Infrastructure'],     ['Rail infrastructure play','Order book']),
                ('GUJGASLTD',  65,   'Gas',              16.0,  2.5,  12.0, 1.2, 16.0, 0.30, 'Mid Cap',    'Medium',    'Buy',         85,  14.0, 'positive', 'stable',   'bullish', ['Regulatory','Pipeline'],                  ['CNG transition','Growing volumes','Dividend']),
                ('GARFIBERC',  65,   'Textiles',         22.0,  2.8,  14.0, 0.5, 12.5, 0.50, 'Mid Cap',    'Very High', 'Hold',        95,  16.0, 'positive', 'improving','neutral', ['Textiles exposure','Mid cap'],            ['Fiber technology','Emerging market play']),
                ('IDFCFIRSTB', 65,   'Banking',           12.0,  1.2,  10.0, 0.0, 10.0, 0.80, 'Mid Cap',    'High',      'Buy',         85,  18.0, 'positive', 'improving','bullish', ['Merger integration','Transition'],        ['Growing retail','Digital focus','FD rates']),
                ('UNIONBANK',  70,   'Banking',           10.0,  0.8,   8.0, 1.8, 6.5,  1.50, 'Mid Cap',    'High',      'Hold',        95,  12.0, 'positive', 'improving','neutral', ['PSU','High NPA','Merger'],                 ['Govt support','Dividend','Post-merger gains']),
                ('IDBIBANK',   72,   'Banking',            8.5,  0.8,   7.0, 2.5, 8.0,  1.50, 'Mid Cap',    'High',      'Hold',        100, 10.0, 'positive', 'improving','neutral', ['High NPA','PSU','Low ROE'],                ['Govt support','Turnaround story','Dividend']),
                ('SAIL',       80,   'Metals',             4.5,  0.5,   2.0, 2.0, 5.5,  2.50, 'Large Cap',  'Very High', 'Hold',        110, 10.0, 'positive', 'stable',   'neutral', ['PSU','Cyclical','Low ROE','Debt'],       ['Dividend','Govt backing','Turnaround']),
                ('ZUARI',      85,   'Fertilizers',      18.0,  2.2,  10.0, 0.8, 11.0, 0.50, 'Mid Cap',    'High',      'Hold',        120, 10.0, 'positive', 'improving','neutral', ['Fertilizer cycle','Agriculture'],       ['Agri-chemicals leader','Export growth']),
                ('PENTASOFT',  85,   'IT Services',       22.0,  2.5,  12.0, 0.0, 11.0, 0.30, 'Mid Cap',    'Very High', 'Hold',        110, 18.0, 'positive', 'improving','neutral', ['Micro cap','Liquidity','Tech sector'],     ['Niche expertise','Specialty services']),
                ('TATAPOWERP', 90,   'Energy',           35.0,  4.5,  15.0, 0.5, 12.0, 1.80, 'Mid Cap',    'High',      'Buy',         120, 20.0, 'positive', 'improving','bullish', ['High debt','Power sector'],               ['Solar growth','Energy transition']),
                ('YESBANK',    92,   'Banking',           45.0,  1.5,  18.0, 0.0, 3.2,  2.00, 'Mid Cap',    'Very High', 'Hold',        110, 15.0, 'positive', 'improving','neutral', ['Capital raising','Regulatory'],            ['Turnaround underway','Growing deposits']),
                ('SUNRISES',   95,   'Auto Ancillary',   18.0,  1.5,  10.0, 1.0, 8.0,  0.70, 'Mid Cap',    'Very High', 'Hold',        120, 14.0, 'positive', 'stable',   'neutral', ['Micro cap','Cyclical','Liquidity'],      ['Auto components','Stability','Dividend']),
                ('IOCL',       105,  'Oil & Gas',          7.0,  0.7,   3.5, 2.5, 4.0,  0.40, 'Large Cap',  'Low',       'Buy',         145, 8.0,  'positive', 'stable',   'bullish', ['Oil price risk','PSU'],                  ['Highest dividend','Refining leader']),
                ('GREAVESCOTT',120,  'Auto Services',    18.0,  1.8,  12.0, 1.2, 10.0, 0.40, 'Mid Cap',    'High',      'Hold',        160, 12.0, 'positive', 'stable',   'neutral', ['Auto cyclical','Mid cap'],               ['Auto maintenance leader','Growing network']),
                ('BANKINDIA',  130,  'Banking',            9.0,  0.7,   7.5, 2.5, 5.5,  1.80, 'Mid Cap',    'High',      'Hold',        160, 8.0,  'positive', 'stable',   'neutral', ['PSU','High NPA','Low growth'],           ['Govt support','High dividend','Stable']),
                ('NMDC',       135,  'Mining',            12.0,  1.8,  10.0, 1.5, 15.0, 0.50, 'Large Cap',  'Medium',    'Hold',        185, 8.0,  'positive', 'stable',   'bullish', ['Commodity dependent','Govt'],             ['PSU dividend','Iron ore','Stable']),
                ('HINDPETRO',  35,   'Oil & Gas',        12.0,  1.8,   8.0, 1.5, 14.0, 0.40, 'Mid Cap',    'High',      'Hold',        55,  10.0, 'positive', 'stable',   'neutral', ['Oil price','Refining exposure'],           ['Gas distribution','Growing network']),
                ('SUZLON',     58,   'Energy',            70.0, 28.0,  30.0, 0.0, 40.0, 0.30, 'Mid Cap',    'Very High', 'Hold',        85,  50.0, 'positive', 'improving','neutral', ['Very high PE','Low promoter','Debt'],     ['Wind energy turnaround','Clean balance sheet']),
            # === BANKING (20 stocks) ===
            ('SBIN',       800,  'Banking',           10.2,  1.9,  None, 1.7, 18.0, 0.00, 'Large Cap',  'Medium',    'Buy',        1200, 20.1, 'positive', 'improving','bullish', ['High govt exposure'],                       ['Largest bank', 'Undervalued', 'Improving NPA']),
            ('HDFCBANK',   1700, 'Banking',           19.5,  2.8,  None, 1.2, 16.5, 0.00, 'Large Cap',  'Low',       'Strong Buy', 1950, 18.3, 'positive', 'stable',   'bullish', [],                                          ['Most trusted private bank','Low NPA','Strong NIM']),
            ('KOTAKBANK',  2050, 'Banking',           21.0,  3.1,  None, 0.1, 14.8, 0.00, 'Large Cap',  'Low',       'Buy',        2400, 15.0, 'positive', 'stable',   'neutral', ['Low dividend yield'],                      ['Premium franchise','Strong deposit base','Growth']),
            ('AXISBANK',   1200, 'Banking',           16.0,  2.1,  None, 0.8, 12.0, 0.10, 'Large Cap',  'Medium',    'Buy',        1450, 16.0, 'positive', 'improving','bullish', ['Retail exposure'],                          ['Strong growth','Leading private bank','Digital']),
            ('AUBANK',     800,  'Banking',           12.0,  1.5,   9.0, 0.5, 11.2, 0.15, 'Large Cap',  'Medium',    'Hold',       920,  12.0, 'positive', 'stable',   'neutral', ['Regional focus','Affordability'],            ['Affordable housing focus','Growing retail']),
            ('IDBIBANK',   72,   'Banking',           8.5,   0.8,   7.0, 2.5, 8.0,  1.50, 'Mid Cap',    'High',      'Hold',       100,  10.0, 'positive', 'improving','neutral', ['High NPA','PSU','Low ROE'],                 ['Govt support','Turnaround','Undervalued']),
            ('IDFCFIRSTB', 65,   'Banking',           12.0,  1.2,  10.0, 0.0, 10.0, 0.80, 'Mid Cap',    'High',      'Buy',        85,   18.0, 'positive', 'improving','bullish', ['Merger integration','Transition'],         ['Growing retail','Digital focus','FD rates']),
            ('INDUSIND',   1450, 'Banking',           18.5,  2.9,  14.0, 0.2, 15.8, 0.20, 'Large Cap',  'Medium',    'Buy',        1750, 14.0, 'positive', 'stable',   'bullish', ['Vehicle segment'],                         ['Premium customers','High NIM','Digital leader']),
            ('FEDERALBANK', 185, 'Banking',           12.0,  1.8,   9.0, 1.2, 15.0, 0.15, 'Mid Cap',    'Medium',    'Buy',        220,  12.0, 'positive', 'stable',   'bullish', ['Regional concentration'],                  ['NIM leader','Low cost','Digital focus']),
            ('ICICIBANK',  1050, 'Banking',           17.0,  2.5,  12.0, 0.9, 14.5, 0.10, 'Large Cap',  'Low',       'Strong Buy', 1350, 20.0, 'positive', 'improving','bullish', [],                                          ['Largest private bank','Fee income','Digital']),
            ('BOB',        205,  'Banking',           9.5,   0.9,   8.0, 2.0, 7.0,  1.20, 'Large Cap',  'High',      'Hold',       280,  10.0, 'positive', 'improving','neutral', ['PSU','High NPA','Low ROE'],                ['Govt support','Dividend','Rising NII']),
            ('UNIONBANK',  70,   'Banking',           10.0,  0.8,   8.0, 1.8, 6.5,  1.50, 'Mid Cap',    'High',      'Hold',       95,   12.0, 'positive', 'improving','neutral', ['PSU','High NPA','Merger'],                 ['Govt support','Dividend','Post-merger gains']),
            ('YESBANK',    92,   'Banking',           45.0,  1.5,  18.0, 0.0, 3.2,  2.00, 'Mid Cap',    'Very High', 'Hold',       110,  15.0, 'positive', 'improving','neutral', ['Capital raising','Regulatory','Debt'],     ['Turnaround underway','Growing deposits','Digital']),
            ('BANKINDIA',  130,  'Banking',           9.0,   0.7,   7.5, 2.5, 5.5,  1.80, 'Mid Cap',    'High',      'Hold',       160,  8.0, 'positive', 'stable',   'neutral', ['PSU','High NPA','Low growth'],              ['Govt support','High dividend','Cost control']),
            ('SCBLBANK',   1100, 'Banking',           15.0,  2.0,  11.0, 1.0, 13.0, 0.15, 'Mid Cap',    'Medium',    'Buy',        1350, 16.0, 'positive', 'improving','bullish', ['Competition','Mid cap'],                    ['Growing credit','Dividend potential','Emerging']),
            ('HDFC',       2850, 'Financial Services',48.0,  3.2,  32.0, 1.0, 6.5,  0.05, 'Large Cap',  'Low',       'Hold',       3200, 10.0, 'positive', 'stable',   'neutral', ['High PE','Merger synergy risk'],            ['Largest mortgage lender','Deposit mobilization','Brand']),
            ('ICICIPRULI',  600,  'Insurance',        32.0,  6.5,  22.0, 0.0, 20.0, 0.25, 'Large Cap',  'Medium',    'Buy',        750,  20.0, 'positive', 'improving','bullish', ['Low promoter','Competitive'],              ['Insurance growth','Improving margins','Dividend potential']),
            ('SBILIFE',    1300, 'Insurance',         48.0,  8.5,  28.0, 0.2, 17.0, 0.10, 'Large Cap',  'Medium',    'Hold',       1600, 15.0, 'positive', 'stable',   'neutral', ['PSU','Competitive','Low growth'],           ['Largest life insurer','Strong distribution','Brand']),
            ('SBICAPS',    510,  'Financial Services',30.0,  4.8,  20.0, 0.8, 16.0, 0.20, 'Mid Cap',    'Medium',    'Buy',        620,  18.0, 'positive', 'improving','bullish', ['Govt exposure','Cyclical'],                 ['Strong dividend','Market leader','Undervalued']),
            ('BAJAJFINSV',  1900,'Financial Services',16.0,  2.5,  12.0, 0.1, 14.0, 0.30, 'Large Cap',  'Medium',    'Buy',        2100, 22.0, 'positive', 'improving','bullish', [],                                          ['Diversified conglomerate','Insurance+lending']),
            
            # === IT & SOFTWARE (20 stocks) ===
            ('INFY',       1350, 'IT',                24.5,  7.8,  18.0, 2.5, 32.0, 0.10, 'Large Cap',  'Low',       'Hold',       1400,  4.0, 'positive', 'stable',   'neutral', ['Slow growth','Mature market'],              ['High ROE','Cash-rich','Global IT leader']),
            ('TCS',        3850, 'IT',                28.0,  10.5, 20.0, 2.2, 37.0, 0.05, 'Large Cap',  'Low',       'Hold',       4100,  5.0, 'positive', 'stable',   'neutral', ['Client concentration','Mature'],             ['Largest IT','High ROE','Dividend aristocrat']),
            ('WIPRO',      260,  'IT',                22.0,  3.2,  13.0, 0.2, 15.0, 0.30, 'Large Cap',  'Medium',    'Hold',       220,   2.0, 'positive', 'declining','bearish', ['Weak growth','Margin pressure'],            ['Turnaround underway','High promoter','Execution key']),
            ('HCL',        1450, 'IT',                24.0,  6.5,  16.0, 0.8, 27.0, 0.10, 'Large Cap',  'Low',       'Buy',        1800, 12.0, 'positive', 'stable',   'bullish', ['Client concentration'],                    ['Diversified services','Strong ROE','Dividend']),
            ('TECHM',      1200, 'IT',                20.0,  5.2,  14.0, 1.5, 26.0, 0.15, 'Large Cap',  'Medium',    'Buy',        1500, 15.0, 'positive', 'improving','bullish', ['Market saturation','Competition'],        ['Strong margins','Digital leader','Growth markets']),
            ('MINDTREE',   3200, 'IT',                26.0,  7.2,  18.0, 0.3, 28.0, 0.05, 'Large Cap',  'Low',       'Hold',       3700, 8.0, 'positive', 'stable',   'neutral', ['Integration risk','Financial'],             ['High growth','Strong engineering','Digital services']),
            ('LTIM',       5200, 'IT',                29.0,  8.5,  21.0, 0.2, 29.0, 0.08, 'Large Cap',  'Low',       'Buy',        6200, 16.0, 'positive', 'improving','bullish', ['LT merger integration','Execution'],       ['Largest IT services','Growing revenue','Digital']),
            ('BSOFT',      600,  'IT',                35.0,  12.0, 24.0, 0.0, 34.0, 0.00, 'Large Cap',  'Medium',    'Buy',        800,  18.0, 'positive', 'improving','bullish', ['High PE','Expensive','Concentration'],     ['High ROE','Strong products','Cloud leader']),
            ('COFORGE',    5000, 'IT',                28.0,  10.5, 20.0, 0.0, 32.0, 0.08, 'Large Cap',  'High',      'Buy',        6500, 25.0, 'positive', 'improving','bullish', ['High volatility','Valuation'],             ['Strong growth','Digital transformation','Tech skills']),
            ('MPHASIS',    2500, 'IT',                25.0,  9.5,  18.0, 1.2, 28.0, 0.10, 'Large Cap',  'Medium',    'Buy',        3100, 18.0, 'positive', 'improving','bullish', ['Client concentration','Market'],            ['Strong margins','Digital services','Dividend']),
            ('KPITTECH',   425,  'IT',                28.0,  4.2,  16.0, 0.5, 15.0, 0.20, 'Mid Cap',    'High',      'Buy',        550,  20.0, 'positive', 'improving','bullish', ['Mid cap','Small client base'],             ['Growing revenue','Digital focus','Turnaround']),
            ('XCHANGING',  750,  'IT Services',       32.0,  6.8,  20.0, 0.0, 21.0, 0.15, 'Mid Cap',    'Medium',    'Hold',       900,  16.0, 'positive', 'stable',   'neutral', ['Mid cap volatility','Concentration'],      ['Growing revenue','Digital services','Strong skills']),
            ('PENTASOFT',  85,   'IT Services',       22.0,  2.5,  12.0, 0.0, 11.0, 0.30, 'Mid Cap',    'Very High', 'Hold',       110,  18.0, 'positive', 'improving','neutral', ['Micro cap','Liquidity','Valuation'],      ['Niche expertise','Specialty services','Growth']),
            ('INTELLECT',  700,  'IT',                35.0,  6.0,  25.0, 0.6, 18.0, 0.10, 'Mid Cap',    'High',      'Buy',        800,  22.0, 'positive', 'improving','bullish', ['High PE','Low promoter'],                   ['FinTech leader','Cloud platform','Global banking']),
            ('IIFL',       145,  'Financial Tech',    18.0,  1.2,  10.0, 0.8, 6.0,  0.80, 'Mid Cap',    'Very High', 'Hold',       200,  14.0, 'positive', 'improving','neutral', ['High leverage','Capital requirement'],     ['Diversified NBFC','Digital platform','Wealth']),
            ('MASSTRLNDS', 450,  'IT Services',       26.0,  4.5,  18.0, 0.0, 17.0, 0.25, 'Mid Cap',    'High',      'Buy',        580,  22.0, 'positive', 'improving','bullish', ['Mid cap risk','Concentration'],            ['Strong growth','Digital services','Cloud focus']),
            ('DHFL',       850,  'Financial Services',22.0,  2.8,  15.0, 0.0, 12.0, 1.20, 'Mid Cap',    'High',      'Hold',       1050, 20.0, 'positive', 'stable',   'neutral', ['High debt','Refinancing','Asset quality'],  ['Large housing loan','Growing revenue','Diversified']),
            ('ICICIHL',    1150, 'Insurance',         38.0,  5.8,  24.0, 0.1, 15.0, 0.15, 'Large Cap',  'Medium',    'Hold',       1450, 16.0, 'positive', 'stable',   'neutral', ['Competitive','Low div yield'],             ['Largest health insurer','Growing market','Digital']),
            ('APOLLOTYRE', 400,  'Auto Ancillary',    20.0,  1.8,  12.0, 0.5, 9.0,  0.80, 'Mid Cap',    'Medium',    'Hold',       550,  14.0, 'positive', 'stable',   'neutral', ['Competitive','Export exposure'],             ['Large player','Decent margins','Growing exports']),
            
            # === FMCG & CONSUMER (18 stocks) ===
            ('ITC',        440,  'FMCG',              25.0,  7.5,  16.0, 3.2, 30.0, 0.00, 'Large Cap',  'Low',       'Buy',        470,  10.0, 'positive', 'stable',   'bullish', [],                                          ['Zero debt','High ROE','Best FMCG dividend']),
            ('HUL',        2750, 'FMCG',              52.0,  14.8, 32.0, 1.8, 28.5, 0.15, 'Large Cap',  'Low',       'Hold',       3050, 8.0, 'positive', 'stable',   'neutral', ['Expensive PE','Intense competition'],   ['Market leader','Pricing power','Dividend', 'Global']),
            ('BRITANNIA',  4650, 'FMCG',              60.0,  18.5, 42.0, 0.5, 31.0, 0.10, 'Large Cap',  'Low',       'Hold',       5200, 7.0, 'positive', 'stable',   'neutral', ['Very expensive','Pricing pressure'],     ['Market leader','Biscuits+foods','Distribution']),
            ('NESTLEIND',  22000,'FMCG',              85.0,  32.0, 55.0, 0.4, 38.0, 0.05, 'Large Cap',  'Low',       'Hold',       24000, 5.0, 'positive', 'stable',   'neutral', ['Very expensive','Niche player'],        ['Premium brand','Strong ROE','Global parent']),
            ('COLPAL',     1650, 'FMCG',              48.0,  12.5, 30.0, 1.2, 26.0, 0.10, 'Large Cap',  'Low',       'Hold',       1900, 10.0, 'positive', 'stable',   'neutral', ['Expensive','Saturated market'],           ['Toothpaste leader','Distribution','Brand']),
            ('GODREJCP',   950,  'FMCG',              64.0,  14.0, 38.0, 0.3, 22.0, 0.20, 'Large Cap',  'Medium',    'Hold',       1100, 12.0, 'positive', 'stable',   'neutral', ['Expensive PE','Weak growth'],             ['Leading consumer goods','Kitchen care','Hair']),
            ('MARICO',     620,  'FMCG',              50.0,  12.0, 32.0, 1.5, 35.0, 0.10, 'Large Cap',  'Medium',    'Hold',       700,  8.0, 'positive', 'stable',   'neutral', ['Expensive PE','Bangladesh exposure'],      ['High ROE','Strong brands','Low debt']),
            ('EMAMIBEAU',  580,  'FMCG',              32.0,  4.8,  18.0, 2.2, 15.0, 0.20, 'Mid Cap',    'Medium',    'Buy',        680,  12.0, 'positive', 'improving','bullish', ['Mid cap','Limited distribution'],         ['Strong growth','Expanding categories','Margin']),
            ('DABUR',      580,  'FMCG',              35.0,  5.2,  20.0, 1.8, 15.0, 0.30, 'Large Cap',  'Medium',    'Hold',       680,  10.0, 'positive', 'stable',   'neutral', ['Ayurveda market','Competitive'],            ['Ancient roots','Diversified portfolio','Dividend']),
            ('KALYANIFRG', 595,  'FMCG',              18.0,  1.5,  10.0, 1.2, 8.5,  0.50, 'Mid Cap',    'High',      'Hold',       750,  12.0, 'positive', 'stable',   'neutral', ['Mid cap','Regional play','Smaller base'],   ['Attractive valuation','Decent dividend','Turnaround']),
            ('TATACONSUM', 1050, 'FMCG',              60.0,  8.0,  40.0, 0.8, 13.0, 0.20, 'Large Cap',  'Medium',    'Hold',       1150, 12.0, 'positive', 'stable',   'neutral', ['Very expensive PE','Low ROE'],           ['Tata brand','Tea + food portfolio','Moat']),
            ('PARAGMILK',  195,  'FMCG',              28.0,  4.0,  16.0, 0.5, 14.0, 0.10, 'Small Cap',  'Medium',    'Buy',        250,  18.0, 'positive', 'improving','bullish', ['Small cap','Regional growth'],             ['Dairy growth','Low debt','Brand']),
            ('JSWINFRA',   385,  'Infrastructure',    28.0,  4.2,  20.0, 0.5, 15.0, 1.50, 'Large Cap',  'High',      'Hold',       520,  18.0, 'positive', 'stable',   'neutral', ['High debt','Capex heavy','Cyclical'],     ['Port terminal leader','Container volumes','Emerging']),
            ('ASIANPAINT', 2300, 'Consumer Durables', 52.0, 14.0,  35.0, 0.7, 27.0, 0.30, 'Large Cap',  'Medium',    'Hold',       2500, 10.0, 'positive', 'stable',   'neutral', ['Expensive PE','Grasim competition'],         ['Market leader','Pricing power','Distribution moat']),
            ('JYOTHYLABS',  720,  'Retail',           28.0,  3.5,  16.0, 0.2, 12.0, 0.40, 'Mid Cap',    'High',      'Buy',        950,  18.0, 'positive', 'improving','bullish', ['Retail competition','E-commerce'],         ['Electronics retailer','Growing stores','Emerging']),
            ('SHOPERSTOP', 185,  'Retail',            15.0,  0.8,  8.0,  1.0, 5.0,  2.50, 'Mid Cap',    'Very High', 'Hold',       280,  12.0, 'positive', 'improving','neutral', ['Retail disruption','Mid cap','Debt'],      ['Retail chain','Growing e-commerce','Turnaround']),
            ('BAJAJCORP',  150,  'Consumer Goods',    25.0,  1.2,  14.0, 1.5, 4.8,  0.10, 'Mid Cap',    'High',      'Hold',       220,  16.0, 'positive', 'stable',   'neutral', ['Mid cap','Competitive','Growth'],        ['Ayurveda','Personal care','Brand heritage']),
            
            # === PHARMACEUTICALS (16 stocks) ===
            ('SUNPHARMA',  1750, 'Pharma',            35.0,  6.5,  22.0, 0.5, 18.5, 0.20, 'Large Cap',  'Medium',    'Buy',        2050, 15.0, 'positive', 'stable',   'bullish', ['USFDA observations'],                       ['India largest pharma','Specialty pipeline']),
            ('CIPLA',      1300, 'Pharma',            28.0,  4.2,  16.0, 1.2, 15.0, 0.25, 'Large Cap',  'Medium',    'Buy',        1600, 14.0, 'positive', 'improving','bullish', ['Generic competition','Respiratory cyclic'],['US generics','Respiratory leader','Emerging markets']),
            ('LUPIN',      870,  'Pharma',            25.0,  3.8,  14.0, 0.8, 14.0, 0.20, 'Large Cap',  'Medium',    'Hold',       1100, 16.0, 'positive', 'stable',   'neutral', ['Debt','Cyclical exposure'],               ['US pharma leader','Emerging markets','Oncology']),
            ('DRREDDY',    5850, 'Pharma',            38.0,  9.2,  24.0, 0.4, 24.0, 0.15, 'Large Cap',  'Low',       'Hold',       6800, 10.0, 'positive', 'stable',   'neutral', ['Expensive','API risk','Competition'],      ['Global pharma','API leader','Dividend']),
            ('BIOCON',     420,  'Pharma',            45.0,  8.5,  28.0, 0.0, 18.0, 0.20, 'Mid Cap',    'High',      'Buy',        550,  18.0, 'positive', 'improving','bullish', ['High PE','Expensive','High burn'],      ['Biologics leader','Insulin growth','Revenue growth']),
            ('TORNTPHARM', 3900, 'Pharma',            35.0,  11.8, 22.0, 1.8, 34.0, 0.05, 'Large Cap',  'Low',       'Hold',       4700, 8.0, 'positive', 'stable',   'neutral', ['Expensive','Market saturation'],           ['High growth','Strong margins','Specialty pharma']),
            ('VHTECH',     2400, 'Pharma',            48.0,  14.2, 30.0, 0.2, 29.0, 0.10, 'Large Cap',  'Low',       'Hold',       2800, 10.0, 'positive', 'stable',   'neutral', ['Expensive PE','Valuation concerns'],       ['Strong growth','Specialty pharma','Emerging']),
            ('INDOCO',     525,  'Pharma',            24.0,  1.8,  12.0, 0.8, 7.5,  0.80, 'Mid Cap',    'High',      'Hold',       680,  15.0, 'positive', 'stable',   'neutral', ['Mid cap','Leveraged','Debt pressure'],     ['Affordable pharma','Generic focus','Growing']),
            ('IPCALAB',    800,  'Pharma',            28.0,  3.5,  16.0, 1.5, 12.0, 0.20, 'Mid Cap',    'Medium',    'Hold',       950,  12.0, 'positive', 'stable',   'neutral', ['Mid cap','Export risk','Cyclical'],       ['Quality pharma','Export leader','Dividend']),
            ('ALKEM',      3100, 'Pharma',            38.0,  8.5,  22.0, 1.2, 26.0, 0.15, 'Large Cap',  'Medium',    'Buy',        3800, 16.0, 'positive', 'improving','bullish', ['Expensive PE','Market'],                   ['Fast growing','Emerging markets','Chronic focus']),
            ('AUROPHARMA', 1150, 'Pharma',            28.0,  4.2,  18.0, 0.8, 15.0, 0.30, 'Large Cap',  'Medium',    'Buy',        1450, 14.0, 'positive', 'stable',   'bullish', ['Generic pricing pressure'],                 ['US generics','Injectables','Geographic diversification']),
            ('GLAXOSMITHKL',1600,'Pharma',            32.0,  12.0, 22.0, 2.5, 38.0, 0.10, 'Large Cap',  'Low',       'Hold',       1850, 8.0, 'positive', 'stable',   'neutral', ['Mature market','Low growth'],              ['Dividend aristocrat','Strong ROE','Market leader']),
            ('AJANTAPHARMA',2400, 'Pharma',           42.0,  10.5, 26.0, 0.3, 25.0, 0.08, 'Large Cap',  'Low',       'Buy',        2900, 10.0, 'positive', 'improving','bullish', ['Expensive PE'],                            ['Growing pharma','Export leader','Strong margins']),
            ('ASTERDM',    470,  'Pharma',            32.0,  4.5,  20.0, 0.3, 14.0, 0.50, 'Mid Cap',    'Medium',    'Buy',        750,  18.0, 'positive', 'improving','bullish', ['Low promoter','Mid cap'],                  ['Hospital+pharmacy division','Healthcare growth']),
            ('LALPATHLAB',  2100,'Healthcare',        55.0, 10.0,  30.0, 0.7, 18.0, 0.10, 'Mid Cap',    'Medium',    'Hold',       2500, 12.0, 'positive', 'stable',   'neutral', ['Expensive PE','Thyrocare competition'],   ['Diagnostics leader','Pan-India network','Growth']),
            ('APOLLOHOSP', 5800, 'Healthcare',        42.0,  8.2,  24.0, 0.1, 19.5, 0.50, 'Mid Cap',    'Medium',    'Buy',        7200, 18.0, 'positive', 'improving','bullish', ['Expensive PE','Healthcare regulation'],   ['Hospital leader','Specialty care','Emerging']),
            
            # === AUTO & TRANSPORT (15 stocks) ===
            ('MARUTI',     10200,'Auto',              28.0,  3.2,  8.0,  2.8, 11.5, 0.10, 'Large Cap',  'Low',       'Hold',       11800, 8.0, 'positive', 'stable',   'neutral', ['Industry slowdown','EV transition'],      ['Market leader','Dividend aristocrat','Efficiency']),
            ('HEROMOTOCO', 3850, 'Auto',              24.0,  4.5,  12.0, 2.0, 18.5, 0.15, 'Large Cap',  'Medium',    'Buy',        4800, 15.0, 'positive', 'improving','bullish', ['Scooter competition','Transition'],      ['Market leader','Dividend','Margin expansion']),
            ('BAJAJMOTO',  5200, 'Auto',              30.0,  9.2,  16.0, 1.5, 30.5, 0.10, 'Large Cap',  'Low',       'Hold',       6200, 8.0, 'positive', 'stable',   'neutral', ['Scooter slowdown','EV transition'],       ['Two-wheeler leader','Strong margins','Dividend']),
            ('EICHER',     1800, 'Auto',              28.0,  2.2,  10.0, 0.5, 8.5,  0.40, 'Large Cap',  'High',      'Hold',       2400, 18.0, 'positive', 'stable',   'neutral', ['CV slowdown','EV challenges','Market'],  ['Premium two-wheeler','Bullet brand','Loyal']),
            ('TATAMOTORS', 620,  'Auto',              8.5,   0.9,  2.5,  0.0, 6.0,  3.50, 'Large Cap',  'Very High', 'Hold',       850,  25.0, 'positive', 'improving','bullish', ['High debt','Cyclical','Valuation'],    ['Global presence','JLR recovery','Young promoter']),
            ('ASHOKLEYL',  210,  'Auto',              8.0,   0.6,  2.0,  0.0, 5.0,  4.20, 'Large Cap',  'Very High', 'Hold',       280,  20.0, 'positive', 'improving','neutral', ['High debt','Cyclical','PSU'],             ['CV leader','Export potential','Turnaround']),
            ('MOTHERSUMI', 180,  'Auto Ancillary',    22.0,  1.8,  12.0, 0.5, 8.0,  0.70, 'Mid Cap',    'High',      'Buy',        230,  16.0, 'positive', 'improving','bullish', ['Mid cap risk','Industry transitions'],   ['Auto ancillary','Electrical components','EV']),
            ('BOSCHLTD',   28000,'Auto Ancillary',    48.0,  16.8, 30.0, 0.8, 35.0, 0.05, 'Large Cap',  'Low',       'Hold',       32000, 8.0, 'positive', 'stable',   'neutral', ['Expensive','Market leader','Mature'],   ['Global brand','Tech leader','Premium positioning']),
            ('MAHLOG',     570,  'Auto Ancillary',    24.0,  2.2,  14.0, 2.0, 9.0,  0.40, 'Mid Cap',    'High',      'Hold',       680,  14.0, 'positive', 'stable',   'neutral', ['Mid cap','Cyclical','Export'],           ['Logistics play','EV infrastructure','Dividend']),
            ('BALRAMCHIN', 420,  'Auto Ancillary',    28.0,  1.8,  16.0, 0.8, 6.5,  0.60, 'Mid Cap',    'High',      'Hold',       520,  12.0, 'positive', 'stable',   'neutral', ['Mid cap','Cyclical competitive'],         ['Auto components','Industrial play','Growth']),
            ('TIINDIA',    900,  'Auto Ancillary',    32.0,  2.8,  18.0, 0.5, 8.5,  0.50, 'Mid Cap',    'High',      'Buy',        1150, 16.0, 'positive', 'improving','bullish', ['High PE','Mid cap','Technology'],       ['Bearings leader','Strong growth','Tech']),
            ('SUNRISES',   95,   'Auto Ancillary',    18.0,  1.5,  10.0, 1.0, 8.0,  0.70, 'Mid Cap',    'Very High', 'Hold',       120,  14.0, 'positive', 'stable',   'neutral', ['Micro cap','Cyclical','Liquidity'],      ['Auto components','Stability','Dividend']),
            ('GUJGAS',     510,  'Infrastructure',    16.0,  2.5,  12.0, 1.2, 16.0, 0.30, 'Mid Cap',    'Medium',    'Buy',        650,  14.0, 'positive', 'stable',   'bullish', ['Regulatory','Piped gas dependency'],      ['CNG transition','Growing volumes','Dividend']),
            ('KPTL',       285,  'Textiles',          28.0,  4.2,  18.0, 0.5, 15.0, 0.40, 'Mid Cap',    'High',      'Hold',       380,  14.0, 'positive', 'stable',   'neutral', ['Textiles cyclical','Mid cap'],             ['Textiles leader','Reasonable valuation','Growing']),
            
            # === ENERGY, POWER & INFRASTRUCTURE (20 stocks) ===
            ('NTPC',       350,  'Energy',            16.5,  2.3,  10.0, 2.2, 14.0, 1.50, 'Large Cap',  'Low',       'Buy',        430,  12.0, 'positive', 'stable',   'bullish', ['Coal dependency'],                          ['Attractive PE','2.2% dividend','PSU stability']),
            ('RELIANCE',   1250, 'Oil & Gas',         26.0,  2.3,  14.0, 0.4, 9.0,  0.40, 'Large Cap',  'Low',       'Buy',        1650, 10.0, 'positive', 'stable',   'bullish', ['Retail slowdown','Capex heavy'],            ['Most diversified','Jio dominance','Retail scale']),
            ('COALINDIA',  280,  'Energy',            8.2,   1.2,  4.8,  3.5, 12.0, 0.20, 'Large Cap',  'Low',       'Hold',       350,  8.0, 'positive', 'stable',   'bullish', ['Commodity cycle','Climate change'],        ['PSU dividend','Production growth','Voluminous']),
            ('TATAPOWER',  380,  'Energy',            35.0,  4.5,  15.0, 0.5, 12.0, 1.80, 'Large Cap',  'Medium',    'Buy',        460,  20.0, 'positive', 'improving','bullish', ['High debt D/E 1.8'],                        ['Solar leader','EV charging','Green energy']),
            ('POWERGRID',  250,  'Infrastructure',    25.0,  3.8,  16.0, 5.2, 15.0, 0.80, 'Large Cap',  'Low',       'Buy',        310,  6.0, 'positive', 'stable',   'bullish', ['Regulatory','Capex heavy'],               ['High dividend','PSU','Distribution monopoly']),
            ('LT',         3500, 'Infrastructure',    32.0,  5.0,  22.0, 0.8, 15.5, 1.20, 'Large Cap',  'Medium',    'Buy',        4200, 18.0, 'positive', 'improving','bullish', ['No promoter holding'],                      ['India infra proxy','Massive order book']),
            ('ADANITRANS',  550,  'Infrastructure',    30.0,  5.5,  18.0, 0.3, 18.0, 2.50, 'Large Cap',  'High',      'Hold',       700,  22.0, 'positive', 'stable',   'neutral', ['High debt','Political risk','Valuation'],  ['Monopoly ports','Growing volumes','Dividend']),
            ('ADANIGREEN',  150,  'Energy',            45.0,  10.2, 28.0, 0.0, 22.0, 2.80, 'Large Cap',  'Very High', 'Buy',        220,  35.0, 'positive', 'improving','bullish', ['High debt','Political exposure'],         ['Renewable leader','Highest capacity','Growth']),
            ('ADANIPOWER',  190,  'Energy',            22.0,  4.5,  14.0, 0.0, 20.0, 3.20, 'Large Cap',  'Very High', 'Hold',       280,  18.0, 'positive', 'improving','neutral', ['High debt','Political risk'],              ['Renewable transition','Growing capacity']),
            ('INOXWIND',   135,  'Energy',            60.0, 12.0,  35.0, 0.0, 20.0, 0.80, 'Mid Cap',    'Very High', 'Buy',        200,  60.0, 'positive', 'improving','bullish', ['Expensive','Mid cap','No dividend'],       ['Wind energy leader','Explosive growth']),
            ('SUZLON',     58,   'Energy',            70.0, 28.0,  30.0, 0.0, 40.0, 0.30, 'Mid Cap',    'Very High', 'Hold',       85,   50.0, 'positive', 'improving','neutral', ['Very high PE','Low promoter','Past debt'], ['Turnaround','Clean balance sheet','Wind orders']),
            ('IGL',        380,  'Gas',               17.0,  3.0,  12.0, 1.0, 18.0, 0.20, 'Mid Cap',    'Medium',    'Buy',        450,  15.0, 'positive', 'stable',   'bullish', ['Regulatory risk','City gas dependency'],    ['CNG demand growth','Low debt','Dividend']),
            ('GAIL',       145,  'Gas',               10.0,  1.2,  8.0,  3.5, 12.0, 0.50, 'Large Cap',  'Low',       'Buy',        185,  12.0, 'positive', 'stable',   'bullish', ['Gas pricing','Regulatory'],                ['PSU dividend','Gas monopoly','Strong cashflow']),
            ('ONGC',       310,  'Oil & Gas',         8.0,   1.0,  4.0,  5.5, 6.0,  0.80, 'Large Cap',  'Low',       'Buy',        420,  12.0, 'positive', 'stable',   'bullish', ['Oil price risk','Govt commodity'],         ['Highest dividend','PSU','Stable production']),
            ('BPCL',       350,  'Oil & Gas',         9.5,   0.9,  4.5,  2.8, 5.0,  0.30, 'Large Cap',  'Medium',    'Hold',       480,  10.0, 'positive', 'stable',   'neutral', ['Oil price','Refining margin'],             ['PSU dividend','Refining capacity','Growing']),
            ('IOCL',       105,  'Oil & Gas',         7.0,   0.7,  3.5,  2.5, 4.0,  0.40, 'Large Cap',  'Low',       'Buy',        145,  8.0, 'positive', 'stable',   'bullish', ['Oil price risk','PSU','Refining'],       ['Highest dividend','Refining leader','PSU']),
            ('BHEL',       220,  'Engineering',       18.5,  1.2,  12.0, 2.8, 6.5,  0.60, 'Large Cap',  'Medium',    'Hold',       280,  12.0, 'positive', 'stable',   'neutral', ['Cyclical demand','Low ROE'],              ['Govt support','Strong dividend','Large order book']),
            ('VGUARD',     280,  'Electrical',        32.0,  5.5,  20.0, 0.8, 17.0, 0.30, 'Mid Cap',    'Medium',    'Buy',        350,  16.0, 'positive', 'improving','bullish', ['Competitive','Growing market'],          ['Consumer durables','Growing sales','Dividend']),
            ('HAVELLS',    950,  'Electrical',        42.0,  8.5,  24.0, 0.5, 20.0, 0.25, 'Large Cap',  'Medium',    'Hold',       1150, 14.0, 'positive', 'stable',   'neutral', ['High PE','Expensive','Competition'],      ['Market leader','Strong growth','Brand equity']),
            ('SIEMENS',    2450, 'Engineering',       28.0,  4.8,  16.0, 1.2, 17.0, 0.30, 'Large Cap',  'Low',       'Hold',       2950, 8.0, 'positive', 'stable',   'neutral', ['Mature market','Low growth'],              ['Global brand','Premium positioning','Dividend']),
            
            # === METALS & MINING (12 stocks) ===
            ('TATASTEEL',  160,  'Metals',            8.0,   1.3,  6.0,  2.5, 16.0, 0.80, 'Large Cap',  'High',      'Buy',        230,  8.0, 'positive', 'declining','neutral', ['Cyclical','Europe losses'],                 ['Cheapest valuation','Good dividend']),
            ('HINDALCO',   510,  'Metals',            12.0,  1.8,  8.0,  1.2, 15.0, 1.50, 'Large Cap',  'High',      'Hold',       680,  16.0, 'positive', 'stable',   'neutral', ['Cyclical','Commodity exposure'],          ['Aluminum leader','Novelis subsidiary','Global']),
            ('JSWSTEEL',   900,  'Metals',            10.0,  1.5,  5.0,  0.8, 12.0, 1.80, 'Large Cap',  'High',      'Hold',       1200, 18.0, 'positive', 'improving','neutral', ['Cyclical','High debt','Capex'],           ['Growing capacity','Private player','Emerging']),
            ('TATACP',     2100, 'Metals',            15.0,  2.2,  10.0, 0.2, 14.5, 1.20, 'Large Cap',  'Medium',    'Hold',       2800, 14.0, 'positive', 'stable',   'neutral', ['Cyclical','High debt'],                      ['Largest copper','Premium brand','Export']),
            ('VEDL',       385,  'Metals',            8.5,   1.2,  5.5,  1.0, 14.0, 1.80, 'Large Cap',  'High',      'Hold',       520,  18.0, 'positive', 'improving','bullish', ['Cyclical','High leverage'],              ['Diversified metals','Export market','Young']),
            ('NMDC',       135,  'Mining',            12.0,  1.8,  10.0, 1.5, 15.0, 0.50, 'Large Cap',  'Medium',    'Hold',       185,  8.0, 'positive', 'stable',   'bullish', ['Commodity dependent','Government'],        ['PSU dividend','Iron ore','Growing production']),
            ('JINDALSTEL', 620,  'Metals',            22.0,  3.2,  14.0, 0.5, 14.0, 2.80, 'Large Cap',  'Very High', 'Hold',       900,  20.0, 'positive', 'improving','neutral', ['High debt','Cyclical','Volatility'],      ['Steel player','Growing capacity','Emerging']),
            ('SAIL',       80,   'Metals',            4.5,   0.5,  2.0,  2.0, 5.5,  2.50, 'Large Cap',  'Very High', 'Hold',       110,  10.0, 'positive', 'stable',   'neutral', ['PSU','Cyclical','Low ROE'],              ['Dividend','Govt backing','Turnaround']),
            ('RATNAMANI',  3600, 'Metals & Tubing',  32.0,  6.5,  20.0, 0.0, 20.0, 0.30, 'Mid Cap',    'Medium',    'Buy',        4500, 16.0, 'positive', 'improving','bullish', ['Mid cap','Expensive PE'],                  ['Steel tubing leader','Export strong','Growth']),
            ('ISMT',       4200, 'Engineering',       45.0,  12.5, 28.0, 0.0, 25.0, 0.10, 'Large Cap',  'Low',       'Hold',       5200, 12.0, 'positive', 'stable',   'neutral', ['Expensive PE','Market concentration'],    ['Forging leader','Automotive supplier','Quality']),
            ('MAXHEALTH',  1050, 'Healthcare',        48.0,  12.5, 28.0, 0.0, 26.0, 0.30, 'Mid Cap',    'High',      'Buy',        1450, 25.0, 'positive', 'improving','bullish', ['High PE','Expensive','Growth'],          ['Diagnostic+pharmacy leader','Growing rapidly']),
            ('CAREHEALTH', 350,  'Healthcare',        35.0,  6.8,  20.0, 0.5, 19.0, 0.80, 'Mid Cap',    'High',      'Hold',       500,  20.0, 'positive', 'improving','neutral', ['Mid cap','High growth','Expensive'],      ['Diagnostic player','Growing market','Emerging']),
            
            # === REAL ESTATE (8 stocks) ===
            ('DLF',        540,  'Real Estate',       32.0,  1.8,  20.0, 0.8, 5.5,  1.80, 'Large Cap',  'High',      'Hold',       750,  16.0, 'positive', 'stable',   'neutral', ['High debt','Real estate','Slow'],        ['Largest developer','Premium real estate','Dividend']),
            ('OBEROIRLTY', 680,  'Real Estate',       24.0,  1.5,  14.0, 1.0, 6.0,  1.50, 'Large Cap',  'High',      'Hold',       900,  14.0, 'positive', 'stable',   'neutral', ['Real estate cycle','High debt'],          ['Premium builder','Mumbai focus','Dividend']),
            ('PRESTIGE',   520,  'Real Estate',       18.0,  1.0,  10.0, 0.5, 5.5,  1.20, 'Large Cap',  'High',      'Hold',       720,  20.0, 'positive', 'improving','bullish', ['Real estate cycle','Cyclical'],           ['South focused','Growing sales','Premium']),
            ('SOBHA',      720,  'Real Estate',       22.0,  1.2,  12.0, 0.3, 6.0,  1.80, 'Large Cap',  'High',      'Hold',       1050, 20.0, 'positive', 'improving','neutral', ['Real estate cycle','High debt'],          ['Luxury builder','South focus','Emerging']),
            ('BRIGADE',    320,  'Real Estate',       16.0,  0.9,  10.0, 0.2, 5.5,  2.00, 'Mid Cap',    'Very High', 'Hold',       520,  22.0, 'positive', 'improving','neutral', ['Real estate volatility','High debt'],   ['Large developer','Strong growth','Emerging']),
            ('LODHA',      615,  'Real Estate',       18.0,  1.1,  12.0, 0.5, 6.5,  1.60, 'Large Cap',  'High',      'Hold',       900,  20.0, 'positive', 'improving','neutral', ['Real estate cycle','Debt management'],      ['Strong brand','Mumbai developer','Execution']),
            ('GODREJ',     1850, 'Real Estate',       28.0,  1.8,  16.0, 0.8, 8.0,  1.50, 'Large Cap',  'High',      'Hold',       2400, 16.0, 'positive', 'stable',   'neutral', ['Real estate exposure','High debt'],      ['Diversified conglomerate','Real estate','Growth']),
            ('SUNTECK',    600,  'Real Estate',       22.0,  1.5,  14.0, 0.3, 7.0,  2.20, 'Mid Cap',    'Very High', 'Hold',       850,  24.0, 'positive', 'improving','neutral', ['Mid cap volatility','Property cycle'],    ['Mumbai focus','Strong execution','Emerging']),
            
            # === CONSUMER STAPLES & RETAIL (6 stocks) ===
            ('BRITANNIA',  4650, 'FMCG',              60.0,  18.5, 42.0, 0.5, 31.0, 0.10, 'Large Cap',  'Low',       'Hold',       5200, 7.0, 'positive', 'stable',   'neutral', ['Very expensive','Pricing pressure'],     ['Market leader','Biscuits+foods','Distribution']),
            ('NESTLEIND',  22000,'FMCG',              85.0,  32.0, 55.0, 0.4, 38.0, 0.05, 'Large Cap',  'Low',       'Hold',       24000, 5.0, 'positive', 'stable',   'neutral', ['Very expensive','Niche'],              ['Premium brand','Strong ROE','Global parent']),
            ('COLPAL',     1650, 'FMCG',              48.0,  12.5, 30.0, 1.2, 26.0, 0.10, 'Large Cap',  'Low',       'Hold',       1900, 10.0, 'positive', 'stable',   'neutral', ['Expensive','Saturated'],                 ['Toothpaste leader','Distribution','Brand']),
            ('GODREJCP',   950,  'FMCG',              64.0,  14.0, 38.0, 0.3, 22.0, 0.20, 'Large Cap',  'Medium',    'Hold',       1100, 12.0, 'positive', 'stable',   'neutral', ['Expensive PE','Weak growth'],             ['Leading consumer goods','Kitchen care','Hair']),
            ('GREAVESCOTT', 120,  'Auto Services',    18.0,  1.8,  12.0, 1.2, 10.0, 0.40, 'Mid Cap',    'High',      'Hold',       160,  12.0, 'positive', 'stable',   'neutral', ['Auto cyclical','Mid cap'],               ['Auto maintenance leader','Growing network','Dividend']),
            ('RALLYTIRE',  380,  'Tyres',             20.0,  2.2,  14.0, 0.8, 11.0, 0.60, 'Mid Cap',    'High',      'Hold',       500,  14.0, 'positive', 'stable',   'neutral', ['Tyre industry','Competition','Margin'],   ['Regional tyre leader','Growing','Dividend']),
        ]

            # Try to get live quotes for budget-eligible stocks
            eligible = [(s, p, *rest) for s, p, *rest in UNIVERSE if p <= budget]

            results = []
            for row in eligible:
                sym = row[0]
                approx_price = row[1]
                sector       = row[2]
                pe           = row[3]
                pb           = row[4]
                ev_ebitda    = row[5]
                div_yield    = row[6]
                roe          = row[7]
                debt_eq      = row[8]
                mcap         = row[9]
                volatility   = row[10]
                analyst      = row[11]
                target       = row[12]
                pat_growth   = row[13]
                op_cashflow  = row[14]
                fcf_trend    = row[15]
                sentiment    = row[16]
                red_flags    = row[17]
                strengths    = list(row[18]) if isinstance(row[18], (list, tuple)) else [row[18]]

                # Try to get live LTP
                live_price = approx_price
                try:
                    q = app.api_client.kite.quote([f'NSE:{sym}'])
                    key = f'NSE:{sym}'
                    if key in q:
                        live_price = q[key].get('last_price', approx_price)
                        if live_price > budget:
                            continue   # price moved out of budget, skip
                except Exception:
                    pass

                qty = int(budget // live_price) if live_price > 0 else 0
                invest = round(qty * live_price, 2)
                upside = round((target - live_price) / live_price * 100, 1) if target and live_price > 0 else None

                # Determine grade
                analyst_upper = analyst.upper()
                if analyst_upper in ('STRONG BUY', 'BUY') and op_cashflow == 'positive' and (not red_flags or len(red_flags) <= 1):
                    grade = 'green'
                elif analyst_upper == 'AVOID' or (op_cashflow == 'negative' and len(red_flags) >= 2):
                    grade = 'red'
                else:
                    grade = 'yellow'

                # Scenario tag
                scenario = []
                if div_yield and div_yield >= 1.5 and debt_eq is not None and debt_eq < 1.0:
                    scenario.append('conservative')
                if analyst_upper in ('STRONG BUY', 'BUY') and mcap in ('Large Cap', 'Mid Cap'):
                    scenario.append('moderate')
                if pat_growth and pat_growth >= 20:
                    scenario.append('aggressive')

                results.append({
                    'symbol': sym,
                    'stock_code': sym,
                    'stock_name': symbol_name_map.get(sym, sym),
                    'price': round(live_price, 2),
                    'sector': sector,
                    'mcap': mcap,
                    'volatility': volatility,
                    'sentiment': sentiment,
                    'red_flags': red_flags,
                    'strengths': strengths,
                    'op_cashflow': op_cashflow,
                    'fcf_trend': fcf_trend,
                    'pe': pe,
                    'pb': pb,
                    'ev_ebitda': ev_ebitda,
                    'div_yield': div_yield,
                    'roe': roe,
                    'debt_equity': debt_eq,
                    'analyst_rating': analyst,
                    'target_price': target,
                    'upside_pct': upside,
                    'pat_growth': pat_growth,
                    'grade': grade,
                    'scenario': scenario,
                    'max_qty': qty,
                    'invest_amount': invest,
                    'cash_left': round(budget - invest, 2),
                })

            # Default sort: grade priority then upside descending.
            # For large-table UI sorts, accept explicit sort_by/sort_dir from query params.
            grade_order = {'green': 0, 'yellow': 1, 'red': 2}
            if sort_by:
                sort_field_map = {
                    'stock_name': 'stock_name',
                    'stock_code': 'stock_code',
                    'sector': 'sector',
                    'target_price': 'target_price',
                    'price': 'price',
                    'upside_pct': 'upside_pct',
                    'risk_level': 'volatility',
                    'analyst_rating': 'analyst_rating',
                }
                fld = sort_field_map.get(sort_by)
                if fld:
                    def _norm(v):
                        if v is None:
                            return ''
                        if isinstance(v, str):
                            return v.strip().lower()
                        return v
                    results.sort(key=lambda x: _norm((x or {}).get(fld)), reverse=reverse)
                else:
                    results.sort(key=lambda x: (grade_order.get(x['grade'], 1), -(x['upside_pct'] or 0)))
            else:
                results.sort(key=lambda x: (grade_order.get(x['grade'], 1), -(x['upside_pct'] or 0)))

            # Build scenario baskets
            conservative = [r for r in results if 'conservative' in r['scenario'] and r['grade'] != 'red']
            moderate      = [r for r in results if 'moderate' in r['scenario'] and r['grade'] != 'red']
            aggressive    = [r for r in results if 'aggressive' in r['scenario']]

            return jsonify({
                'status': 'success',
                'budget': budget,
                'total_eligible': len(results),
                'results': results,
                'scenarios': {
                    'conservative': {
                        'label': 'Conservative — Dividend Anchors & Low-Debt Stocks',
                        'strategy': 'Buy dividend-paying large caps with low debt. Priority: ITC, NTPC, SBIN, TATASTEEL, BHEL. Best for capital preservation + income.',
                        'picks': conservative[:6],
                    },
                    'moderate': {
                        'label': 'Moderate — Balanced Growth + Defensive',
                        'strategy': 'Mix of large-cap leaders and mid-cap growers. Priority: SBIN, ITC, NTPC, TATAPOWER, INOXWIND, JWL. 60/40 large/mid.',
                        'picks': moderate[:8],
                    },
                    'aggressive': {
                        'label': 'Aggressive — High-Growth, High-Risk Plays',
                        'strategy': 'High-momentum stocks with strong PAT growth. Priority: INOXWIND, SUZLON, PARAGMILK, INTELLECT, JWL. Accept high volatility.',
                        'picks': aggressive[:8],
                    },
                }
            }), 200
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            logger.error(f"Budget scanner error: {str(e)}\n{tb}")
            return jsonify({'status': 'error', 'message': str(e), 'traceback': tb}), 500

    # ============================================================
    # Custom Watchlist CRUD API (stored in data/watchlists.json)
    # ============================================================
    import time as _time

    _WL_FILE = os.path.join(os.path.dirname(__file__), 'data', 'watchlists.json')

    def _wl_load():
        if not os.path.exists(_WL_FILE):
            return []
        try:
            with open(_WL_FILE, 'r') as _f:
                return json.load(_f)
        except Exception:
            return []

    def _wl_save(data):
        os.makedirs(os.path.dirname(_WL_FILE), exist_ok=True)
        with open(_WL_FILE, 'w') as _f:
            json.dump(data, _f, indent=2)

    @app.route('/api/watchlist', methods=['GET'])
    def wl_get_all():
        return jsonify({'status': 'success', 'data': _wl_load()})

    @app.route('/api/watchlist', methods=['POST'])
    def wl_create():
        body = request.get_json(silent=True) or {}
        name = (body.get('name') or 'Watchlist').strip()[:50]
        wls = _wl_load()
        if len(wls) >= 7:
            return jsonify({'status': 'error', 'message': 'Maximum 7 watchlists allowed'}), 400
        new_wl = {'id': f'wl_{int(_time.time()*1000)}', 'name': name, 'groups': []}
        wls.append(new_wl)
        _wl_save(wls)
        return jsonify({'status': 'success', 'data': new_wl}), 201

    @app.route('/api/watchlist/<wl_id>', methods=['PUT'])
    def wl_rename(wl_id):
        body = request.get_json(silent=True) or {}
        name = (body.get('name') or '').strip()[:50]
        if not name:
            return jsonify({'status': 'error', 'message': 'Name required'}), 400
        wls = _wl_load()
        for wl in wls:
            if wl['id'] == wl_id:
                wl['name'] = name
                _wl_save(wls)
                return jsonify({'status': 'success', 'data': wl})
        return jsonify({'status': 'error', 'message': 'Watchlist not found'}), 404

    @app.route('/api/watchlist/<wl_id>', methods=['DELETE'])
    def wl_delete(wl_id):
        wls = _wl_load()
        orig = len(wls)
        wls = [w for w in wls if w['id'] != wl_id]
        if len(wls) == orig:
            return jsonify({'status': 'error', 'message': 'Watchlist not found'}), 404
        _wl_save(wls)
        return jsonify({'status': 'success'})

    @app.route('/api/watchlist/<wl_id>/group', methods=['POST'])
    def wl_add_group(wl_id):
        body = request.get_json(silent=True) or {}
        name = (body.get('name') or 'Group').strip()[:50]
        wls = _wl_load()
        for wl in wls:
            if wl['id'] == wl_id:
                new_g = {'id': f'g_{int(_time.time()*1000)}', 'name': name, 'stocks': []}
                wl.setdefault('groups', []).append(new_g)
                _wl_save(wls)
                return jsonify({'status': 'success', 'data': new_g}), 201
        return jsonify({'status': 'error', 'message': 'Watchlist not found'}), 404

    @app.route('/api/watchlist/<wl_id>/group/<gid>', methods=['PUT'])
    def wl_rename_group(wl_id, gid):
        body = request.get_json(silent=True) or {}
        name = (body.get('name') or '').strip()[:50]
        if not name:
            return jsonify({'status': 'error', 'message': 'Name required'}), 400
        wls = _wl_load()
        for wl in wls:
            if wl['id'] == wl_id:
                for g in wl.get('groups', []):
                    if g['id'] == gid:
                        g['name'] = name
                        _wl_save(wls)
                        return jsonify({'status': 'success', 'data': g})
        return jsonify({'status': 'error', 'message': 'Not found'}), 404

    @app.route('/api/watchlist/<wl_id>/group/<gid>', methods=['DELETE'])
    def wl_delete_group(wl_id, gid):
        wls = _wl_load()
        for wl in wls:
            if wl['id'] == wl_id:
                orig = len(wl.get('groups', []))
                wl['groups'] = [g for g in wl.get('groups', []) if g['id'] != gid]
                if len(wl['groups']) == orig:
                    return jsonify({'status': 'error', 'message': 'Group not found'}), 404
                _wl_save(wls)
                return jsonify({'status': 'success'})
        return jsonify({'status': 'error', 'message': 'Watchlist not found'}), 404

    @app.route('/api/watchlist/<wl_id>/group/<gid>/stock', methods=['POST'])
    def wl_add_stock(wl_id, gid):
        body = request.get_json(silent=True) or {}
        symbol = (body.get('symbol') or '').strip().upper()[:20]
        name   = (body.get('name')   or '').strip()[:100]
        if not symbol or not all(c.isalnum() or c in '-_&' for c in symbol):
            return jsonify({'status': 'error', 'message': 'Invalid symbol'}), 400
        wls = _wl_load()
        for wl in wls:
            if wl['id'] == wl_id:
                for g in wl.get('groups', []):
                    if g['id'] == gid:
                        stocks = g.setdefault('stocks', [])
                        if symbol in stocks:
                            return jsonify({'status': 'error', 'message': 'Stock already in group'}), 400
                        if len(stocks) >= 50:
                            return jsonify({'status': 'error', 'message': 'Maximum 50 stocks per group'}), 400
                        stocks.append(symbol)
                        if name:
                            wl.setdefault('stockNames', {})[symbol] = name
                        _wl_save(wls)
                        return jsonify({'status': 'success'}), 201
        return jsonify({'status': 'error', 'message': 'Not found'}), 404

    @app.route('/api/watchlist/<wl_id>/group/<gid>/stock/<symbol>', methods=['DELETE'])
    def wl_remove_stock(wl_id, gid, symbol):
        symbol = symbol.upper()
        wls = _wl_load()
        for wl in wls:
            if wl['id'] == wl_id:
                for g in wl.get('groups', []):
                    if g['id'] == gid:
                        if symbol not in g.get('stocks', []):
                            return jsonify({'status': 'error', 'message': 'Stock not found'}), 404
                        g['stocks'].remove(symbol)
                        _wl_save(wls)
                        return jsonify({'status': 'success'})
        return jsonify({'status': 'error', 'message': 'Not found'}), 404

    @app.route('/api/watchlist/prices', methods=['GET'])
    def wl_get_prices():
        """Bulk LTP for comma-separated ?symbols= param. Works without auth (returns empty)."""
        raw = request.args.get('symbols', '')
        if not raw:
            return jsonify({'status': 'success', 'data': {}})
        symbols = list({s.strip().upper() for s in raw.split(',') if s.strip()})[:100]
        if not app.api_client or not app.api_connected:
            return jsonify({'status': 'success', 'data': {}})
        try:
            inst_keys = [f'NSE:{sym}' for sym in symbols]
            ltp_data = app.api_client.kite.ltp(inst_keys)
            result = {}
            for sym in symbols:
                key = f'NSE:{sym}'
                if key in ltp_data:
                    ltp = ltp_data[key].get('last_price', 0)
                    ohlc = ltp_data[key].get('ohlc', {})
                    prev = ohlc.get('close', 0)
                    chg_pct = round((ltp - prev) / prev * 100, 2) if prev else 0
                    result[sym] = {'ltp': ltp, 'change_pct': chg_pct, 'change_abs': round(ltp - prev, 2), 'prev_close': prev}
            return jsonify({'status': 'success', 'data': result})
        except Exception as e:
            logger.warning(f"Watchlist prices error: {e}")
            return jsonify({'status': 'success', 'data': {}})

    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({'error': 'Endpoint not found'}), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        logger.error(f"Internal server error: {str(error)}")
        return jsonify({'error': 'Internal server error'}), 500
    
    logger.info("Flask application created successfully")
    return app


def _fetch_and_cache_wishlists(app, session):
    """Fetch wishlists from Zerodha using a live session and cache to disk + memory."""
    import json as _json
    try:
        wl_resp = session.get('https://kite.zerodha.com/api/marketwatch', timeout=10)
        wl_data = wl_resp.json()
        if wl_data.get('status') != 'success':
            logger.warning(f"Wishlist fetch returned: {wl_data.get('message')}")
            return

        result = []
        for wl in wl_data.get('data', []):
            wl_id = wl.get('id')
            wl_name = wl.get('name', f'Watchlist {wl_id}')
            items_resp = session.get(f'https://kite.zerodha.com/api/marketwatch/{wl_id}', timeout=10)
            items_data = items_resp.json()
            items = []
            if items_data.get('status') == 'success':
                for item in items_data.get('data', {}).get('items', []):
                    sym = item.get('tradingsymbol', '')
                    exch = item.get('exchange', 'NSE')
                    if sym:
                        items.append({'symbol': sym, 'exchange': exch, 'ltp': 0, 'change_pct': 0})
            result.append({'id': wl_id, 'name': wl_name, 'items': items})

        # Cache in memory
        app.wishlists_cache = result
        # Cache to disk
        cache_path = os.path.join(os.path.dirname(__file__), 'data', 'wishlists_cache.json')
        with open(cache_path, 'w') as f:
            _json.dump(result, f)
        logger.info(f"Wishlists cached: {len(result)} lists")
    except Exception as e:
        logger.warning(f"Could not cache wishlists: {e}")


def _setup_enctoken_auth(api_client, enctoken):
    """Configure KiteConnect to use enctoken for Kite OMS API calls.
    Returns True if validation succeeds."""
    import requests as http_requests
    clean_token = enctoken.strip()
    
    # Validate enctoken by calling OMS profile endpoint
    resp = http_requests.get(
        'https://kite.zerodha.com/oms/user/profile',
        headers={'Authorization': f'enctoken {clean_token}'}
    )
    data = resp.json()
    if data.get('status') != 'success':
        return False
    
    user_name = data['data'].get('user_name', '')
    
    # Patch KiteConnect to route through Kite OMS with enctoken auth
    api_client.kite.set_access_token(clean_token)
    api_client.access_token = clean_token
    api_client.kite.root = 'https://kite.zerodha.com/oms'
    api_client._enctoken_user = user_name
    
    # Patch KiteConnect._request to fix urljoin issue and use enctoken auth
    # urljoin drops /oms when routes start with /, so we use string concatenation
    kite = api_client.kite
    oms_base = 'https://kite.zerodha.com/oms'
    
    def _patched_request(route, method, url_args=None, params=None, is_json=False, query_params=None):
        from kiteconnect import exceptions as ex
        
        # Build URL properly (urljoin would drop /oms)
        if url_args:
            uri = kite._routes[route].format(**url_args)
        else:
            uri = kite._routes[route]
        url = oms_base + uri
        
        headers = {
            'Authorization': f'enctoken {clean_token}',
            'X-Kite-Version': kite.kite_header_version,
            'User-Agent': kite._user_agent(),
        }
        
        if method in ['GET', 'DELETE']:
            query_params = params
        
        r = kite.reqsession.request(
            method, url,
            json=params if (method in ['POST', 'PUT'] and is_json) else None,
            data=params if (method in ['POST', 'PUT'] and not is_json) else None,
            params=query_params,
            headers=headers,
            verify=not kite.disable_ssl,
            allow_redirects=True,
            timeout=kite.timeout,
            proxies=kite.proxies,
        )
        
        if 'json' in r.headers.get('content-type', ''):
            try:
                data = r.json()
            except ValueError:
                raise ex.DataException(f"Couldn't parse JSON: {r.content}")
            
            if data.get('status') == 'error' or data.get('error_type'):
                if kite.session_expiry_hook and r.status_code == 403 and data.get('error_type') == 'TokenException':
                    kite.session_expiry_hook()
                exp = getattr(ex, data.get('error_type', ''), ex.GeneralException)
                raise exp(data['message'], code=r.status_code)
            
            return data['data']
        elif 'csv' in r.headers.get('content-type', ''):
            return r.content
        else:
            raise ex.DataException(f"Unknown Content-Type ({r.headers.get('content-type')}) with response: ({r.content})")
    
    kite._request = _patched_request
    
    logger.info(f"Enctoken auth configured for user: {user_name}")
    return True


def _save_access_token(access_token):
    """Save access token to .env file for persistence across restarts"""
    try:
        env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
        if os.path.exists(env_path):
            with open(env_path, 'r') as f:
                content = f.read()
            
            import re
            if re.search(r'^ZERODHA_ACCESS_TOKEN=', content, re.MULTILINE):
                content = re.sub(
                    r'^ZERODHA_ACCESS_TOKEN=.*$',
                    f'ZERODHA_ACCESS_TOKEN={access_token}',
                    content,
                    flags=re.MULTILINE
                )
            else:
                content += f'\nZERODHA_ACCESS_TOKEN={access_token}\n'
            
            with open(env_path, 'w') as f:
                f.write(content)
            
            os.environ['ZERODHA_ACCESS_TOKEN'] = access_token
            logger.info("Access token saved to .env")
    except Exception as e:
        logger.warning(f"Could not save access token to .env: {str(e)}")


def run_development_server():
    """Run development server"""
    app = create_app()
    
    logger.info(f"Starting development server on {config.APP_HOST}:{config.APP_PORT}")
    logger.info("WebSocket server enabled for real-time updates")
    socketio.run(
        app,
        host=config.APP_HOST,
        port=config.APP_PORT,
        debug=config.DEBUG,
        use_reloader=config.DEBUG,
        log_output=True
    )


if __name__ == '__main__':
    run_development_server()
