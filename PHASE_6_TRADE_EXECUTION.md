# Phase 6: Trade Execution Interface

## Overview
Phase 6 implements complete order placement, position management, and risk management for the Zerodha Trading Agent. This phase adds the ability to execute trades based on signals generated in Phases 1-5.

## Components Created

### Backend Modules

#### 1. **Trade Executor** (`src/trading/executor.py`)
Core order execution engine with:
- **Order Management**
  - Place orders (LIMIT, MARKET, STOP_LOSS, STOP_LOSS_MARKET)
  - Modify open orders
  - Cancel orders
  - Track order status through lifecycle

- **Order Types**
  - `OrderType` enum: LIMIT, MARKET, STOP_LOSS, STOP_LOSS_MARKET
  - `OrderSide` enum: BUY, SELL
  - `OrderStatus` enum: PENDING, OPEN, PARTIALLY_FILLED, FILLED, CANCELLED, REJECTED, EXPIRED

- **Validation**
  - Quantity validation (1-100,000 shares)
  - Price validation
  - Margin check (sufficient funds available)
  - Trigger price validation for stop loss orders
  - Symbol validation

**Key Methods:**
```python
place_order(symbol, quantity, price, side, order_type, trigger_price, comments)
modify_order(order_id, quantity, price, trigger_price)
cancel_order(order_id)
get_pending_orders()
get_executed_orders()
update_order_status(order_id, status, filled_qty, avg_price)
```

#### 2. **Position Manager** (`src/trading/position_manager.py`)
Tracks open positions and calculates metrics:
- **Position Tracking**
  - Add/reduce positions
  - Real-time P&L calculation
  - Price updates

- **Position Metrics**
  - Average entry price
  - Current market value
  - Unrealized P&L (absolute and percentage)
  - Holding statistics

- **Portfolio Metrics**
  - Total portfolio value
  - Total invested amount
  - Aggregate P&L
  - Winning/losing positions count

**Key Methods:**
```python
add_position(symbol, quantity, average_price)
reduce_position(symbol, quantity)
update_prices(prices_dict)
get_statistics()
get_winning_positions()
get_losing_positions()
```

#### 3. **Risk Manager** (`src/trading/risk_manager.py`)
Position sizing and risk constraint enforcement:
- **Risk Parameters** (configurable)
  - max_position_size_percent: 5% (default cap per position)
  - max_total_loss_percent: 10% (daily stop-out)
  - max_leverage: 2.0x (margin usage limit)
  - min_stop_loss_percent: 1.0% (minimum SL distance)
  - max_positions: 20 (concurrent open positions)
  - min_position_value: ₹5,000
  - max_position_value: ₹500,000

- **Calculations**
  - Position sizing (Kelly-based)
  - Stop loss pricing
  - Target price calculation
  - Risk/reward ratio

- **Validations**
  - Daily loss limit check
  - Position count limit check
  - Comprehensive trade validation with errors/warnings

**Key Methods:**
```python
calculate_position_size(current_price, stop_loss_price, risk_percent)
calculate_stop_loss(entry_price, stop_loss_percent, order_side)
calculate_target_price(entry_price, target_percent, order_side)
calculate_risk_reward_ratio(entry_price, stop_loss, target_price)
validate_trade(entry_price, stop_loss, target_price, shares, ...)
```

### API Routes (`src/dashboard/trade_routes.py`)

#### Trading Order Endpoints
- **POST `/api/trading/orders/place`** - Place a new order
  - Input: symbol, quantity, price, side, order_type, trigger_price, comments
  - Returns: Order object with order_id and status

- **POST `/api/trading/orders/<order_id>/cancel`** - Cancel an order
  - Input: order_id
  - Returns: Success/error message

- **POST `/api/trading/orders/<order_id>/modify`** - Modify an order
  - Input: order_id, quantity, price, trigger_price
  - Returns: Updated order object

- **GET `/api/trading/orders`** - Get all orders (with filters)
  - Query params: type (all/pending/executed)
  - Returns: List of orders

- **GET `/api/trading/orders/<order_id>`** - Get specific order
  - Returns: Order details

#### Position Management Endpoints
- **GET `/api/trading/positions`** - Get all open positions
  - Returns: Positions array + statistics

- **GET `/api/trading/positions/<symbol>`** - Get specific position
  - Returns: Position details or 404

#### Risk Management Endpoints
- **POST `/api/trading/risk/validate`** - Validate a trade
  - Input: entry_price, stop_loss, target_price, shares, side
  - Returns: Validation result with errors/warnings/metrics

- **POST `/api/trading/risk/calculate-position-size`** - Calculate position size
  - Input: current_price, stop_loss_price, risk_percent
  - Returns: Shares, position value, SL, TP, RR ratio

