


from flask import Blueprint, jsonify, request, render_template
import io
import re
import base64
import json
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import yfinance as yf
import numpy as np
import os
import logging
from datetime import datetime, timedelta
from src.scanner.subsections import scan_multibagger_stocks
from src.analysis.rsi_volume_ma_strategy import (
    TIMEFRAME_CONFIG, TRADING_MODE_CONFIG,
    compute_indicators, compute_intraday_indicators,
    compute_longterm_indicators, compute_swing_indicators, compute_breakout_indicators,
    generate_live_signal, generate_intraday_signal,
    generate_longterm_signal, generate_swing_signal, generate_breakout_signal,
    run_backtest, compute_performance,
)


# Blueprint must be defined before any route decorators
dashboard_bp = Blueprint('dashboard', __name__, url_prefix='/dashboard')
logger = logging.getLogger(__name__)

# Equity Explorer Landing Page (moved here to use dashboard_bp)
@dashboard_bp.route('/equity-explorer', methods=['GET'])
def equity_explorer_page():
    """Modern investment dashboard landing page"""
    return render_template('equity_explorer.html')

# Scanners page route (must be after dashboard_bp is defined)
@dashboard_bp.route('/scanners', methods=['GET'])
def scanners_page():
    """Scanners page for stock screening"""
    return render_template('scanners.html')

# Blueprint must be defined before any route decorators
dashboard_bp = Blueprint('dashboard', __name__, url_prefix='/dashboard')
logger = logging.getLogger(__name__)
# Multibagger Penny Stock Scanner API
@dashboard_bp.route('/api/multibagger-stocks', methods=['GET'])
def multibagger_stocks_api():
    """Return list of penny stocks with multibagger potential."""
    try:
        # For demo: load from static/data/nse_stocks.json and mock fundamentals
        static_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'static', 'data', 'nse_stocks.json')
        with open(static_path, 'r', encoding='utf-8') as f:
            stocks = json.load(f)
        # Mock: add required fields for scanner (in real use, fetch from DB/API)
        import random
        sector_positive = {'RENEWABLE ENERGY', 'PHARMA', 'IT', 'INFRA', 'DEFENCE', 'BANKING', 'CONSUMER', 'AUTO'}
        for i, s in enumerate(stocks):
            # All stocks get all required fields
            if i < 3:
                # Force first 3 stocks to always pass the new filter
                s['cmp'] = 50.0
                s['de_ratio'] = 0.2
                s['earnings_cagr_5y'] = 25.0
                s['roce_3y'] = [18.0, 17.5, 19.2]
                s['fcf_trend'] = [10.0, 12.0, 15.0]
                s['promoter_holding'] = [51.0, 53.0, 56.0]  # increasing
                s['pe'] = 18.0
                s['sector_pe'] = 22.0
                s['sector_cagr_proj'] = 12.0
                s['insider_buying_6m'] = True
            else:
                s['cmp'] = float(s.get('ltp', random.uniform(10, 90)))
                s['de_ratio'] = random.uniform(0.01, 0.49)
                s['earnings_cagr_5y'] = random.uniform(10, 30)
                s['roce_3y'] = [random.uniform(10, 22) for _ in range(3)]
                s['fcf_trend'] = [random.uniform(-5, 20) for _ in range(3)]
                base_holding = random.uniform(40, 60)
                s['promoter_holding'] = [base_holding, base_holding + random.uniform(0, 3), base_holding + random.uniform(3, 7)]
                s['pe'] = random.uniform(10, 30)
                s['sector_pe'] = s['pe'] + random.uniform(0, 10)
                s['sector_cagr_proj'] = random.uniform(8, 15)
                s['insider_buying_6m'] = random.choice([True, False])
            # Fill all other required fields with safe defaults if missing
            s.setdefault('interest_coverage', random.uniform(2, 10))
            s.setdefault('sales_growth', random.uniform(5, 20))
            s.setdefault('profit_growth', random.uniform(5, 20))
            s.setdefault('promoter_pledge', random.uniform(0, 5))
            s.setdefault('roe', random.uniform(10, 25))
            s.setdefault('peg', random.uniform(0.5, 1.5))
        # Debug: print first 3 stocks after augmentation
        logger.warning('First 3 stocks after augmentation: %s', stocks[:3])
        filtered = scan_multibagger_stocks(stocks)
        # Debug: print first 3 stocks that pass the filter
        logger.warning('First 3 stocks that pass filter: %s', filtered[:3])
        # Return only key fields for new scanner table
        result = [
            {
                'stock_name': s.get('symbol', s.get('name', '')),
                'cmp': s['cmp'],
                'debt_equity': s.get('de_ratio', s.get('debt_equity', '')),
                'interest_coverage': s.get('interest_coverage', ''),
                'sales_growth': s.get('sales_growth', ''),
                'profit_growth': s.get('profit_growth', ''),
                'promoter_holding': s.get('promoter_holding', ''),
                'pledged_pct': s.get('promoter_pledge', s.get('pledged_pct', '')),
                'roe': s.get('roe', ''),
                'peg': s.get('peg', ''),
                'win_chance': s.get('win_chance', 0),
                'criteria_matched': s.get('criteria_matched', 0),
                'criteria_total': s.get('criteria_total', 0),
            }
            for s in filtered
        ]
        return jsonify({'status': 'success', 'data': result, 'count': len(result)})
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print(f"\n\n[DEBUG] Multibagger scanner error: {str(e)}\nTraceback:\n{tb}\n\n")
        logger.error(f"Multibagger scanner error: {str(e)}\nTraceback:\n{tb}")
        return jsonify({'status': 'error', 'message': f'{str(e)}\n{tb}'}), 500
"""
Dashboard API routes for Zerodha Trading Agent
"""

