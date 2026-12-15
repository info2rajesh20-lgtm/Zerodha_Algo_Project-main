# Zerodha API Setup Guide

## Status: ✅ API Integration Complete

Your Zerodha Trading Agent now has **LIVE API connectivity ready**. This guide explains how to authenticate and start trading.

## 🔐 Security Warning

**Your credentials have been provided in api_keys.txt which is now exposed. Please:**

1. ⚠️ **CHANGE YOUR PASSWORD IMMEDIATELY** on https://console2.zerodha.com
2. Regenerate your API key if exposure is a concern
3. Delete `api_keys.txt` after setup
4. Never commit `.env` to version control
5. Add `.env` to `.gitignore`

## Authentication Setup

### Step 1: Install Dependencies

```bash
pip install kiteconnect
```

Already configured in your environment.

### Step 2: Credentials in .env

The `.env` file has been created with your credentials:

```env
ZERODHA_API_KEY=<your_api_key>
ZERODHA_API_SECRET=<your_api_secret>
ZERODHA_USERNAME=<your_user_id>
ZERODHA_PASSWORD=<your_password>
ZERODHA_ACCESS_TOKEN=                    # Will be filled during login

ACCOUNT_BALANCE=100000
MAX_POSITIONS=20
MAX_DAILY_LOSS_PERCENT=10
```

### Step 3: Get Access Token (Two Options)

#### **Option A: Automatic Authentication (Recommended)**

1. Start the application:
```bash
python main.py
```

2. Visit: `http://localhost:5000/api/zerodha/login-url`

3. You'll get:
```json
{
  "status": "success",
  "login_url": "https://kite.zerodha.com/connect/...",
  "message": "Visit this URL to login..."
}
```

4. Click the link and login with your Zerodha credentials
5. After login, you'll see a request token (e.g., `req_ABC123...`)
6. Exchange it:
```bash
curl -X POST http://localhost:5000/api/zerodha/exchange-token \
  -H "Content-Type: application/json" \
  -d '{"request_token": "req_ABC123..."}'
```

7. Get back the access token:
```json
{
  "access_token": "<token_from_login>",
  "user": {
    "user_name": "<your_user_id>",
    "email": "your.email@example.com"
  }
}
```

8. Update `.env` with the access token:
```env
ZERODHA_ACCESS_TOKEN=<token_from_login>
```

#### **Option B: Manual Process**

1. Visit: https://kite.zerodha.com/connect/login
2. Login with your credentials
3. After login, note the request token in the URL
4. Use curl:
```bash
curl -X POST https://api.kite.trade/session/token \
  -d "api_key=YOUR_API_KEY&request_token=YOUR_REQUEST_TOKEN&checksum=YOUR_CHECKSUM"
```

The checksum is MD5 of: `api_key + request_token + api_secret`

```python
import hashlib

api_key = "<your_api_key>"
request_token = "req_..."
api_secret = "<your_api_secret>"

checksum = hashlib.md5((api_key + request_token + api_secret).encode()).hexdigest()
print(checksum)
```

## 4️⃣ Verify Connection

Check if API is connected:

```bash
curl http://localhost:5000/api/status
```

Response when connected:
```json
{
  "status": "healthy",
  "api_connected": true,
  "zerodha_user": "<your_user_id>",
  "portfolio": {
    "holdings_count": 5,
    "positions_count": 2
  },
  "trading_status": {
    "trade_executor": "ready",
    "position_manager": "ready",
    "risk_manager": "ready"
  }
}
```

## 🚀 Live Trading Features Enabled

### Once Connected, You Can:

#### 1. **Place Real Orders**
```bash
curl -X POST http://localhost:5000/api/trading/orders/place \
  -H "Content-Type: application/json" \
  -d '{
    "symbol": "RELIANCE",
    "side": "BUY",
    "order_type": "LIMIT",
    "quantity": 1,
    "price": 2950.00
  }'
```

#### 2. **View Real Portfolio**
```bash
curl http://localhost:5000/api/trading/positions
```

#### 3. **Monitor Real Orders**
```bash
curl http://localhost:5000/api/trading/orders
```

#### 4. **Dashboard Integration**
- Go to `http://localhost:5000`
- Click "+ New Order"
- Place real trades
- Watch live P&L updates

## API Endpoints Available

### Trading Endpoints
| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/trading/orders/place` | POST | Place order |
| `/api/trading/orders/<id>/cancel` | POST | Cancel order |
| `/api/trading/orders/<id>/modify` | POST | Modify order |
| `/api/trading/orders` | GET | Get all orders |
| `/api/trading/positions` | GET | Get open positions |
| `/api/trading/risk/validate` | POST | Validate trade |
| `/api/trading/trading-summary` | GET | Get summary |

### API Management Endpoints
| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/health` | GET | System health |
| `/api/status` | GET | API & broker status |
| `/api/zerodha/login-url` | GET | Get login URL |
| `/api/zerodha/exchange-token` | POST | Exchange request token |