#### Summary Endpoint
- **GET `/api/trading/trading-summary`** - Get complete trading summary
  - Returns: Orders, positions, risk metrics with timestamp

### Frontend Components

#### 1. **HTML Trading Section** (`templates/dashboard.html`)
New "Trade Execution" section with:
- **Trading Summary Cards**
  - Open positions count
  - Pending orders count
  - Total P&L
  - Daily loss tracker

- **Open Positions Table**
  - Symbol, quantity, avg price, current price
  - Investment value, current value
  - P&L and P&L percentage
  - Square-off actions

- **Recent Orders Table**
  - Order ID, symbol, side, type
  - Quantity, price, filled amount, avg price
  - Status badge, creation time
  - Cancel button for open orders

- **Trade Execution Modal**
  - Order placement form with:
    - Symbol input (auto-uppercase)
    - Buy/Sell side selector
    - Order type selector (LIMIT/MARKET/STOP_LOSS/STOP_LOSS_MARKET)
    - Quantity and price inputs
    - Trigger price (for SL orders)
    - Comments field
  - Real-time risk analysis display
    - Order value calculation
    - Risk amount
    - Potential reward
    - Risk/reward ratio with color coding

#### 2. **CSS Styling** (`static/css/style.css`)
New styles for:
- Trading summary cards
- Data tables with status badges
- Modal dialogs with responsive design
- Forms with proper spacing and validation
- Risk analysis boxes with warning states
- Color coding for P&L (green/red)
- Responsive design for mobile

#### 3. **Trade Manager JavaScript** (`static/js/trade.js`)
Complete trading UI manager with:
- **Order Submission**
  - Form validation
  - API integration
  - Error handling
  - Toast notifications

- **Position Management**
  - Load and display positions
  - Real-time P&L updates
  - Square-off functionality

- **Order Management**
  - Load and display orders
  - Order cancellation
  - Status tracking
  - Recent orders display (10 latest)

- **Risk Analysis**
  - Real-time risk calculation on form input
  - RR ratio visualization
  - Position size validation
  - Warning indicators

- **Auto-Refresh**
  - Updates positions every 5 seconds
  - Updates orders every 5 seconds
  - Seamless background updates

**Key Class: TradeManager**
```javascript
new TradeManager()
  .setupEventListeners()
  .handleOrderSubmit()
  .updateRiskAnalysis()
  .loadPositions()
  .loadOrders()
  .cancelOrder()
  .showSquareOffDialog()
```

## Integration

### Main Application (`main.py`)
Updated to:
1. Import trading modules (TradeExecutor, PositionManager, RiskManager)
2. Initialize trading components as app attributes
3. Register trading blueprint with `/api/trading` prefix
4. Initialize with default account balance (₹100,000)

```python
app.trade_executor = TradeExecutor(app.api_client)
app.position_manager = PositionManager()
app.risk_manager = RiskManager(account_balance=100000)
```

## Usage

### 1. Placing an Order
**Frontend:**
- Click "+ New Order" button
- Fill form: Symbol, Side, Type, Quantity, Price
- Review risk analysis
- Click "Place Order"

**Backend Flow:**
1. Validation in executor (quantity, price, trigger_price)
2. Risk validation (position size, daily loss, max positions)
3. API call to Zerodha (if connected)
4. Order stored with unique ID
5. Status tracked from PENDING → OPEN → FILLED

### 2. Managing Positions
**Views:**
- Open Positions table shows all holdings
- Real-time P&L updates
- Square-off button for quick exit

**Calculations:**
- Average price maintained across multiple entries
- P&L calculated on price updates
- Portfolio-level metrics aggregated

### 3. Risk Management
**Automatic Checks:**
- Position size limited to 5% of portfolio
- Daily loss capped at 10% of account
- Maximum 20 concurrent positions
- Minimum ₹5,000 position size

**Trade Validation:**
- Errors: Blocking issues (invalid params, risk constraints)
- Warnings: Advisory issues (unfavorable RR, position %)

## Architecture

```
Dashboard Request → HTML Form
         ↓
   TradeManager (JavaScript)
         ↓
   API Route (/api/trading/...)
         ↓
   ┌─────────────────────┐
   │ TradeExecutor       │ → Order validation & placement
   │ PositionManager     │ → Position tracking & P&L
   │ RiskManager         │ → Risk checks & calculations
   └─────────────────────┘
         ↓
   Database (SQLAlchemy ORM)
   OR Zerodha API
         ↓
   Response JSON
         ↓
   DOM Update (Positions & Orders tables)
```

## Data Models