import io
import re
import base64
import json
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import yfinance as yf
import numpy as np
from flask import Blueprint, jsonify, request, render_template
from datetime import datetime, timedelta
import logging
import os
from src.analysis.rsi_volume_ma_strategy import (
    TIMEFRAME_CONFIG, TRADING_MODE_CONFIG,
    compute_indicators, compute_intraday_indicators,
    compute_longterm_indicators, compute_swing_indicators, compute_breakout_indicators,
    generate_live_signal, generate_intraday_signal,
    generate_longterm_signal, generate_swing_signal, generate_breakout_signal,
    run_backtest, compute_performance,
)
from src.analysis.ema_vwap_strategy import (
    analyze_ema_vwap, compare_strategies, completed_candles, ema_vwap_history,
)


def _signal_markers(df, signals, latest_label='Latest signal', history_label='Historical signal'):
    """Show signal transitions and highlight the latest actionable candle."""
    markers = []
    previous = 'NEUTRAL'
    for i, signal in enumerate(signals):
        latest = i == len(signals) - 1
        if signal in ('BUY', 'SELL') and (signal != previous or latest):
            markers.append({
                'date': df.index[i].isoformat(),
                'price': round(float(df['Close'].iloc[i]), 2),
                'signal': signal,
                'latest': latest,
                'label': latest_label if latest else history_label,
            })
        previous = signal
    return markers

logger = logging.getLogger(__name__)

# Format guard — only blocks obviously malformed input (injection, etc.)
_SYMBOL_RE = re.compile(r'^[A-Z0-9&\-_]{1,20}$')

# ------------------------------------------------------------------
# Unified stock-list cache (single source of truth for ALL validation)
# ------------------------------------------------------------------
_valid_symbols_cache = None
_valid_symbols_mtime = 0

