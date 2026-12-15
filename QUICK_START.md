# Quick Start Reference

## 🎯 Your Zerodha Trading Agent is Ready!

### Credentials (Already Configured)
```
API Key:    <your_api_key>
API Secret: <your_api_secret>
Username:   <your_user_id>
Password:   <your_password>
```

> **IMPORTANT:** Never commit your real credentials. Use `.env` (ignored) or the encrypted credentials workflow.

---

## 🚀 Start Trading in 3 Steps

### Step 1: Start Application
```bash
python main.py
```

Expected output:
```
✓ Database initialized successfully
✓ Zerodha API client initialized and connected successfully
✓ Trading components initialized
✓ WebSocket support initialized
Starting server on http://localhost:5000
```

### Step 2: Access Dashboard
```
http://localhost:5000
```

### Step 3: Place Your First Order
1. Click **"+ New Order"** button
2. Enter: `RELIANCE`, Side: `BUY`, Quantity: `1`, Price: `2950`
3. Review **Risk Analysis**
4. Click **"Place Order"**

---

## 📊 Key Endpoints to Test

### API Status
```bash
curl http://localhost:5000/api/status
```
Shows: Account balance, holdings, positions, API connection status

### Get Open Positions
```bash
curl http://localhost:5000/api/trading/positions
```
Shows: All your holdings with live P&L

### Get Recent Orders
```bash
curl http://localhost:5000/api/trading/orders
```
Shows: All orders with status

### Place Test Order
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

---

## 🔐 API Authentication (First Time Only)

### Option 1: Web Based (Easiest)
1. Go to: `http://localhost:5000/api/zerodha/login-url`
2. Copy the login URL
3. Paste in browser and login with your Zerodha credentials
4. After login, note the request token in URL
5. Post back to exchange it

### Option 2: Manual Token Exchange
```bash
# 1. Get request token from URL after login

# 2. Exchange for access token
curl -X POST http://localhost:5000/api/zerodha/exchange-token \
  -H "Content-Type: application/json" \
  -d '{"request_token": "req_ABC123..."}'

# 3. You'll get back the access token

# 4. Update .env file with:
# ZERODHA_ACCESS_TOKEN=<token_from_response>

# 5. Restart application
python main.py
```

---

## 📱 Dashboard Features

### Trade Execution Section
- **Trading Summary:** Open positions, pending orders, P&L, daily loss
- **Positions Table:** Symbol, quantity, entry price, current price, P&L
- **Orders Table:** Order ID, status, fills, average price

### Trade Modal
- Enter symbol, side (BUY/SELL), type (LIMIT/MARKET/STOP_LOSS)
- Set quantity and price
- See live risk analysis:
  - **Order Value:** Total trade size
  - **Risk Amount:** Loss if stop hit
  - **Potential Reward:** Profit if target hit
  - **Risk/Reward Ratio:** Should be favorable (>1)

---

## 💡 Trading Rules (Auto-Enforced)

| Constraint | Value | Why |
|-----------|-------|-----|
| Max Position Size | 5% of account | Limits downside |
| Daily Loss Limit | 10% | Stops bleeding |
| Max Positions | 20 | Diversification |
| Min Position Size | ₹5,000 | Brokerage efficiency |
| Min Stop Loss | 1% | Prevents whipsaws |

---

## 📈 How Signals are Generated

### Technical Indicators Used
- **RSI (14):** Overbought/oversold detection
- **MACD:** Momentum and trend
- **Bollinger Bands:** Mean reversion
- **Stochastic:** Strength of moves
- **Volume:** Confirmation

### Patterns Detected
- Hammer, Engulfing, Doji, Shooting Star
- Head & Shoulders, Double Top/Bottom
- Ascending/Descending Triangle
- And 3 more...

### Signal Strength
- **Strong Buy (9-10/10):** Multiple indicators align
- **Buy (6-8/10):** Majority of indicators positive
- **Sell (6-8/10):** Majority of indicators negative
- **Strong Sell (9-10/10):** Multiple indicators align

---

## 🔍 Debugging

