# Zerodha Algorithm Trading Agent

An intelligent AI-powered trading agent for Zerodha that provides real-time stock analysis, pattern recognition, buy/sell recommendations, and portfolio optimization.

## 🎯 Features

- **Real-time Stock Scanning**: Scan NSE/BSE stocks for trading opportunities
- **Pattern Recognition**: Identify technical chart patterns and trends
- **Technical Indicators**: RSI, MACD, Bollinger Bands, Moving Averages
- **Portfolio Analysis**: Track holdings, P&L, and risk metrics
- **AI Recommendations**: Get buy/sell signals with confidence scores
- **Visual Dashboard**: Interactive web interface for decision-making
- **Risk Management**: Automatic stop-loss and profit-taking levels
- **Zerodha Integration**: Direct API integration for live data and trading

## 📋 Prerequisites

- Python 3.10 or higher
- Zerodha Kite API credentials
- PostgreSQL or SQLite (database)
- Redis (optional, for caching)

## 🚀 Quick Start

### 1. Clone and Navigate
```bash
cd d:\Project\Zerodha_Algo_Project
```

### 2. Create Virtual Environment
```bash
python -m venv venv
.\venv\Scripts\activate  # Windows
# or
source venv/bin/activate  # Linux/Mac
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Setup Configuration
```bash
# Copy the example env file
cp .env.example .env

# Edit .env with your Zerodha API credentials
# ZERODHA_API_KEY=your_key
# ZERODHA_API_SECRET=your_secret
```

### 5. Initialize Database
```bash
python -c "from src.utils.database import DatabaseManager; from config import config; db = DatabaseManager(config.SQLALCHEMY_DATABASE_URI); db.init_db()"
```

### 6. Run Application
```bash
python main.py
```

The application will start on `http://localhost:5000`

## Free Render hosting: public analysis only

`render.yaml` deploys the separate `analysis_wsgi.py` application, not the trading
application. It exposes only the Algo Trading page, analysis API, health check,
and required static files. Broker login, orders, scanners, and WebSockets are not
available. No Redis, broker credentials, or database are needed. Do not configure
broker secrets on this service. This configuration has not been validated on
Render or security-audited; review it before public exposure.

1. Create a sanitized GitHub repository and upload the project. Exclude `.env*`,
   encryption keys, credentials, virtual environments, databases, logs and
   session cookies. Review the files before uploading; ignore rules do not remove
   files already tracked.