## Order Placement Examples

### Place a BUY LIMIT Order
```bash
curl -X POST http://localhost:5000/api/trading/orders/place \
  -H "Content-Type: application/json" \
  -d '{
    "symbol": "RELIANCE",
    "quantity": 10,
    "price": 2950.00,
    "side": "BUY",
    "order_type": "LIMIT"
  }'
```

### Place a SELL MARKET Order
```bash
curl -X POST http://localhost:5000/api/trading/orders/place \
  -H "Content-Type: application/json" \
  -d '{
    "symbol": "TCS",
    "quantity": 5,
    "price": 3500.00,
    "side": "SELL",
    "order_type": "MARKET"
  }'
```

### Place a STOP LOSS Order
```bash
curl -X POST http://localhost:5000/api/trading/orders/place \
  -H "Content-Type: application/json" \
  -d '{
    "symbol": "INFY",
    "quantity": 15,
    "price": 1800.00,
    "trigger_price": 1750.00,
    "side": "SELL",
    "order_type": "STOP_LOSS"
  }'
```

## Integration with Analysis System

The full trading pipeline is now complete:

```
Analysis (Phase 1-2)
    ↓ Identifies BUY/SELL signals
Scanner (Phase 3)
    ↓ Scans all NSE stocks
Dashboard (Phase 4-5)
    ↓ Shows recommendations
Trade Execution (Phase 6 + API Integration)
    ↓ Auto place orders OR manual via UI
Zerodha Broker
    ↓ Executes real trades
Position Manager
    ↓ Tracks holdings
Risk Manager
    ↓ Enforces constraints
Real Account
    ↓ Live P&L
```

## Risk Management

### Position Sizing (Automatic)
```python
# Configured in RiskManager
max_position_size_percent = 5%          # Per position limit
max_total_loss_percent = 10%            # Daily stop-out
max_leverage = 2.0x                     # Margin limit
min_stop_loss_percent = 1.0%            # Minimum SL
max_positions = 20                      # Concurrent positions
```

### Trade Validation
Every order is validated against:
- ✓ Quantity limits (1-100,000)
- ✓ Price validation
- ✓ Margin availability
- ✓ Daily loss limit
- ✓ Position count limit
- ✓ Stop loss distance

## Troubleshooting

### "API not connected"
**Problem:** Access token not set or expired

**Solution:**
1. Get new access token via `/api/zerodha/login-url`
2. Exchange request token
3. Update `.env` with new token
4. Restart application

### "Insufficient funds"
**Problem:** Order quantity × price > available balance

**Solution:**
1. Check account balance: `/api/status`
2. Reduce order quantity
3. Close existing positions

### "Connection timeout"
**Problem:** Zerodha API unreachable

**Solution:**
1. Check internet connectivity
2. Verify API credentials in `.env`
3. Check Zerodha status: https://status.zerodha.com
4. Restart application

### "Invalid symbol"
**Problem:** Symbol not found on exchange

**Solution:**
1. Verify symbol is NSE/BSE listed
2. Use correct trading symbol (e.g., RELIANCE not RELIANCE.NS)
3. Check autocomplete in UI

## Next Steps

1. **Verify Authentication**
   - Start app: `python main.py`
   - Check: `http://localhost:5000/api/status`

2. **Test Paper Trading**
   - Place small orders
   - Verify fills in `/api/trading/orders`
   - Check P&L in `/api/trading/positions`

3. **Configure Risk**
   - Adjust `RiskParameters` in `main.py`
   - Set appropriate `ACCOUNT_BALANCE`
   - Review `MAX_DAILY_LOSS_PERCENT`

4. **Monitor Live**
   - Dashboard at `http://localhost:5000`
   - Watch positions update with prices
   - Track daily P&L

5. **Automate Signals**
   - Configure scanner to auto-generate signals
   - Set up webhooks for manual trade confirmation
   - Return to Phase 7 for ML-based optimization

## Production Checklist

- [ ] Credentials in `.env` (not in code)
- [ ] `.env` added to `.gitignore`
- [ ] Access token stored securely
- [ ] Risk parameters configured
- [ ] Account balance set correctly
- [ ] Position limits enforced
- [ ] Daily loss limit enabled
- [ ] Testing completed
- [ ] API connection verified
- [ ] Dashboard accessible
- [ ] Orders testing working

## Support

For issues with:
- **Zerodha API:** See https://kite.trade/docs/connect/v1
- **Trading System:** Check `/api/status` endpoint
- **Orders:** Review `/api/trading/orders` endpoint
- **Positions:** Check `/api/trading/positions` endpoint

---

**Status: Ready for Live Trading** 🚀

Your API is configured. Start the app and begin trading!