### Order Object
```json
{
  "order_id": "ORD20240115120000001",
  "symbol": "RELIANCE",
  "side": "BUY",
  "order_type": "LIMIT",
  "quantity": 10,
  "price": 2950.00,
  "trigger_price": 2900.00,
  "status": "FILLED",
  "filled_quantity": 10,
  "average_price": 2950.50,
  "created_at": "2024-01-15T12:00:00",
  "updated_at": "2024-01-15T12:05:00",
  "comments": "Auto BUY signal"
}
```

### Position Object
```json
{
  "symbol": "RELIANCE",
  "quantity": 10,
  "average_price": 2950.00,
  "current_price": 2960.00,
  "buy_value": 29500.00,
  "current_value": 29600.00,
  "profit_loss": 100.00,
  "profit_loss_percent": 0.34
}
```

### Trade Validation Response
```json
{
  "is_valid": true,
  "errors": [],
  "warnings": [],
  "risk_metrics": {
    "rr_ratio": 1.5,
    "position_percentage": 3.2,
    "stop_loss_percent": 1.68
  }
}
```

## Performance & Limits

| Metric | Value | Notes |
|--------|-------|-------|
| Max Quantity per Order | 100,000 | Configurable in executor |
| Max Positions | 20 | Configurable in RiskManager |
| Position Size Cap | 5% portfolio | Per-position limit |
| Daily Loss Limit | 10% account | Stop-out mechanism |
| Auto-Refresh Interval | 5 seconds | Dashboard updates |
| Max Order History | 10 recent | In orders table |

## Testing

### Unit Test Coverage
- Order validation (quantity, price, margins)
- Position P&L calculations
- Risk constraint evaluations
- Order status transitions

### Integration Points
- API endpoints return correct status codes
- Order lifecycle: PENDING → OPEN → FILLED/CANCELLED
- Position tracking across multiple orders
- Daily loss tracking resets

## Future Enhancements (Phase 7)

1. **Trade Execution Algorithms**
   - Bracket orders (main order + SL + TP)
   - Partial fills with weighted averaging
   - Trailing stop losses

2. **Advanced Risk Features**
   - Portfolio-level stress testing
   - Correlation analysis between positions
   - Dynamic risk adjustment

3. **Historical Analysis**
   - Trade performance metrics
   - Win rate and profit factor
   - Drawdown analysis

4. **WebSocket Real-time**
   - Order fill notifications
   - Position update broadcasts
   - Real-time P&L ticker

## Troubleshooting

### Common Issues

**"Insufficient funds" error**
- Check account balance
- Verify order quantity × price < available funds
- Reduce position size

**"Maximum positions reached"**
- Close existing positions
- Increase max_positions parameter
- Square-off lower conviction trades

**Order not appearing**
- Verify symbol is correct (must be NSE/BSE listed)
- Check order type compatibility with price
- Ensure trigger_price for SL orders

**P&L not updating**
- Wait 5 seconds for auto-refresh
- Click manual refresh button
- Check price data feed connectivity

## Configuration

### RiskParameters Tuning
```python
RiskParameters(
    max_position_size_percent=5.0,      # Increase for aggressive
    max_total_loss_percent=10.0,        # Decrease for conservative  
    max_leverage=2.0,                   # Margin allowed
    min_stop_loss_percent=1.0,          # Tighter SL control
    max_positions=20,                   # Increase for diversification
    min_position_value=5000.0,          # Minimum trade size
    max_position_value=500000.0         # Single position cap
)
```

### Account Configuration
```python
# In main.py
app.risk_manager = RiskManager(
    account_balance=100000,  # Adjust to actual account
    params=RiskParameters()
)
```

## Summary of Changes

| Component | File | Status | Lines |
|-----------|------|--------|-------|
| Trade Executor | `src/trading/executor.py` | ✓ New | 450+ |
| Position Manager | `src/trading/position_manager.py` | ✓ New | 300+ |
| Risk Manager | `src/trading/risk_manager.py` | ✓ New | 450+ |
| Trade Routes | `src/dashboard/trade_routes.py` | ✓ New | 400+ |
| Trade Modal UI | `templates/dashboard.html` | ✓ Updated | 150+ |
| Trade Styles | `static/css/style.css` | ✓ Updated | 300+ |
| Trade Manager | `static/js/trade.js` | ✓ New | 450+ |
| Main App | `main.py` | ✓ Updated | 10+ |

**Phase 6 Total: 2,500+ lines of new code**

## Next Steps

1. **API Authentication** - Connect to Zerodha KiteConnect
2. **Live Order Placement** - Test with real broker
3. **WebSocket Streaming** - Real-time order fills
4. **Backtesting** - Historical performance analysis (Phase 7)
5. **Machine Learning** - Adaptive risk parameters (Phase 7)