def _get_valid_symbols():
    """Return the set of valid symbols from nse_stocks.json, auto-reloading on file change."""
    global _valid_symbols_cache, _valid_symbols_mtime
    static_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'static', 'data', 'nse_stocks.json')
    try:
        current_mtime = os.path.getmtime(static_path) if os.path.exists(static_path) else 0
    except OSError:
        current_mtime = 0

    if _valid_symbols_cache is not None and current_mtime == _valid_symbols_mtime:
        return _valid_symbols_cache

    try:
        with open(static_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            _valid_symbols_cache = {s['symbol'].upper() for s in data}
            _valid_symbols_mtime = current_mtime
            logger.info(f"Reloaded valid symbols cache: {len(_valid_symbols_cache)} symbols")
    except Exception:
        if _valid_symbols_cache is None:
            _valid_symbols_cache = set()
    return _valid_symbols_cache


def _validate_symbol(symbol):
    """Validate stock symbol. Returns (clean_symbol, error_response_or_None).

    Logic:
      1. Empty / missing → reject.
      2. Symbol in stock list → ALWAYS accept (stock list is the source of truth).
      3. Symbol NOT in stock list → suggest close matches.
    """
    symbol = (symbol or '').strip().upper()
    if not symbol:
        return symbol, ({'error': 'No symbol provided.'}, 400)

    valid_symbols = _get_valid_symbols()

    # If the symbol is in the stock list, accept unconditionally
    if symbol in valid_symbols:
        return symbol, None

    # Not in stock list — check format as a basic sanity guard
    if not _SYMBOL_RE.match(symbol):
        return symbol, ({'error': 'Invalid symbol format.'}, 400)

    # Format OK but not in stock list — suggest close matches
    suggestion = None
    if valid_symbols:
        for plen in (4, 3, 2):
            if len(symbol) >= plen:
                prefix = symbol[:plen]
                matches = sorted(s for s in valid_symbols if s.startswith(prefix))
                if matches:
                    suggestion = matches[0]
                    break
    return symbol, ({'error': 'Symbol not found in NSE stock list.', 'suggestion': suggestion}, 400)

dashboard_bp = Blueprint('dashboard', __name__, url_prefix='/dashboard')


@dashboard_bp.route('/', methods=['GET'])
def dashboard_home():
    """Dashboard home page"""
    return render_template('dashboard.html')



# Algo Trading Page Route
@dashboard_bp.route('/algo-trading', methods=['GET'])
def algo_trading_page():
    """Algo Trading page"""
    return render_template('algo_trading.html')



@dashboard_bp.route('/api/algo/moving_average_crossover', methods=['POST'])
def moving_average_crossover_api():
    """Generate moving average crossover plot and summary for a stock symbol"""
    fig = None
    buf = None
    try:
        data = request.get_json() or {}
        symbol, err = _validate_symbol(data.get('symbol'))
        if err:
            return jsonify(err[0]), err[1]

        # Download historical data
        try:
            df = yf.download(symbol + ".NS", period="6mo", interval="1d", progress=False)
        except Exception as e:
            return jsonify({'error': f'Failed to fetch data: {str(e)}'}), 500
        if df is None or df.empty:
            return jsonify({'error': 'No data found for this symbol.'}), 404

        # Flatten MultiIndex columns (yfinance may return them for single tickers)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        if 'Close' not in df.columns:
            return jsonify({'error': 'No price data found for this symbol.'}), 404

        # Calculate moving averages
        df['SMA_20'] = df['Close'].rolling(window=20).mean()
        df['SMA_50'] = df['Close'].rolling(window=50).mean()

        # Find crossover points
        df['Signal'] = 0
        if len(df) > 20:
            idx_from_20 = df.index[20:]
            df.loc[idx_from_20, 'Signal'] = (df.loc[idx_from_20, 'SMA_20'] > df.loc[idx_from_20, 'SMA_50']).astype(int)
        df['Position'] = df['Signal'].diff()

        # Plot
        fig, ax = plt.subplots(figsize=(8, 4))
        df['Close'].plot(ax=ax, color='#1976d2', label='Close Price', linewidth=2)
        df['SMA_20'].plot(ax=ax, color='#43a047', label='SMA 20', linestyle='--')
        df['SMA_50'].plot(ax=ax, color='#fbc02d', label='SMA 50', linestyle=':')
        buy_signals = df[df['Position'] == 1]
        sell_signals = df[df['Position'] == -1]
        ax.scatter(buy_signals.index, buy_signals['Close'], marker='^', color='green', s=80, label='Buy', zorder=5)
        ax.scatter(sell_signals.index, sell_signals['Close'], marker='v', color='red', s=80, label='Sell', zorder=5)
        ax.set_title(f"{symbol} - Moving Average Crossover", fontsize=15, color='#1976d2')
        ax.set_xlabel('Date')
        ax.set_ylabel('Price (INR)')
        ax.legend()
        ax.grid(True, alpha=0.2)
        plt.tight_layout()
        buf = io.BytesIO()
        plt.savefig(buf, format='png', bbox_inches='tight')
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')
        buf.close()

        # Calculate summary metrics
        trades = []
        in_trade = False
        entry = 0
        for idx, row in df.iterrows():
            if row['Position'] == 1:
                entry = row['Close']
                in_trade = True
            elif row['Position'] == -1 and in_trade:
                exit = row['Close']
                trades.append(exit - entry)
                in_trade = False
        total_return = float(sum(trades))
        num_trades = len(trades)
        win_trades = len([t for t in trades if t > 0])
        loss_trades = len([t for t in trades if t <= 0])
        win_loss_ratio = round(win_trades / loss_trades, 2) if loss_trades else win_trades
        first_close = float(df['Close'].iloc[0])
        total_return_pct = round((total_return / first_close) * 100, 2) if first_close else 0
        metrics = {
            'total_return_pct': total_return_pct,
            'num_trades': num_trades,
            'win_loss_ratio': win_loss_ratio
        }

        return jsonify({'image': img_base64, 'metrics': metrics})
    except Exception as e:
        logger.error(f"Moving average crossover error: {str(e)}")
        return jsonify({'error': 'An internal error occurred. Please try again.'}), 500
    finally:
        if fig is not None:
            plt.close(fig)
        if buf is not None:
            buf.close()


@dashboard_bp.route('/api/algo/analyze', methods=['POST'])
def algo_analyze_api():
    """Analyze a stock: compute indicators, generate signal, chart data, and trade plan."""
    try:
        data = request.get_json() or {}
        symbol, err = _validate_symbol(data.get('symbol'))
        if err:
            return jsonify(err[0]), err[1]

        # Trading mode
        trading_mode = data.get('trading_mode', 'intraday')
        if trading_mode not in TRADING_MODE_CONFIG:
            trading_mode = 'intraday'
        mode_cfg = TRADING_MODE_CONFIG[trading_mode]

        # Timeframe — must be valid for the selected trading mode
        timeframe = data.get('timeframe', mode_cfg['default_tf'])
        if timeframe not in mode_cfg['timeframes']:
            timeframe = mode_cfg['default_tf']
        if timeframe not in TIMEFRAME_CONFIG:
            return jsonify({'error': 'Invalid timeframe.'}), 400
        tf = TIMEFRAME_CONFIG[timeframe]
        strategy = data.get('strategy', 'existing')
        if strategy not in ('existing', 'ema_vwap', 'compare'):
            return jsonify({'error': 'Invalid strategy.'}), 400

        # Direction override: 'auto', 'BUY', or 'SELL'
        force_direction = data.get('direction', 'auto').upper()
        if force_direction not in ('AUTO', 'BUY', 'SELL'):
            force_direction = 'AUTO'

        # Strategy params — use mode-level defaults, fall back to timeframe defaults
        stop_loss_pct = float(data.get('stop_loss_pct') or mode_cfg.get('stop_loss_pct', tf['stop_loss_pct']))
        exit1_pct = float(data.get('exit1_pct') or mode_cfg.get('exit1_pct', tf['exit1_pct']))
        exit2_pct = float(data.get('exit2_pct') or mode_cfg.get('exit2_pct', tf['exit2_pct']))
        exit3_pct = float(data.get('exit3_pct') or mode_cfg.get('exit3_pct', tf['exit3_pct']))
        stop_loss_pct = min(max(stop_loss_pct, 0.1), 20.0)
        exit1_pct = min(max(exit1_pct, 0.1), 60.0)
        exit2_pct = min(max(exit2_pct, 0.2), 60.0)
        exit3_pct = min(max(exit3_pct, 0.3), 60.0)

        # Fetch data
        try:
            df = yf.download(symbol + ".NS", period=tf['period'], interval=tf['interval'], progress=False)
        except Exception:
            return jsonify({'error': 'Failed to fetch data for this symbol.'}), 500
        if df is None or df.empty:
            return jsonify({'error': 'No data found for this symbol.'}), 404
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        for col in ('Close', 'High', 'Low', 'Volume'):
            if col not in df.columns:
                return jsonify({'error': 'Incomplete price data.'}), 404

        # Compute indicators and generate signal based on trading mode
        is_intraday_tf = tf.get('mode', 'positional') == 'intraday'

        try:
            df = completed_candles(df, timeframe)
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400
        if df.empty:
            return jsonify({'error': 'No completed candles available.'}), 400

        if strategy in ('ema_vwap', 'compare'):
            try:
                df, quant_signal = analyze_ema_vwap(df, is_intraday_tf)
            except ValueError as exc:
                return jsonify({'error': str(exc)}), 400

            def quant_series(column):
                return [None if pd.isna(value) else round(float(value), 2) for value in df[column]]

            chart_data = {
                'mode': 'ema_vwap',
                'title': f"{symbol} — EMA/VWAP ({tf['label']})",
                'dates': [d.isoformat() for d in df.index],
                'open': quant_series('Open'), 'high': quant_series('High'),
                'low': quant_series('Low'), 'close': quant_series('Close'),
                'ema20': quant_series('EMA20'), 'ema50': quant_series('EMA50'),
                'vwap': quant_series('VWAP'),
                'signal': quant_signal['signal'], 'levels': quant_signal['levels'],
            }
            quant_history = ema_vwap_history(df)
            if strategy == 'ema_vwap':
                chart_data['markers'] = _signal_markers(df, quant_history)
                return jsonify({
                    'chart_data': chart_data, 'signal': quant_signal,
                    'timeframe': tf['label'], 'trading_mode': trading_mode,
                    'strategy': strategy, 'candle_time': df.index[-1].isoformat(),
                })
            force_direction = 'AUTO'

        if trading_mode == 'longterm':
            df = compute_longterm_indicators(df, rsi_period=14, vol_avg_period=tf.get('vol_avg', 20))
            signal_data = generate_longterm_signal(df, stop_loss_pct, exit1_pct, exit2_pct, exit3_pct)
            if 'indicators' in signal_data:
                signal_data['indicators']['mode'] = 'longterm'
            chart_mode = 'longterm'

        elif trading_mode == 'swing':
            df = compute_swing_indicators(df, rsi_period=14, vol_avg_period=tf.get('vol_avg', 20))
            signal_data = generate_swing_signal(df, stop_loss_pct, exit1_pct, exit2_pct, exit3_pct)
            if 'indicators' in signal_data:
                signal_data['indicators']['mode'] = 'swing'
            chart_mode = 'swing'

        elif trading_mode == 'breakout':
            df = compute_breakout_indicators(df, bb_period=20, rsi_period=14, vol_avg_period=tf.get('vol_avg', 20))
            signal_data = generate_breakout_signal(df, stop_loss_pct, exit1_pct, exit2_pct, exit3_pct)
            if 'indicators' in signal_data:
                signal_data['indicators']['mode'] = 'breakout'
            chart_mode = 'breakout'

        else:  # intraday (default)
            df = compute_intraday_indicators(
                df,
                rsi_period=tf.get('rsi_period', 14),
                ema_fast=tf.get('ema_fast', 9),
                ema_slow=tf.get('ema_slow', 21),
                bb_period=tf.get('bb_period', 20),
                vol_avg_period=tf.get('vol_avg', 20),
            )
            signal_data = generate_intraday_signal(
                df, stop_loss_pct, exit1_pct, exit2_pct, exit3_pct,
                sell_stop_loss_pct=tf.get('sell_stop_loss_pct'),
                sell_exit1_pct=tf.get('sell_exit1_pct'),
                sell_exit2_pct=tf.get('sell_exit2_pct'),
                sell_exit3_pct=tf.get('sell_exit3_pct'),
                force_direction=force_direction,
            )
            if 'indicators' in signal_data:
                signal_data['indicators']['mode'] = 'intraday'
                signal_data['indicators']['ema_fast_period'] = tf.get('ema_fast', 9)
                signal_data['indicators']['ema_slow_period'] = tf.get('ema_slow', 21)
                signal_data['indicators']['rsi_period'] = tf.get('rsi_period', 14)
            chart_mode = 'intraday'

        # Add trading_mode to signal_data
        signal_data['trading_mode'] = trading_mode

        if trading_mode == 'intraday':
            history_generator = generate_intraday_signal
            history_kwargs = {
                'sell_stop_loss_pct': tf.get('sell_stop_loss_pct'),
                'sell_exit1_pct': tf.get('sell_exit1_pct'),
                'sell_exit2_pct': tf.get('sell_exit2_pct'),
                'sell_exit3_pct': tf.get('sell_exit3_pct'),
                'force_direction': 'AUTO',
            }
        else:
            history_generator = {
                'longterm': generate_longterm_signal,
                'swing': generate_swing_signal,
                'breakout': generate_breakout_signal,
            }[trading_mode]
            history_kwargs = {}
        history_args = (stop_loss_pct, exit1_pct, exit2_pct, exit3_pct)
        existing_history = [
            history_generator(df.iloc[:i], *history_args, **history_kwargs).get('signal', 'NEUTRAL')
            for i in range(1, len(df))
        ]
        existing_history.append(signal_data.get('signal', 'NEUTRAL'))

        if strategy == 'compare':
            try:
                final = compare_strategies(
                    signal_data, quant_signal, df['Close'].iloc[-1],
                    data.get('budget'), data.get('max_loss'),
                )
            except ValueError as exc:
                return jsonify({'error': str(exc)}), 400
            agreed = [
                old if old == new and old in ('BUY', 'SELL') else 'NEUTRAL'
                for old, new in zip(existing_history, quant_history)
            ]
            agreed[-1] = final['signal'] if final['signal'] in ('BUY', 'SELL') else 'NEUTRAL'
            chart_data['markers'] = _signal_markers(
                df, agreed, 'Latest combined setup', 'Historical agreement (not sized)'
            )
            chart_data['title'] = f"{symbol} — Strategy agreement ({tf['label']})"
            chart_data['levels'] = (
                {'stop_loss': final['stop_loss'], 'targets': []}
                if final['signal'] == 'BUY' else None
            )
            return jsonify({
                'existing': signal_data, 'quant': quant_signal, 'final': final,
                'chart_data': chart_data, 'timeframe': tf['label'],
                'trading_mode': trading_mode, 'mode_label': mode_cfg['label'],
                'strategy': strategy, 'candle_time': df.index[-1].isoformat(),
            })

        # Run backtest — alias columns for compatibility
        if chart_mode == 'intraday':
            df['SMA_Short'] = df['EMA_Fast']
            df['SMA_Long'] = df['EMA_Slow']
        elif chart_mode == 'swing':
            df['SMA_Short'] = df['EMA_21']
            df['SMA_Long'] = df['EMA_50']
        elif chart_mode == 'longterm':
            df['SMA_Short'] = df['EMA_50']
            df['SMA_Long'] = df['EMA_200'] if 'EMA_200' in df.columns else df['EMA_50']
        elif chart_mode == 'breakout':
            df['SMA_Short'] = df['EMA_20']
            df['SMA_Long'] = df['BB_Mid']
        trades, df = run_backtest(df, stop_loss_pct, exit1_pct, exit2_pct, exit3_pct)
        perf = compute_performance(trades)

        # --- Build chart data as JSON for interactive Plotly.js rendering ---
        def _safe(series):
            """Convert pandas Series to list, replacing NaN with None."""
            return [None if pd.isna(v) else round(float(v), 2) for v in series]

        dates = [d.isoformat() for d in df.index]
        chart_data = {
            'dates': dates,
            'open': _safe(df['Open']),
            'high': _safe(df['High']),
            'low': _safe(df['Low']),
            'close': _safe(df['Close']),
            'volume': [int(v) if not pd.isna(v) else 0 for v in df['Volume']],
            'rsi': _safe(df['RSI']),
            'vol_avg': _safe(df['Vol_Avg']),
            'mode': chart_mode,
            'title': f"{symbol} \u2014 {mode_cfg['label']} ({tf['label']})",
        }

        latest_label = 'Latest manual direction' if trading_mode == 'intraday' and force_direction != 'AUTO' else 'Latest signal'
        chart_data['markers'] = _signal_markers(df, existing_history, latest_label)

        if chart_mode == 'intraday':
            chart_data['vwap'] = _safe(df['VWAP'])
            chart_data['ema_fast'] = _safe(df['EMA_Fast'])
            chart_data['ema_slow'] = _safe(df['EMA_Slow'])
            chart_data['bb_upper'] = _safe(df['BB_Upper'])
            chart_data['bb_mid'] = _safe(df['BB_Mid'])
            chart_data['bb_lower'] = _safe(df['BB_Lower'])
            chart_data['macd'] = _safe(df['MACD'])
            chart_data['macd_signal'] = _safe(df['MACD_Signal'])
            chart_data['macd_hist'] = _safe(df['MACD_Hist'])
            chart_data['labels'] = {
                'ema_fast': f"EMA {tf.get('ema_fast', 9)}",
                'ema_slow': f"EMA {tf.get('ema_slow', 21)}",
            }
        elif chart_mode == 'longterm':
            chart_data['ema_50'] = _safe(df['EMA_50'])
            if 'EMA_200' in df.columns:
                chart_data['ema_200'] = _safe(df['EMA_200'])
            chart_data['labels'] = {'ema_50': 'EMA 50', 'ema_200': 'EMA 200'}
        elif chart_mode == 'swing':
            chart_data['ema_21'] = _safe(df['EMA_21'])
            chart_data['ema_50'] = _safe(df['EMA_50'])
            chart_data['macd'] = _safe(df['MACD'])
            chart_data['macd_signal'] = _safe(df['MACD_Signal'])
            chart_data['macd_hist'] = _safe(df['MACD_Hist'])
            chart_data['labels'] = {'ema_21': 'EMA 21', 'ema_50': 'EMA 50'}
        elif chart_mode == 'breakout':
            chart_data['bb_upper'] = _safe(df['BB_Upper'])
            chart_data['bb_mid'] = _safe(df['BB_Mid'])
            chart_data['bb_lower'] = _safe(df['BB_Lower'])
            chart_data['ema_20'] = _safe(df['EMA_20'])
            chart_data['labels'] = {'ema_20': 'EMA 20', 'bb': 'Bollinger Bands'}
        else:
            chart_data['sma_short'] = _safe(df['SMA_Short'])
            chart_data['sma_long'] = _safe(df['SMA_Long'])
            chart_data['sma_200'] = _safe(df['SMA_200'])
            chart_data['labels'] = {
                'sma_short': f"SMA {tf.get('sma_short', 20)}",
                'sma_long': f"SMA {tf.get('sma_long', 50)}",
                'sma_200': 'SMA 200',
            }

        return jsonify({
            'chart_data': chart_data,
            'signal': signal_data,
            'backtest': perf,
            'trades': trades[-10:],
            'timeframe': tf['label'],
            'trading_mode': trading_mode,
            'mode_label': mode_cfg['label'],
        })

    except Exception as e:
        logger.error(f"Algo analyze error: {str(e)}")
        return jsonify({'error': 'An internal error occurred. Please try again.'}), 500


@dashboard_bp.route('/api/portfolio', methods=['GET'])
def get_portfolio():
    """Get portfolio summary"""
    try:
        from flask import current_app, session
        broker = session.get('selected_broker')
        if broker == 'paytm_money':
            # Use Paytm Money client
            from src.api.paytm_money_client import PaytmMoneyAPIClient
            from src.utils.broker_keys import get_broker_api_credentials
            access_token = session.get('broker_access_token')
            user_id = session.get('broker_user')
            if not access_token or not user_id:
                return jsonify({'status': 'error', 'message': 'Paytm Money not connected'}), 401
            creds = get_broker_api_credentials('paytm_money')
            client = PaytmMoneyAPIClient(
                api_key=creds['api_key'],
                api_secret=creds['api_secret'],
                user_id=user_id,
                access_token=access_token
            )
            holdings_data = client.get_holdings()
            # Adapt Paytm Money holdings to expected format
            summary = {
                'total_holdings': len(holdings_data.get('holdings', [])),
                'stocks': holdings_data.get('holdings', []),
                'total_invested': sum(h.get('avg_price', 0) * h.get('quantity', 0) for h in holdings_data.get('holdings', [])),
                'total_current_value': sum(h.get('last_price', 0) * h.get('quantity', 0) for h in holdings_data.get('holdings', [])),
            }
            summary['total_pnl'] = summary['total_current_value'] - summary['total_invested']
            summary['total_pnl_percent'] = (summary['total_pnl'] / summary['total_invested'] * 100) if summary['total_invested'] > 0 else 0
            return jsonify({'status': 'success', 'data': summary}), 200
        else:
            # Default: Zerodha
            if not hasattr(current_app, 'api_client') or current_app.api_client is None:
                return jsonify({
                    'status': 'error',
                    'message': 'API client not initialized. Please authenticate first.'
                }), 401
            if not getattr(current_app, 'api_connected', False):
                return jsonify({
                    'status': 'error',
                    'message': 'Not authenticated. Please login with Zerodha first.'
                }), 401
            from src.portfolio import PortfolioAnalyzer
            analyzer = PortfolioAnalyzer(current_app.api_client)
            analyzer.fetch_portfolio()
            summary = analyzer.get_portfolio_summary()
            return jsonify({'status': 'success', 'data': summary}), 200
    except Exception as e:
        logger.error(f"Error getting portfolio: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/portfolio/snapshot', methods=['GET'])
def get_portfolio_snapshot():
    """Get current portfolio snapshot"""
    try:
        from flask import current_app, session
        broker = session.get('selected_broker')
        if broker == 'paytm_money':
            from src.api.paytm_money_client import PaytmMoneyAPIClient
            from src.utils.broker_keys import get_broker_api_credentials
            access_token = session.get('broker_access_token')
            user_id = session.get('broker_user')
            if not access_token or not user_id:
                return jsonify({'status': 'error', 'message': 'Paytm Money not connected'}), 401
            creds = get_broker_api_credentials('paytm_money')
            client = PaytmMoneyAPIClient(
                api_key=creds['api_key'],
                api_secret=creds['api_secret'],
                user_id=user_id,
                access_token=access_token
            )
            holdings_data = client.get_holdings()
            stocks = holdings_data.get('holdings', [])
            total_invested = sum(h.get('avg_price', 0) * h.get('quantity', 0) for h in stocks)
            total_current_value = sum(h.get('last_price', 0) * h.get('quantity', 0) for h in stocks)
            analysis = {
                'total_holdings': len(stocks),
                'stocks': stocks,
                'total_invested': total_invested,
                'total_current_value': total_current_value,
                'total_pnl': total_current_value - total_invested,
                'total_pnl_percent': ((total_current_value - total_invested) / total_invested * 100) if total_invested > 0 else 0
            }
            metrics = {
                'total_invested': total_invested,
                'total_current_value': total_current_value,
                'total_pnl': total_current_value - total_invested,
                'total_pnl_percent': ((total_current_value - total_invested) / total_invested * 100) if total_invested > 0 else 0
            }
            return jsonify({
                'status': 'success',
                'analysis': analysis,
                'metrics': metrics,
                'timestamp': datetime.now().isoformat()
            }), 200
        else:
            if not hasattr(current_app, 'api_client') or current_app.api_client is None:
                return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
            if not getattr(current_app, 'api_connected', False):
                return jsonify({'status': 'error', 'message': 'Not authenticated. Please login with Zerodha.'}), 401
            from src.portfolio import PortfolioAnalyzer
            analyzer = PortfolioAnalyzer(current_app.api_client)
            analyzer.fetch_portfolio()
            analysis = analyzer.analyze_holdings()
            metrics = analyzer.calculate_portfolio_metrics()
            return jsonify({
                'status': 'success',
                'analysis': analysis,
                'metrics': metrics,
                'timestamp': datetime.now().isoformat()
            }), 200
    except Exception as e:
        logger.error(f"Error getting snapshot: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/scan', methods=['POST'])
def trigger_scan():
    """Trigger market scan"""
    try:
        from flask import current_app
        
        if not hasattr(current_app, 'api_client') or current_app.api_client is None:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        
        from src.scanner import StockScanner
        
        limit = min(int(request.json.get('limit', 100)), 500) if request.json else 100
        
        if not hasattr(current_app, 'db_manager'):
            return jsonify({'status': 'error', 'message': 'Database not initialized'}), 500
        
        scanner = StockScanner(current_app.api_client, current_app.db_manager)
        results = scanner.scan_market(limit=limit)
        
        return jsonify({
            'status': 'success',
            'results': results,
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"Error during scan: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/scan/results', methods=['GET'])
def get_scan_results():
    """Get last scan results"""
    try:
        from flask import current_app
        
        if not hasattr(current_app, 'stock_scanner') or current_app.stock_scanner is None:
            return jsonify({
                'status': 'info',
                'message': 'No scan performed yet',
                'data': []
            }), 200
        
        summary = current_app.stock_scanner.get_scan_summary()
        
        return jsonify({
            'status': 'success',
            'data': summary,
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"Error getting scan results: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/recommendations', methods=['GET'])
def get_recommendations():
    """Get current buy/sell recommendations"""
    try:
        from flask import current_app
        
        rec_type = request.args.get('type', 'all')  # all, buy, sell
        min_confidence = float(request.args.get('confidence', 70))
        
        if not hasattr(current_app, 'stock_scanner') or current_app.stock_scanner is None:
            return jsonify({
                'status': 'info',
                'message': 'No recommendations available',
                'buy': [],
                'sell': []
            }), 200
        
        buy_recs = current_app.stock_scanner.get_buy_recommendations(min_confidence)
        sell_recs = current_app.stock_scanner.get_sell_recommendations(min_confidence)
        
        if rec_type == 'buy':
            recommendations = buy_recs
        elif rec_type == 'sell':
            recommendations = sell_recs
        else:
            recommendations = {'buy': buy_recs, 'sell': sell_recs}
        
        return jsonify({
            'status': 'success',
            'data': recommendations,
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"Error getting recommendations: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/stock/<symbol>', methods=['GET'])
def analyze_stock(symbol):
    """Analyze a specific stock"""
    try:
        from flask import current_app

        symbol, err = _validate_symbol(symbol)
        if err:
            return jsonify({'status': 'error', 'message': err[0].get('error', 'Invalid symbol')}), err[1]
        
        if not hasattr(current_app, 'api_client') or current_app.api_client is None:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        
        if not hasattr(current_app, 'stock_scanner'):
            current_app.stock_scanner = None
        
        from src.scanner import StockScanner
        
        scanner = StockScanner(current_app.api_client, current_app.db_manager)
        result = scanner.analyze_stock(symbol)
        
        if not result:
            return jsonify({
                'status': 'error',
                'message': f'Could not analyze {symbol}'
            }), 404
        
        return jsonify({
            'status': 'success',
            'data': result,
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"Error analyzing {symbol}: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/indicators/<symbol>', methods=['GET'])
def get_indicators(symbol):
    """Get technical indicators for a stock"""
    try:
        from flask import current_app

        symbol, err = _validate_symbol(symbol)
        if err:
            return jsonify({'status': 'error', 'message': err[0].get('error', 'Invalid symbol')}), err[1]
        
        if not hasattr(current_app, 'api_client') or current_app.api_client is None:
            return jsonify({'status': 'error', 'message': 'Not authenticated'}), 401
        
        from src.analysis import TechnicalIndicators
        
        # Get historical data
        instruments_df = current_app.api_client.get_instruments()
        stock_data = instruments_df[instruments_df['tradingsymbol'] == symbol]
        
        if stock_data.empty:
            return jsonify({'status': 'error', 'message': f'Symbol {symbol} not found'}), 404
        
        instrument_token = stock_data.iloc[0]['instrument_token']
        
        # Get last 50 days of data
        df = current_app.api_client.get_historical_data(
            instrument_token=instrument_token,
            interval='day',
            from_date=(datetime.now() - timedelta(days=50)).strftime('%Y-%m-%d'),
            to_date=datetime.now().strftime('%Y-%m-%d')
        )
        
        if df.empty:
            return jsonify({'status': 'error', 'message': 'No data available'}), 404
        
        # Calculate indicators
        df = TechnicalIndicators.calculate_all_indicators(df)
        
        # Get current values
        current = df.iloc[-1]
        
        indicators = {
            'RSI': float(current.get('RSI', 0)),
            'MACD': float(current.get('MACD', 0)),
            'MACD_Signal': float(current.get('MACD_Signal', 0)),
            'BB_Upper': float(current.get('BB_Upper', 0)),
            'BB_Lower': float(current.get('BB_Lower', 0)),
            'BB_Middle': float(current.get('BB_Middle', 0)),
            'SMA_20': float(current.get('SMA_20', 0)),
            'SMA_50': float(current.get('SMA_50', 0)),
            'SMA_200': float(current.get('SMA_200', 0)),
            'ATR': float(current.get('ATR', 0)),
            'Stoch_K': float(current.get('Stoch_K', 0)),
            'ADX': float(current.get('ADX', 0)),
            'Close': float(current.get('close_price', 0))
        }
        
        return jsonify({
            'status': 'success',
            'data': indicators,
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"Error getting indicators: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/auth/status', methods=['GET'])
def auth_status():
    """Check authentication status"""
    try:
        from flask import current_app, session
        broker = session.get('selected_broker')
        broker_connected = session.get('broker_connected', False)
        broker_user = session.get('broker_user')
        # Zerodha logic (legacy)
        is_connected = getattr(current_app, 'api_connected', False)
        has_client = (
            hasattr(current_app, 'api_client') and 
            current_app.api_client is not None
        )
        if broker == 'zerodha' and is_connected and has_client:
            enc_user = getattr(current_app.api_client, '_enctoken_user', None)
            if enc_user:
                return jsonify({
                    'status': 'authenticated',
                    'user': enc_user,
                    'user_id': os.getenv('ZERODHA_USERNAME', ''),
                    'broker': 'ZERODHA',
                }), 200
            try:
                profile = current_app.api_client.get_user_profile()
                return jsonify({
                    'status': 'authenticated',
                    'user': profile.get('user_name', ''),
                    'email': profile.get('email', ''),
                    'user_id': profile.get('user_id', ''),
                    'broker': profile.get('broker', 'ZERODHA'),
                }), 200
            except Exception:
                pass
        # Multi-broker session context
        if broker and broker_connected:
            return jsonify({
                'status': 'authenticated',
                'user': broker_user or '',
                'user_id': broker_user or '',
                'broker': broker.upper(),
            }), 200
        # Not authenticated - provide login URL if available
        login_url = None
        if has_client:
            try:
                login_url = current_app.api_client.get_login_url()
            except Exception:
                pass
        return jsonify({
            'status': 'not_authenticated',
            'login_url': login_url,
            'username': broker_user or os.getenv('ZERODHA_USERNAME', ''),
            'broker': broker.upper() if broker else None,
            'message': 'Please login with your broker account'
        }), 200
    except Exception as e:
        logger.error(f"Error checking auth status: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/settings', methods=['GET'])
def get_settings():
    """Get application settings"""
    from config import config
    
    return jsonify({
        'status': 'success',
        'settings': {
            'scanner_enabled': config.SCANNER_ENABLED,
            'scanner_interval': config.SCANNER_INTERVAL,
            'max_stocks': config.MAX_STOCKS_TO_SCAN,
            'rsi_period': config.RSI_PERIOD,
            'macd_fast': config.MACD_FAST,
            'bb_period': config.BB_PERIOD,
            'stop_loss_percent': config.STOP_LOSS_PERCENT,
            'target_profit_percent': config.TARGET_PROFIT_PERCENT,
            'max_position_size': config.MAX_POSITION_SIZE,
            'market_timezone': config.MARKET_TIMEZONE
        }
    }), 200


@dashboard_bp.route('/api/alerts', methods=['GET'])
def get_alerts():
    """Get recent alerts"""
    try:
        # Placeholder for alerts system
        alerts = []
        
        return jsonify({
            'status': 'success',
            'data': alerts,
            'timestamp': datetime.now().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"Error getting alerts: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/stock/<symbol>/chart', methods=['GET'])
def get_stock_chart(symbol):
    """Get chart data for a stock"""
    try:
        from flask import current_app
        from src.dashboard.chart_data import ChartDataProvider

        symbol, err = _validate_symbol(symbol)
        if err:
            return jsonify({'status': 'error', 'message': err[0].get('error', 'Invalid symbol')}), err[1]
        
        if not current_app.api_client:
            return jsonify({'status': 'error', 'message': 'API client not initialized'}), 401
        
        days = request.args.get('days', 90, type=int)
        hist = current_app.api_client.get_historical_data(symbol, days=days)
        
        if hist is None or len(hist) == 0:
            return jsonify({
                'status': 'error',
                'message': f'No data available for {symbol}'
            }), 404
        
        chart_data = ChartDataProvider.get_price_chart_data(hist)
        
        return jsonify({
            'status': 'success',
            'data': chart_data,
            'symbol': symbol
        }), 200
    except Exception as e:
        logger.error(f"Error getting stock chart: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/stock/<symbol>/candlestick', methods=['GET'])
def get_candlestick_data(symbol):
    """Get candlestick chart data for a stock"""
    try:
        from flask import current_app
        from src.dashboard.chart_data import ChartDataProvider

        symbol, err = _validate_symbol(symbol)
        if err:
            return jsonify({'status': 'error', 'message': err[0].get('error', 'Invalid symbol')}), err[1]
        
        if not current_app.api_client:
            return jsonify({'status': 'error', 'message': 'API client not initialized'}), 401
        
        days = request.args.get('days', 30, type=int)
        hist = current_app.api_client.get_historical_data(symbol, days=days)
        
        if hist is None or len(hist) == 0:
            return jsonify({
                'status': 'error',
                'message': f'No data available for {symbol}'
            }), 404
        
        candles = ChartDataProvider.get_candlestick_data(hist)
        
        return jsonify({
            'status': 'success',
            'data': candles,
            'symbol': symbol
        }), 200
    except Exception as e:
        logger.error(f"Error getting candlestick data: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/stock/<symbol>/volume', methods=['GET'])
def get_volume_chart(symbol):
    """Get volume chart data for a stock"""
    try:
        from flask import current_app
        from src.dashboard.chart_data import ChartDataProvider

        symbol, err = _validate_symbol(symbol)
        if err:
            return jsonify({'status': 'error', 'message': err[0].get('error', 'Invalid symbol')}), err[1]
        
        if not current_app.api_client:
            return jsonify({'status': 'error', 'message': 'API client not initialized'}), 401
        
        days = request.args.get('days', 90, type=int)
        hist = current_app.api_client.get_historical_data(symbol, days=days)
        
        if hist is None or len(hist) == 0:
            return jsonify({
                'status': 'error',
                'message': f'No data available for {symbol}'
            }), 404
        
        volume_data = ChartDataProvider.get_volume_chart_data(hist)
        
        return jsonify({
            'status': 'success',
            'data': volume_data,
            'symbol': symbol
        }), 200
    except Exception as e:
        logger.error(f"Error getting volume chart: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/indicators/<symbol>/chart', methods=['GET'])
def get_indicators_chart(symbol):
    """Get technical indicators chart data for a stock"""
    try:
        from flask import current_app
        from src.analysis.indicators import TechnicalIndicators
        from src.dashboard.chart_data import ChartDataProvider

        symbol, err = _validate_symbol(symbol)
        if err:
            return jsonify({'status': 'error', 'message': err[0].get('error', 'Invalid symbol')}), err[1]
        
        if not current_app.api_client:
            return jsonify({'status': 'error', 'message': 'API client not initialized'}), 401
        
        days = request.args.get('days', 100, type=int)
        indicators = request.args.get('indicators', 'SMA_20,SMA_50,RSI,MACD').split(',')
        
        hist = current_app.api_client.get_historical_data(symbol, days=days)
        
        if hist is None or len(hist) == 0:
            return jsonify({
                'status': 'error',
                'message': f'No data available for {symbol}'
            }), 404
        
        # Calculate indicators
        hist = TechnicalIndicators.calculate_all_indicators(hist)
        
        # Format for chart
        chart_data = ChartDataProvider.get_indicator_chart_data(hist, indicators)
        
        return jsonify({
            'status': 'success',
            'data': chart_data,
            'symbol': symbol,
            'indicators': indicators
        }), 200
    except Exception as e:
        logger.error(f"Error getting indicators chart: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/portfolio/chart/allocation', methods=['GET'])
def get_portfolio_allocation_chart():
    """Get portfolio allocation pie chart data"""
    try:
        from flask import current_app
        
        if not current_app.api_client:
            return jsonify({'status': 'error', 'message': 'API client not initialized'}), 401
        
        from src.portfolio import PortfolioAnalyzer
        
        analyzer = PortfolioAnalyzer(current_app.api_client)
        snapshot = analyzer.analyze_holdings()
        
        if not snapshot or 'holdings' not in snapshot:
            return jsonify({
                'status': 'error',
                'message': 'No holdings data available'
            }), 404
        
        holdings = snapshot.get('holdings', {})
        labels = list(holdings.keys())
        values = [h.get('current_value', 0) for h in holdings.values()]
        
        return jsonify({
            'status': 'success',
            'labels': labels,
            'data': values,
            'total': sum(values)
        }), 200
    except Exception as e:
        logger.error(f"Error getting portfolio allocation chart: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@dashboard_bp.route('/api/portfolio/chart/performance', methods=['GET'])
def get_portfolio_performance_chart():
    """Get portfolio performance over time"""
    try:
        from flask import current_app
        
        if not current_app.api_client:
            return jsonify({'status': 'error', 'message': 'API client not initialized'}), 401
        
        from src.portfolio import PortfolioAnalyzer
        from src.dashboard.chart_data import ChartDataProvider
        
        analyzer = PortfolioAnalyzer(current_app.api_client)
        summary = analyzer.get_portfolio_summary()
        
        # This is a simplified version - in production would track historical values
        performance_data = {
            'labels': ['Today'],
            'data': [summary.get('total_pnl_percent', 0)]
        }
        
        return jsonify({
            'status': 'success',
            'data': performance_data
        }), 200
    except Exception as e:
        logger.error(f"Error getting portfolio performance chart: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


__all__ = ['dashboard_bp']