2. Sign in to [Render](https://render.com/), choose **New → Blueprint**, and
   connect the repository. Review and deploy the free `myalgoview` service.
3. Open the HTTPS `onrender.com` address assigned by Render. Its root redirects
   to the analysis page; the precise hostname depends on availability.
4. Verify analysis with a stock symbol and confirm `/login` and order endpoints
   return 404. Market data availability depends on Yahoo Finance.

Free Render services sleep after inactivity and can take time to wake. They have
limited resources and no persistent disk; Render recommends against using them
for production. Usage beyond included limits can lead to charges or suspension.
See [Render's free-tier limits](https://render.com/docs/free). The Duck DNS
hostname is not needed for the provided `onrender.com` URL.

## Linux VPS: public analysis, private trading

The VPS configuration in `deploy/` is for **one private trading operator**. Only the Algo Trading page, analysis API and static assets are public; every other path, including broker login, orders and WebSocket connections, requires a separate Nginx Basic Auth password as well as application login. Do not share that password or use this configuration for multiple trading users: the broker client is shared within the application process. Keep Gunicorn and Redis inaccessible from the internet. This setup is not a substitute for a security review or testing on the target server.

The existing Docker Compose configuration is not the supported deployment path for this setup; do not expose it directly to the internet.

### 1. Prepare the server

On a dedicated Ubuntu VPS, point the domain's DNS to the VPS and permit ports 80 and 443. Restrict SSH to trusted addresses where possible; do not expose ports 5000 or 6379. Install Python 3.11 with `venv`, build tools, Nginx, Redis, Certbot and `apache2-utils` using your distribution's package manager. Confirm Redis listens only on localhost.

Transfer a sanitized copy of the project to `/opt/algotrade`. **Do not upload** `.env*`, `.encryption_key`, `secrets.json`, SSH keys, virtual environments, databases, session cookies or logs from your computer. Provision new secrets on the VPS; never commit them or include them in an image.

Create a dedicated `algotrade` system user and prepare the service directories and dependencies:

```bash
sudo useradd --system --home /opt/algotrade --shell /usr/sbin/nologin algotrade
sudo mkdir -p /opt/algotrade/data /opt/algotrade/logs /opt/algotrade/static/data
sudo chown -R algotrade:algotrade /opt/algotrade/data /opt/algotrade/logs /opt/algotrade/static/data
sudo python3.11 -m venv /opt/algotrade/.venv
sudo /opt/algotrade/.venv/bin/python -m pip install -r /opt/algotrade/requirements.txt
sudo systemctl enable --now redis-server
```

Keep application code and the virtual environment owned by an administrator, not writable by the service user. The listed directories must exist before starting the service; they hold the database, sensitive session cookies, logs and the refreshed stock list. Back them up securely. Redis holds server-side sessions; a Redis restart can require users to log in again.

### 2. Configure secrets and private access

Copy `deploy/algotrade.env.example` to `/etc/algotrade.env`, owned by root with mode `0600`. Generate a unique `SECRET_KEY` of at least 32 characters using `openssl rand -hex 32`, and set `APP_PUBLIC_ORIGIN` to the exact HTTPS origin, for example `https://trade.example.com`, without a trailing path. Configure Zerodha credentials, SMTP with STARTTLS, and Twilio SMS credentials privately in this file. `TWILIO_MESSAGING_SERVICE_SID` can be used instead of `TWILIO_FROM_NUMBER`. Email or SMS delivery fails explicitly if its settings are missing. Never paste secrets into tickets, commits or shell commands that are recorded in history.

Create the **separate Nginx password** interactively:

```bash
sudo htpasswd -c /etc/nginx/algotrade.htpasswd YOUR_PRIVATE_USERNAME
sudo chmod 640 /etc/nginx/algotrade.htpasswd
sudo chown root:www-data /etc/nginx/algotrade.htpasswd
```

The login OTP and broker credentials remain separate from this password. Production sessions are stored in local Redis, cookies require HTTPS, and state-changing browser requests must have the configured origin. Production uses real OTP delivery and disables simulated broker integrations.

### 3. Obtain HTTPS and configure Nginx

Create `/var/www/certbot`. Install `deploy/nginx-bootstrap.conf` as an Nginx site, replacing `YOUR_DOMAIN` with the actual domain. Enable the site under `sites-enabled`, ensure no other site claims the domain, run `sudo nginx -t`, and reload Nginx. Then obtain the certificate:

```bash
sudo certbot certonly --webroot -w /var/www/certbot -d YOUR_DOMAIN
```

Replace the bootstrap site with `deploy/nginx.conf`, substituting the same domain in all places. The configuration preserves the HTTP ACME challenge for certificate renewal, protects non-public paths with Basic Auth, limits analysis and OTP requests, and avoids logging URL query strings. Run `sudo nginx -t` and reload Nginx. Test certificate renewal with `sudo certbot renew --dry-run`.

### 4. Start and verify

Install `deploy/algotrade.service` to `/etc/systemd/system/algotrade.service`, then:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now algotrade
sudo systemctl status algotrade
curl -fsS http://127.0.0.1:5000/health
```

From an external browser, check that `https://YOUR_DOMAIN/dashboard/algo-trading` works without a password, while `https://YOUR_DOMAIN/login` prompts for the Nginx password. Check that direct connections to ports 5000 and 6379 fail. Verify SMTP, SMS, WebSocket updates and the selected broker's login in staging before using live credentials; do not place a live order as a deployment test. Follow the broker's current redirect URL and API requirements. If Nginx, Redis or the service is not working, do not bypass the proxy or expose Gunicorn publicly.

## 📁 Project Structure

```
Zerodha_Algo_Project/
├── src/
│   ├── api/                 # Zerodha API integration
│   │   └── zerodha_client.py
│   ├── analysis/            # Technical analysis & pattern recognition
│   ├── scanner/             # Stock scanner module
│   ├── portfolio/           # Portfolio management
│   ├── dashboard/           # Web dashboard backend
│   └── utils/
│       ├── database.py      # Database models
│       └── logger.py        # Logging configuration
├── config/
│   └── config.py            # Configuration management
├── data/                    # Data storage
├── logs/                    # Application logs
├── tests/                   # Unit & integration tests
├── docs/                    # Documentation
├── main.py                  # Application entry point
├── requirements.txt         # Python dependencies
├── .env.example             # Environment variables template
├── .gitignore               # Git ignore rules
√ AGENT_PLAN.md             # Project planning document
└── README.md                # This file
```

## 🔧 Configuration

Edit `.env` file to configure:

```ini
# Zerodha API
ZERODHA_API_KEY=your_api_key
ZERODHA_API_SECRET=your_api_secret

# Database
DB_TYPE=sqlite
SQLITE_DB_PATH=data/trading.db

# Application
APP_PORT=5000
FLASK_ENV=development

# Scanning
SCANNER_INTERVAL=60
MAX_STOCKS_TO_SCAN=500

# Technical Analysis
RSI_PERIOD=14
MACD_FAST=12
MACD_SLOW=26
BB_PERIOD=20

# Risk Management
MAX_POSITION_SIZE=5
STOP_LOSS_PERCENT=2
TARGET_PROFIT_PERCENT=5
```

See `.env.example` for all available options.

## 🔌 API Integration

### Zerodha Authentication

The agent uses Zerodha's Kite API for:
- Real-time price data
- Portfolio holdings
- Order placement & execution
- Historical OHLC data

### First Time Setup

1. Get your API credentials from Zerodha Developer Console
2. Add credentials to `.env` file
3. Run the application - it will prompt for login
4. Complete the authentication flow
5. Access token will be saved automatically

## 📊 Dashboard

Access the web dashboard at `http://localhost:5000`:

- **Portfolio Snapshot**: Current holdings, P&L, risk metrics
- **Top Recommendations**: Buy/Sell suggestions with confidence scores
- **Stock Scanner**: Real-time market scanning results
- **Detailed Analysis**: Technical indicators and patterns
- **Trade Execution**: Place trades directly from the dashboard

The login page also links to Algo Trading for guest stock analysis. Signing in and connecting a broker are still required for orders, positions, and scanners.

### EMA / VWAP strategy

In Algo Trading, select **EMA / VWAP / RVOL / ATR** to analyze completed candles without changing the existing strategies. BUY requires EMA 20 above EMA 50, price above VWAP, and RVOL above 2; SELL requires the opposite trend and VWAP conditions and RVOL above 2. RVOL uses the previous 20 candles, and ATR uses Wilder's 14-period smoothing. Intraday VWAP resets each session; daily and longer timeframes use a 20-candle rolling VWAP. Levels use a 1.5 ATR stop and targets at 2R, 3R, and 5R.

The 40/30/30 trend/VWAP/volume score is rule alignment, not a probability. Exit, re-entry and top-up signals are not configured. This strategy is analysis-only and does not place orders.

Select **Compare both strategies** to evaluate the selected existing mode and the EMA/VWAP strategy on the same completed candles. Enter a maximum budget and a maximum loss per trade. When both signal BUY, the estimate uses the completed close rounded to two decimals and the lower of their two stop prices; quantity is the smaller of the budget and risk limits, capped at 100,000 shares. Disagreement or missing data produces no setup; an agreed SELL is displayed without position sizing.

Algo Trading charts show historical signal changes and highlight a current signal on the latest completed candle. Existing-mode history uses that mode's automatic rules, not the separate backtest's entries and exits; an intraday manual direction is labelled on the latest marker. Comparison history marks only same-candle strategy agreement and does not apply the current budget retrospectively. The latest comparison marker appears only for a valid combined setup. Markers are analysis, not executed orders or proof of historical returns. Charts without an associated signal source do not invent buy/sell markers.

The BUY setup can be reviewed in the existing manual order form. Its stop is an estimate, **not an automatically placed protective order**; fees, price changes, slippage and gaps can cause actual losses to exceed the limit. Indicators do not guarantee success.

## 🤖 How It Works

```
Raw Market Data
     ↓
Stock Scanner (Identify candidates)
     ↓
Pattern Recognition (Analyze technicals)
     ↓
Portfolio Analysis (Check constraints)
     ↓
Signal Fusion (Combine indicators)
     ↓
AI Engine (Generate recommendations)
     ↓
Dashboard Display (Show to user)
     ↓
User Decision & Execution
```

## 📈 Technical Indicators

- **RSI (Relative Strength Index)**: Momentum and overbought/oversold levels
- **MACD**: Trend and momentum confirmation
- **Bollinger Bands**: Volatility and price extremes
- **Moving Averages**: Trend direction (20, 50, 200 periods)
- **Support/Resistance**: Price level analysis
- **Volume**: Trading strength confirmation

## ⚠️ Risk Management

- **Position Sizing**: Limits per stock and sector
- **Stop Loss**: Automatic exit at defined loss level
- **Profit Targets**: Target levels for profit-taking
- **Portfolio Limits**: Concentration and exposure controls
- **Daily Loss Limit**: Maximum daily loss threshold

## 🧪 Testing

```bash
# Run tests
pytest tests/

# Run with coverage
pytest tests/ --cov=src/
```

## 🚢 Production Deployment

For production deployment:

1. Update `.env` with production variables
2. Use PostgreSQL instead of SQLite
3. Setup Redis for caching
4. Use Gunicorn as WSGI server:
   ```bash
   gunicorn -w 4 -b 0.0.0.0:5000 main:app
   ```
5. Setup SSL/TLS certificates
6. Configure firewall rules

## 📝 Implementation Phases

- **Phase 1** ✓ Infrastructure & API setup (Current)
- **Phase 2** (In Progress) Analysis engines & indicators
- **Phase 3** Dashboard UI development
- **Phase 4** Advanced features & backtesting
- **Phase 5** Testing & optimization

## 🐛 Troubleshooting

### API Connection Error
- Check API credentials in `.env`
- Verify internet connection
- Check Zerodha server status

### Database Error
- Ensure database file is writable
- Check database URL in `.env`
- Verify PostgreSQL connection (if using)

### No Stock Data
- Check market hours (9:15 AM - 3:30 PM IST)
- Verify Zerodha connectivity
- Check API rate limits

## 📚 Documentation

- [Agent Plan](AGENT_PLAN.md) - Detailed project planning
- [API Reference](docs/API.md) - API documentation
- [Configuration Guide](docs/CONFIG.md) - Configuration details

## 📧 Support

For issues and questions:
1. Check existing GitHub issues
2. Create a new issue with details
3. Include logs from `logs/trading_agent.log`

## 📄 License

This project is private and for personal use only.

## ⚖️ Disclaimer

This tool is for educational and research purposes. Trading involves risk:
- Past performance is not indicative of future results
- Use appropriate risk management
- Start with small amounts
- Do your own research
- Not financial advice

---

**Last Updated**: 19-Mar-2026
**Status**: Phase 1 - Infrastructure ✓