### Check API Status
```bash
curl http://localhost:5000/api/status | python -m json.tool
```

### View Application Logs
```bash
tail -f logs/trading.log
```

### Test Specific Endpoint
```bash
# Test indicators
curl http://localhost:5000/api/test/indicators

# Test scanner
curl -X POST http://localhost:5000/dashboard/api/scan
```

---

## ⚙️ Customize Risk Settings

Edit `main.py` and change:
```python
app.risk_manager = RiskManager(
    account_balance=100000,  # Your account balance
    params=RiskParameters(
        max_position_size_percent=5.0,    # % per position
        max_total_loss_percent=10.0,      # % daily limit
        max_leverage=2.0,                 # Margin allowed
        min_stop_loss_percent=1.0,        # Minimum SL %
        max_positions=20,                 # Max open positions
        min_position_value=5000.0,        # Min trade size
        max_position_value=500000.0       # Max trade size
    )
)
```

Then restart: `python main.py`

---

## 📞 Troubleshooting

### Application won't start
```bash
# Check Python version
python --version  # Should be 3.10+

# Check dependencies installed
pip list | grep flask

# Reinstall if needed
pip install -r requirements.txt
```

### Can't connect to API
1. Check internet connection
2. Verify credentials in `.env`
3. Try `/api/zerodha/login-url` endpoint
4. Check Zerodha status: https://status.zerodha.com

### Order fails
- Check you have ₹ available (quantity × price > balance)
- Verify symbol is correct (RELIANCE not RELIANCE.NS)
- Ensure trigger price is correct for stop loss orders

### Dashboard not loading
1. Try incognito mode (cache issue)
2. Check browser console for errors (F12)
3. Verify server is running (check terminal)
4. Try different port in config if 5000 is in use

---

## 🎯 Trading Workflow

```
1. Start app: python main.py
   ↓
2. Access dashboard: http://localhost:5000
   ↓
3. View recommendations in "Recommendations" section
   ↓
4. Click "+ New Order" to trade
   ↓
5. Fill symbol, quantity, price
   ↓
6. Review risk analysis
   ↓
7. Click "Place Order"
   ↓
8. Track order in "Recent Orders" table
   ↓
9. Watch position P&L in "Positions" table
   ↓
10. Click "Square Off" to close position
```

---

## 📊 What Data Feeds the System

### Real-time (Every 5 seconds)
- Price updates (WebSocket)
- Order status changes
- Position P&L updates

### Daily (During market hours)
- Technical indicator calculations
- Pattern scanning
- Signal generation
- Stock scanning (500 NSE stocks)

---

## 🔒 Security Checklist

- [ ] Password changed on Zerodha
- [ ] `.env` file not in git
- [ ] `.gitignore` includes `.env`
- [ ] API credentials not in logs
- [ ] Risk limits configured appropriately
- [ ] Daily loss limit enabled
- [ ] Position limits set
- [ ] Only trading with risk capital

---

## 📚 Full Documentation

- **Complete Architecture:** `COMPLETE_INTEGRATION_OVERVIEW.md`
- **Phase 6 Details:** `PHASE_6_TRADE_EXECUTION.md`
- **API Setup:** `ZERODHA_API_SETUP.md`
- **All Phases:** `PROJECT_COMPLETION_SUMMARY.md`

---

## ✅ System Status Checklist

- [ ] Application starts without errors
- [ ] Dashboard accessible at http://localhost:5000
- [ ] `/api/status` shows API connected
- [ ] Can place test order
- [ ] Positions table shows holdings
- [ ] Orders table shows placed orders
- [ ] Risk analysis displays correctly
- [ ] WebSocket real-time updates working
- [ ] Charts rendering properly
- [ ] Recommendations appearing

---

## 🚀 Next Actions

1. **Immediate:** Start app and verify system works
2. **Short-term:** Place small test orders
3. **Medium-term:** Run full stock scan
4. **Long-term:** Monitor live trading
5. **Phase 7:** Enable automated signal trading (ML)

---

**Your Trading Agent is Ready to Trade!** 🚀

Start with: `python main.py`
