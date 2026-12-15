"""
RSI + Volume + Moving Average Strategy with Stop-Loss and Staged Exits

Combines RSI, Volume, and Moving Averages to generate buy/sell signals.
Intraday mode adds VWAP, EMA(9,21), MACD, and Bollinger Bands.
Includes trailing stop-loss with dynamic levels and three staged exit points.
Supports multiple time frames: intraday (5m, 15m, 30m, 1h) and positional (1d, 1wk, 1mo).
"""

import numpy as np
import pandas as pd
import logging

logger = logging.getLogger(__name__)

# Timeframe configurations
# mode='intraday' → VWAP + EMA(9,21) + RSI + MACD + Bollinger Bands
# mode='positional' → RSI + SMA + Volume
TIMEFRAME_CONFIG = {
    '5m':  {'period': '5d',  'interval': '5m',  'label': 'Intraday 5-min', 'mode': 'intraday',
            'stop_loss_pct': 0.5, 'exit1_pct': 0.3, 'exit2_pct': 0.7, 'exit3_pct': 1.2,
            'sell_stop_loss_pct': 1.0, 'sell_exit1_pct': 1.0, 'sell_exit2_pct': 2.0, 'sell_exit3_pct': 3.0,
            'rsi_period': 10, 'ema_fast': 9, 'ema_slow': 21, 'bb_period': 20, 'vol_avg': 12},
    '15m': {'period': '15d', 'interval': '15m', 'label': 'Intraday 15-min', 'mode': 'intraday',
            'stop_loss_pct': 0.8, 'exit1_pct': 0.5, 'exit2_pct': 1.0, 'exit3_pct': 1.5,
            'sell_stop_loss_pct': 1.0, 'sell_exit1_pct': 1.0, 'sell_exit2_pct': 2.0, 'sell_exit3_pct': 3.0,
            'rsi_period': 14, 'ema_fast': 9, 'ema_slow': 21, 'bb_period': 20, 'vol_avg': 15},
    '30m': {'period': '30d', 'interval': '30m', 'label': 'Intraday 30-min', 'mode': 'intraday',
            'stop_loss_pct': 1.0, 'exit1_pct': 0.7, 'exit2_pct': 1.5, 'exit3_pct': 2.5,
            'sell_stop_loss_pct': 1.5, 'sell_exit1_pct': 1.0, 'sell_exit2_pct': 2.0, 'sell_exit3_pct': 3.5,
            'rsi_period': 14, 'ema_fast': 9, 'ema_slow': 21, 'bb_period': 20, 'vol_avg': 20},
    '1h':  {'period': '60d', 'interval': '1h',  'label': 'Intraday 1-hour', 'mode': 'intraday',
            'stop_loss_pct': 1.5, 'exit1_pct': 1.0, 'exit2_pct': 2.0, 'exit3_pct': 3.5,
            'sell_stop_loss_pct': 1.5, 'sell_exit1_pct': 1.0, 'sell_exit2_pct': 2.0, 'sell_exit3_pct': 3.5,
            'rsi_period': 14, 'ema_fast': 9, 'ema_slow': 21, 'bb_period': 20, 'vol_avg': 20},
    '1d':  {'period': '1y',  'interval': '1d',  'label': 'Daily', 'mode': 'positional',
            'stop_loss_pct': 3.0, 'exit1_pct': 2.0, 'exit2_pct': 5.0, 'exit3_pct': 8.0,
            'rsi_period': 14, 'sma_short': 20, 'sma_long': 50, 'vol_avg': 20},
    '1wk': {'period': '2y',  'interval': '1wk', 'label': 'Weekly', 'mode': 'positional',
            'stop_loss_pct': 5.0, 'exit1_pct': 3.0, 'exit2_pct': 8.0, 'exit3_pct': 15.0,
            'rsi_period': 14, 'sma_short': 10, 'sma_long': 30, 'vol_avg': 10},
    '1mo': {'period': '10y', 'interval': '1mo', 'label': 'Long Term (Monthly)', 'mode': 'positional',
            'stop_loss_pct': 8.0, 'exit1_pct': 5.0, 'exit2_pct': 12.0, 'exit3_pct': 25.0,
            'rsi_period': 14, 'sma_short': 6, 'sma_long': 12, 'vol_avg': 6},
}

# Trading mode configurations
TRADING_MODE_CONFIG = {
    'longterm': {
        'label': 'Long Term',
        'description': 'EMA50/200 + RSI + Volume trend \u2014 BUY only',
        'timeframes': ['1d', '1wk', '1mo'],
        'default_tf': '1wk',
        'stop_loss_pct': 8.0, 'exit1_pct': 10.0, 'exit2_pct': 25.0, 'exit3_pct': 50.0,
    },
    'swing': {
        'label': 'Swing',
        'description': 'EMA21/50 + RSI + MACD \u2014 BUY or SELL',
        'timeframes': ['1h', '1d', '1wk'],
        'default_tf': '1d',
        'stop_loss_pct': 3.0, 'exit1_pct': 3.0, 'exit2_pct': 5.0, 'exit3_pct': 10.0,
    },
    'intraday': {
        'label': 'Intraday',
        'description': 'VWAP + EMA9/21 + RSI + MACD + BB \u2014 BUY or SELL',
        'timeframes': ['5m', '15m', '30m', '1h'],
        'default_tf': '15m',
    },
    'breakout': {
        'label': 'Breakout',
        'description': 'Bollinger Bands + Volume spike + S/R \u2014 BUY or SELL',
        'timeframes': ['15m', '30m', '1h', '1d'],
        'default_tf': '1d',
        'stop_loss_pct': 2.0, 'exit1_pct': 3.0, 'exit2_pct': 5.0, 'exit3_pct': 8.0,
    },
}


# ---------------------------------------------------------------------------
# Positional indicators: RSI + SMA + Volume
# ---------------------------------------------------------------------------
def compute_indicators(df, rsi_period=14, sma_short=20, sma_long=50, vol_avg_period=20):
    """Compute RSI, SMAs, and average volume on the dataframe (positional mode)."""
    close = df['Close']

    # RSI
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0).rolling(window=rsi_period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(window=rsi_period).mean()
    rs = gain / loss
    df['RSI'] = 100 - (100 / (1 + rs))

    # Moving Averages
    df['SMA_Short'] = close.rolling(window=sma_short).mean()
    df['SMA_Long'] = close.rolling(window=sma_long).mean()
    df['SMA_200'] = close.rolling(window=200).mean()

    # Volume average
    df['Vol_Avg'] = df['Volume'].rolling(window=vol_avg_period).mean()

    return df


# ---------------------------------------------------------------------------
# Intraday indicators: VWAP + EMA(9,21) + RSI + MACD + Bollinger Bands
# ---------------------------------------------------------------------------
def compute_intraday_indicators(df, rsi_period=14, ema_fast=9, ema_slow=21, bb_period=20, vol_avg_period=20):
    """Compute VWAP, EMA pair, RSI, MACD, and Bollinger Bands (intraday mode)."""
    close = df['Close']
    high = df['High']
    low = df['Low']
    volume = df['Volume']

    # VWAP — cumulative (typical_price * volume) / cumulative volume
    typical_price = (high + low + close) / 3
    cum_tp_vol = (typical_price * volume).cumsum()
    cum_vol = volume.cumsum()
    df['VWAP'] = cum_tp_vol / cum_vol

    # EMA fast / slow
    df['EMA_Fast'] = close.ewm(span=ema_fast, adjust=False).mean()
    df['EMA_Slow'] = close.ewm(span=ema_slow, adjust=False).mean()

    # RSI
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0).rolling(window=rsi_period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(window=rsi_period).mean()
    rs = gain / loss
    df['RSI'] = 100 - (100 / (1 + rs))

    # MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df['MACD'] = ema12 - ema26
    df['MACD_Signal'] = df['MACD'].ewm(span=9, adjust=False).mean()
    df['MACD_Hist'] = df['MACD'] - df['MACD_Signal']

    # Bollinger Bands
    df['BB_Mid'] = close.rolling(window=bb_period).mean()
    bb_std = close.rolling(window=bb_period).std()
    df['BB_Upper'] = df['BB_Mid'] + 2 * bb_std
    df['BB_Lower'] = df['BB_Mid'] - 2 * bb_std

    # Volume average
    df['Vol_Avg'] = volume.rolling(window=vol_avg_period).mean()

    return df


# ---------------------------------------------------------------------------
# Long-term indicators: EMA50 + EMA200 + RSI + Volume
# ---------------------------------------------------------------------------
def compute_longterm_indicators(df, rsi_period=14, vol_avg_period=20):
    """Compute EMA50, EMA200, RSI, and average volume for long-term mode."""
    close = df['Close']
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0).rolling(window=rsi_period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(window=rsi_period).mean()
    rs = gain / loss
    df['RSI'] = 100 - (100 / (1 + rs))
    df['EMA_50'] = close.ewm(span=50, adjust=False).mean()
    df['EMA_200'] = close.ewm(span=200, adjust=False).mean()
    df['Vol_Avg'] = df['Volume'].rolling(window=vol_avg_period).mean()
    return df


# ---------------------------------------------------------------------------
# Swing indicators: EMA21 + EMA50 + RSI + MACD + Volume
# ---------------------------------------------------------------------------
def compute_swing_indicators(df, rsi_period=14, vol_avg_period=20):
    """Compute EMA21, EMA50, RSI, MACD, and average volume for swing mode."""
    close = df['Close']
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0).rolling(window=rsi_period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(window=rsi_period).mean()
    rs = gain / loss
    df['RSI'] = 100 - (100 / (1 + rs))
    df['EMA_21'] = close.ewm(span=21, adjust=False).mean()
    df['EMA_50'] = close.ewm(span=50, adjust=False).mean()
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df['MACD'] = ema12 - ema26
    df['MACD_Signal'] = df['MACD'].ewm(span=9, adjust=False).mean()
    df['MACD_Hist'] = df['MACD'] - df['MACD_Signal']
    df['Vol_Avg'] = df['Volume'].rolling(window=vol_avg_period).mean()
    return df


# ---------------------------------------------------------------------------
# Breakout indicators: Bollinger Bands + RSI + Volume + EMA20
# ---------------------------------------------------------------------------
def compute_breakout_indicators(df, bb_period=20, rsi_period=14, vol_avg_period=20):
    """Compute Bollinger Bands, RSI, Volume average, and EMA20 for breakout mode."""
    close = df['Close']
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0).rolling(window=rsi_period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(window=rsi_period).mean()
    rs = gain / loss
    df['RSI'] = 100 - (100 / (1 + rs))
    df['BB_Mid'] = close.rolling(window=bb_period).mean()
    bb_std = close.rolling(window=bb_period).std()
    df['BB_Upper'] = df['BB_Mid'] + 2 * bb_std
    df['BB_Lower'] = df['BB_Mid'] - 2 * bb_std
    df['EMA_20'] = close.ewm(span=20, adjust=False).mean()
    df['Vol_Avg'] = df['Volume'].rolling(window=vol_avg_period).mean()
    return df


# ---------------------------------------------------------------------------
# Intraday signal generation
# ---------------------------------------------------------------------------
def _find_recent_swing_high(df, lookback=20):
    """Find the most recent swing high from recent candles for SELL stop-loss placement."""
    if len(df) < lookback:
        lookback = len(df)
    recent = df.iloc[-lookback:]
    return float(recent['High'].max())


def _find_recent_swing_low(df, lookback=20):
    """Find the most recent swing low from recent candles for BUY stop-loss placement."""
    if len(df) < lookback:
        lookback = len(df)
    recent = df.iloc[-lookback:]
    return float(recent['Low'].min())


def generate_intraday_signal(df, stop_loss_pct=0.5, exit1_pct=0.3, exit2_pct=0.7, exit3_pct=1.2,
                             sell_stop_loss_pct=None, sell_exit1_pct=None, sell_exit2_pct=None, sell_exit3_pct=None,
                             force_direction='AUTO'):
    """Generate trade signal using intraday indicators (VWAP, EMA, RSI, MACD, BB).

    force_direction: 'AUTO' (use scoring), 'BUY' (force BUY plan), 'SELL' (force SELL plan).
    """
    if len(df) < 30:
        return {'signal': 'NEUTRAL', 'error': 'Not enough data for intraday analysis.'}

    latest = df.iloc[-1]
    prev = df.iloc[-2]

    price = float(latest['Close'])

    def _safe(val):
        return float(val) if not np.isnan(val) else None

    rsi_now = _safe(latest['RSI'])
    rsi_prev = _safe(prev['RSI'])
    ema_f = _safe(latest['EMA_Fast'])
    ema_s = _safe(latest['EMA_Slow'])
    vwap = _safe(latest['VWAP'])
    macd = _safe(latest['MACD'])
    macd_sig = _safe(latest['MACD_Signal'])
    macd_hist = _safe(latest['MACD_Hist'])
    prev_macd_hist = _safe(prev['MACD_Hist'])
    bb_upper = _safe(latest['BB_Upper'])
    bb_lower = _safe(latest['BB_Lower'])
    bb_mid = _safe(latest['BB_Mid'])
    vol = float(latest['Volume'])
    vol_avg = _safe(latest['Vol_Avg'])

    if any(v is None for v in [rsi_now, ema_f, ema_s, vwap, macd, macd_sig, bb_upper, bb_lower, vol_avg]):
        return {'signal': 'NEUTRAL', 'error': 'Indicators not ready yet.'}

    # --- BUY scoring ---
    buy_reasons = []
    buy_score = 0

    # Price above VWAP
    if price > vwap:
        buy_reasons.append(f'Price ₹{price:.2f} above VWAP ₹{vwap:.2f}')
        buy_score += 2

    # EMA bullish crossover
    prev_ema_f = _safe(prev['EMA_Fast']) or ema_f
    prev_ema_s = _safe(prev['EMA_Slow']) or ema_s
    if prev_ema_f <= prev_ema_s and ema_f > ema_s:
        buy_reasons.append(f'EMA {int(latest.get("_ema_fast", 9))} crossed above EMA {int(latest.get("_ema_slow", 21))} (bullish)')
        buy_score += 3
    elif ema_f > ema_s:
        buy_reasons.append(f'Price above EMA trend (EMA9 > EMA21)')
        buy_score += 1

    # RSI oversold recovery
    if rsi_prev is not None and rsi_prev <= 30 and rsi_now > 30:
        buy_reasons.append('RSI crossed above 30 (oversold recovery)')
        buy_score += 3
    elif rsi_now < 40:
        buy_reasons.append(f'RSI at {rsi_now:.1f} (near oversold)')
        buy_score += 1

    # MACD histogram turning positive
    if prev_macd_hist is not None and prev_macd_hist <= 0 and macd_hist > 0:
        buy_reasons.append('MACD histogram turned positive (momentum shift)')
        buy_score += 2
    elif macd > macd_sig:
        buy_reasons.append('MACD above signal line')
        buy_score += 1

    # Price near Bollinger lower band (bounce)
    bb_range = bb_upper - bb_lower
    if bb_range > 0 and (price - bb_lower) / bb_range < 0.2:
        buy_reasons.append(f'Price near Bollinger Lower Band ₹{bb_lower:.2f} (potential bounce)')
        buy_score += 2

    # Volume confirmation
    if vol > vol_avg:
        buy_reasons.append(f'Volume {vol:,.0f} above average {vol_avg:,.0f}')
        buy_score += 1

    # --- SELL scoring ---
    sell_reasons = []
    sell_score = 0

    # 1. Price below VWAP (bearish bias)
    if price < vwap:
        sell_reasons.append(f'Price ₹{price:.2f} below VWAP ₹{vwap:.2f} (bearish bias)')
        sell_score += 2

    # 2. EMA 9 < EMA 21 (bearish crossover / trend)
    if prev_ema_f >= prev_ema_s and ema_f < ema_s:
        sell_reasons.append('EMA 9 crossed below EMA 21 (bearish crossover)')
        sell_score += 3
    elif ema_f < ema_s:
        sell_reasons.append('EMA 9 < EMA 21 (bearish trend confirmed)')
        sell_score += 2

    # 3. MACD < Signal (negative momentum)
    if prev_macd_hist is not None and prev_macd_hist >= 0 and macd_hist < 0:
        sell_reasons.append('MACD histogram turned negative (momentum reversal)')
        sell_score += 2
    elif macd < macd_sig:
        sell_reasons.append(f'MACD {macd:.2f} < Signal {macd_sig:.2f} (negative momentum)')
        sell_score += 1

    # 4. RSI < 50 (weak strength — favours sellers)
    if rsi_now < 50:
        sell_reasons.append(f'RSI at {rsi_now:.1f} < 50 (weak strength, sellers in control)')
        sell_score += 2
    if rsi_prev is not None and rsi_prev >= 70 and rsi_now < 70:
        sell_reasons.append('RSI crossed below 70 (overbought reversal)')
        sell_score += 2

    # 5. Price near upper BB or rejection zone
    if bb_range > 0 and (bb_upper - price) / bb_range < 0.2:
        sell_reasons.append(f'Price near Bollinger Upper Band ₹{bb_upper:.2f} (resistance / rejection zone)')
        sell_score += 2
    elif bb_range > 0 and price > bb_mid:
        sell_reasons.append(f'Price above BB mid ₹{bb_mid:.2f} (potential rejection)')
        sell_score += 1

    # Volume confirmation on decline
    if vol > vol_avg and price < float(prev['Close']):
        sell_reasons.append(f'High volume ({vol:,.0f}) on price decline (distribution)')
        sell_score += 1

    # --- Determine signal ---
    if buy_score >= 5:
        signal = 'BUY'
        strength = 'Strong' if buy_score >= 8 else 'Moderate'
        reasons = buy_reasons
    elif sell_score >= 5:
        signal = 'SELL'
        strength = 'Strong' if sell_score >= 8 else 'Moderate'
        reasons = sell_reasons
    elif buy_score > sell_score and buy_score >= 3:
        signal = 'BUY'
        strength = 'Weak'
        reasons = buy_reasons
    elif sell_score > buy_score and sell_score >= 3:
        signal = 'SELL'
        strength = 'Weak'
        reasons = sell_reasons
    else:
        signal = 'NEUTRAL'
        strength = ''
        reasons = ['No clear directional signal — conditions are mixed.']

    # Apply direction override for trade plan
    if force_direction in ('BUY', 'SELL'):
        signal = force_direction
        if not strength:
            strength = 'Forced'
        reasons = sell_reasons if signal == 'SELL' else buy_reasons
        if not reasons:
            reasons = [f'Direction forced to {signal} by user.']

    # --- Dynamic stop-loss and target levels (direction-aware) ---
    is_sell = signal == 'SELL'

    if is_sell:
        # Use SELL-specific percentages (wider SL, proper targets)
        s_sl_pct = sell_stop_loss_pct if sell_stop_loss_pct else 1.0   # default 1%
        s_t1_pct = sell_exit1_pct if sell_exit1_pct else 1.0           # -1%
        s_t2_pct = sell_exit2_pct if sell_exit2_pct else 2.0           # -2%
        s_t3_pct = sell_exit3_pct if sell_exit3_pct else 3.0           # -3%

        # SELL Stop-Loss: ABOVE entry — use swing high if available, else Entry + SL%
        swing_high = _find_recent_swing_high(df, lookback=20)
        pct_sl = round(price * (1 + s_sl_pct / 100), 2)
        # Use the smaller of swing high and percentage SL (tighter risk)
        # but ensure SL is always above entry
        if swing_high > price:
            initial_sl = round(min(swing_high, pct_sl), 2)
        else:
            initial_sl = pct_sl
        actual_sl_pct = round((initial_sl - price) / price * 100, 2)

        # SELL Targets: all BELOW entry
        exit1_price = round(price * (1 - s_t1_pct / 100), 2)
        exit2_price = round(price * (1 - s_t2_pct / 100), 2)
        exit3_price = round(price * (1 - s_t3_pct / 100), 2)

        # Trailing SL logic for SHORT:
        # After Target 1 → move SL down to entry (breakeven)
        # After Target 2 → move SL down to Target 1 + 0.25% buffer
        # After Target 3 → move SL down to Target 2 + 0.25% buffer
        sl_after_exit1 = round(price, 2)                            # SL1 = breakeven
        sl_after_exit2 = round(exit1_price * (1 + 0.25 / 100), 2)  # SL2 = T1 + 0.25%
        sl_after_exit3 = round(exit2_price * (1 + 0.25 / 100), 2)  # SL3 = T2 + 0.25%

        exit_plan = [
            {'level': 'Target 1', 'target_pct': s_t1_pct, 'target_price': exit1_price,
             'action': f'Book 33% at Entry -{s_t1_pct}%',
             'new_sl': sl_after_exit1, 'new_sl_note': f'SL1 = Entry {sl_after_exit1} (breakeven)'},
            {'level': 'Target 2', 'target_pct': s_t2_pct, 'target_price': exit2_price,
             'action': f'Book 50% remaining at Entry -{s_t2_pct}%',
             'new_sl': sl_after_exit2, 'new_sl_note': f'SL2 = T1 + 0.25% buffer = {sl_after_exit2} (lock profit)'},
            {'level': 'Target 3', 'target_pct': s_t3_pct, 'target_price': exit3_price,
             'action': f'Exit all at Entry -{s_t3_pct}% or RSI < 30',
             'new_sl': sl_after_exit3, 'new_sl_note': f'SL3 = T2 + 0.25% buffer = {sl_after_exit3}'},
        ]
    else:
        # BUY / NEUTRAL: SL below entry, targets above entry
        initial_sl = round(price * (1 - stop_loss_pct / 100), 2)
        actual_sl_pct = stop_loss_pct
        exit1_price = round(price * (1 + exit1_pct / 100), 2)
        exit2_price = round(price * (1 + exit2_pct / 100), 2)
        exit3_price = round(price * (1 + exit3_pct / 100), 2)

        sl_after_exit1 = round(price, 2)
        sl_after_exit2 = exit1_price
        sl_after_exit3 = exit2_price

        exit_plan = [
            {'level': 'Exit 1', 'target_pct': exit1_pct, 'target_price': exit1_price,
             'action': f'Book 33% at +{exit1_pct}%', 'new_sl': sl_after_exit1, 'new_sl_note': 'Move SL to entry (breakeven)'},
            {'level': 'Exit 2', 'target_pct': exit2_pct, 'target_price': exit2_price,
             'action': f'Book 50% remaining at +{exit2_pct}%', 'new_sl': sl_after_exit2, 'new_sl_note': f'Move SL to Exit 1 (₹{sl_after_exit2})'},
            {'level': 'Exit 3', 'target_pct': exit3_pct, 'target_price': exit3_price,
             'action': f'Exit all at +{exit3_pct}% or RSI > 70', 'new_sl': sl_after_exit3, 'new_sl_note': f'Move SL to Exit 2 (₹{sl_after_exit3})'},
        ]

    risk_per_share = round(abs(initial_sl - price), 2)

    return {
        'signal': signal,
        'strength': strength,
        'current_price': round(price, 2),
        'buy_price': round(price, 2) if signal == 'BUY' else None,
        'sell_price': round(price, 2) if signal == 'SELL' else None,
        'stop_loss': initial_sl,
        'stop_loss_pct': actual_sl_pct if is_sell else stop_loss_pct,
        'risk_per_share': risk_per_share,
        'trade_type': signal,
        'exit_plan': exit_plan,
        'indicators': {
            'rsi': round(rsi_now, 2),
            'ema_fast': round(ema_f, 2),
            'ema_slow': round(ema_s, 2),
            'vwap': round(vwap, 2),
            'macd': round(macd, 2),
            'macd_signal': round(macd_sig, 2),
            'macd_hist': round(macd_hist, 2),
            'bb_upper': round(bb_upper, 2),
            'bb_mid': round(bb_mid, 2),
            'bb_lower': round(bb_lower, 2),
            'volume': int(vol),
            'vol_avg': int(vol_avg),
            'volume_ratio': round(vol / vol_avg, 2) if vol_avg > 0 else 0,
        },
        'reasoning': reasons,
        'buy_score': buy_score,
        'sell_score': sell_score,
    }


def generate_live_signal(df, stop_loss_pct=3.0, exit1_pct=2.0, exit2_pct=5.0, exit3_pct=8.0,
                         force_direction='AUTO'):
    """
    Analyze the latest data and generate a current trade signal.

    Returns a dict with:
        signal: 'BUY', 'SELL', or 'NEUTRAL'
        current_price, rsi, sma_short, sma_long, volume, vol_avg
        buy_price, sell_price, stop_loss
        exit_plan: list of 3 staged exits
        reasoning: list of condition explanations
        strength: 'Strong', 'Moderate', 'Weak'
    """
    if len(df) < 52:
        return {'signal': 'NEUTRAL', 'error': 'Not enough data for analysis.'}

    latest = df.iloc[-1]
    prev = df.iloc[-2]

    price = float(latest['Close'])
    rsi_now = float(latest['RSI']) if not np.isnan(latest['RSI']) else None
    rsi_prev = float(prev['RSI']) if not np.isnan(prev['RSI']) else None
    sma_s = float(latest['SMA_Short']) if not np.isnan(latest['SMA_Short']) else None
    sma_l = float(latest['SMA_Long']) if not np.isnan(latest['SMA_Long']) else None
    vol = float(latest['Volume'])
    vol_avg = float(latest['Vol_Avg']) if not np.isnan(latest['Vol_Avg']) else None

    if rsi_now is None or sma_s is None or sma_l is None or vol_avg is None:
        return {'signal': 'NEUTRAL', 'error': 'Indicators not ready yet.'}

    # --- Evaluate BUY conditions ---
    buy_reasons = []
    buy_score = 0

    # RSI recovering from oversold
    if rsi_prev is not None and rsi_prev <= 30 and rsi_now > 30:
        buy_reasons.append('RSI crossed above 30 (oversold recovery)')
        buy_score += 3
    elif rsi_now < 40:
        buy_reasons.append(f'RSI is low at {rsi_now:.1f} (approaching oversold)')
        buy_score += 1

    # Price above short-term MA
    if price > sma_s:
        buy_reasons.append(f'Price ₹{price:.2f} is above SMA20 ₹{sma_s:.2f}')
        buy_score += 2
    # SMA short cross above SMA long
    prev_sma_s = float(prev['SMA_Short']) if not np.isnan(prev['SMA_Short']) else sma_s
    prev_sma_l = float(prev['SMA_Long']) if not np.isnan(prev['SMA_Long']) else sma_l
    if prev_sma_s <= prev_sma_l and sma_s > sma_l:
        buy_reasons.append('SMA20 crossed above SMA50 (Golden Cross)')
        buy_score += 3

    # Volume confirmation
    if vol > vol_avg:
        buy_reasons.append(f'Volume {vol:,.0f} exceeds average {vol_avg:,.0f}')
        buy_score += 2

    # --- Evaluate SELL conditions ---
    sell_reasons = []
    sell_score = 0

    # RSI dropping from overbought
    if rsi_prev is not None and rsi_prev >= 70 and rsi_now < 70:
        sell_reasons.append('RSI crossed below 70 (overbought reversal)')
        sell_score += 3
    elif rsi_now > 65:
        sell_reasons.append(f'RSI is high at {rsi_now:.1f} (approaching overbought)')
        sell_score += 1

    # Price below short-term MA
    if price < sma_s:
        sell_reasons.append(f'Price ₹{price:.2f} is below SMA20 ₹{sma_s:.2f}')
        sell_score += 2
    # Death cross
    if prev_sma_s >= prev_sma_l and sma_s < sma_l:
        sell_reasons.append('SMA20 crossed below SMA50 (Death Cross)')
        sell_score += 3

    # Volume confirms selling pressure
    if vol > vol_avg and price < float(prev['Close']):
        sell_reasons.append('High volume on price decline (selling pressure)')
        sell_score += 2

    # --- Determine signal ---
    if buy_score >= 5:
        signal = 'BUY'
        strength = 'Strong' if buy_score >= 7 else 'Moderate'
        reasons = buy_reasons
    elif sell_score >= 5:
        signal = 'SELL'
        strength = 'Strong' if sell_score >= 7 else 'Moderate'
        reasons = sell_reasons
    elif buy_score > sell_score and buy_score >= 3:
        signal = 'BUY'
        strength = 'Weak'
        reasons = buy_reasons
    elif sell_score > buy_score and sell_score >= 3:
        signal = 'SELL'
        strength = 'Weak'
        reasons = sell_reasons
    else:
        signal = 'NEUTRAL'
        strength = ''
        reasons = ['No clear directional signal — conditions are mixed.']

    # Apply direction override for trade plan
    if force_direction in ('BUY', 'SELL'):
        signal = force_direction
        if not strength:
            strength = 'Forced'
        reasons = sell_reasons if signal == 'SELL' else buy_reasons
        if not reasons:
            reasons = [f'Direction forced to {signal} by user.']

    # --- Compute trade plan with dynamic stop-loss levels (direction-aware) ---
    is_sell = signal == 'SELL'

    if is_sell:
        # SELL: SL above entry, targets below entry
        stop_loss = round(price * (1 + stop_loss_pct / 100), 2)
        exit1_price = round(price * (1 - exit1_pct / 100), 2)
        exit2_price = round(price * (1 - exit2_pct / 100), 2)
        exit3_price = round(price * (1 - exit3_pct / 100), 2)

        sl_after_exit1 = round(price, 2)                            # SL1 = breakeven
        sl_after_exit2 = round(exit1_price * (1 + 0.25 / 100), 2)  # SL2 = T1 + 0.25%
        sl_after_exit3 = round(exit2_price * (1 + 0.25 / 100), 2)  # SL3 = T2 + 0.25%

        exit_plan = [
            {'level': 'Target 1', 'target_pct': exit1_pct, 'target_price': exit1_price,
             'action': f'Book 33% at -{exit1_pct}%', 'new_sl': sl_after_exit1, 'new_sl_note': 'SL1 = Entry (breakeven)'},
            {'level': 'Target 2', 'target_pct': exit2_pct, 'target_price': exit2_price,
             'action': f'Book 50% remaining at -{exit2_pct}%', 'new_sl': sl_after_exit2, 'new_sl_note': f'SL2 = T1 + 0.25% buffer = {sl_after_exit2}'},
            {'level': 'Target 3', 'target_pct': exit3_pct, 'target_price': exit3_price,
             'action': f'Exit all at -{exit3_pct}% or RSI < 30', 'new_sl': sl_after_exit3, 'new_sl_note': f'SL3 = T2 + 0.25% buffer = {sl_after_exit3}'},
        ]
    else:
        # BUY / NEUTRAL: SL below entry, targets above entry
        stop_loss = round(price * (1 - stop_loss_pct / 100), 2)
        exit1_price = round(price * (1 + exit1_pct / 100), 2)
        exit2_price = round(price * (1 + exit2_pct / 100), 2)
        exit3_price = round(price * (1 + exit3_pct / 100), 2)

        sl_after_exit1 = round(price, 2)
        sl_after_exit2 = exit1_price
        sl_after_exit3 = exit2_price

        exit_plan = [
            {'level': 'Exit 1', 'target_pct': exit1_pct, 'target_price': exit1_price,
             'action': f'Book 33% at +{exit1_pct}%', 'new_sl': sl_after_exit1, 'new_sl_note': 'Move SL to entry (breakeven)'},
            {'level': 'Exit 2', 'target_pct': exit2_pct, 'target_price': exit2_price,
             'action': f'Book 50% of remaining at +{exit2_pct}%', 'new_sl': sl_after_exit2, 'new_sl_note': f'Move SL to Exit 1 (₹{sl_after_exit2})'},
            {'level': 'Exit 3', 'target_pct': exit3_pct, 'target_price': exit3_price,
             'action': f'Exit all at +{exit3_pct}% or RSI > 70', 'new_sl': sl_after_exit3, 'new_sl_note': f'Move SL to Exit 2 (₹{sl_after_exit3})'},
        ]

    risk_per_share = round(abs(stop_loss - price), 2)

    return {
        'signal': signal,
        'strength': strength,
        'current_price': round(price, 2),
        'buy_price': round(price, 2) if signal == 'BUY' else None,
        'sell_price': round(price, 2) if signal == 'SELL' else None,
        'stop_loss': stop_loss,
        'stop_loss_pct': stop_loss_pct,
        'risk_per_share': risk_per_share,
        'exit_plan': exit_plan,
        'indicators': {
            'rsi': round(rsi_now, 2),
            'sma_short': round(sma_s, 2),
            'sma_long': round(sma_l, 2),
            'sma_200': round(float(latest['SMA_200']), 2) if pd.notna(latest['SMA_200']) else None,
            'volume': int(vol),
            'vol_avg': int(vol_avg),
            'volume_ratio': round(vol / vol_avg, 2) if vol_avg > 0 else 0,
        },
        'reasoning': reasons,
        'buy_score': buy_score,
        'sell_score': sell_score,
    }


# ---------------------------------------------------------------------------
# Long-term signal generation (BUY only)
# ---------------------------------------------------------------------------
def generate_longterm_signal(df, stop_loss_pct=8.0, exit1_pct=10.0, exit2_pct=25.0, exit3_pct=50.0):
    """Long-term signal: EMA50/200 + RSI + Volume. BUY only, no SELL."""
    if len(df) < 52:
        return {'signal': 'NEUTRAL', 'error': 'Not enough data for long-term analysis.'}

    latest = df.iloc[-1]
    prev = df.iloc[-2]
    price = float(latest['Close'])

    def _safe(val):
        return float(val) if pd.notna(val) and not np.isnan(val) else None

    rsi_now = _safe(latest['RSI'])
    ema_50 = _safe(latest['EMA_50'])
    ema_200 = _safe(latest['EMA_200'])
    vol = float(latest['Volume'])
    vol_avg = _safe(latest['Vol_Avg'])

    if any(v is None for v in [rsi_now, ema_50, vol_avg]):
        return {'signal': 'NEUTRAL', 'error': 'Indicators not ready yet.'}

    buy_reasons = []
    buy_score = 0

    # EMA50 > EMA200 (uptrend)
    if ema_200 is not None and ema_50 > ema_200:
        buy_reasons.append(f'EMA50 \u20b9{ema_50:.2f} > EMA200 \u20b9{ema_200:.2f} (long-term uptrend)')
        buy_score += 3
        prev_ema_50 = _safe(prev['EMA_50']) or ema_50
        prev_ema_200 = _safe(prev['EMA_200']) or ema_200
        if prev_ema_50 <= prev_ema_200:
            buy_reasons.append('EMA50 crossed above EMA200 (Golden Cross)')
            buy_score += 2

    # Price above EMA50
    if price > ema_50:
        buy_reasons.append(f'Price \u20b9{price:.2f} above EMA50 \u20b9{ema_50:.2f}')
        buy_score += 2

    # RSI in accumulation zone
    if 30 <= rsi_now <= 60:
        buy_reasons.append(f'RSI {rsi_now:.1f} in accumulation zone (30-60)')
        buy_score += 2
    elif rsi_now < 30:
        buy_reasons.append(f'RSI {rsi_now:.1f} oversold (deep value opportunity)')
        buy_score += 3

    # Volume above average
    if vol_avg and vol > vol_avg:
        buy_reasons.append(f'Volume {vol:,.0f} above average {vol_avg:,.0f}')
        buy_score += 1

    # Price near EMA50 (dip-buy opportunity)
    if ema_50 and abs(price - ema_50) / price < 0.02:
        buy_reasons.append('Price near EMA50 support (potential dip entry)')
        buy_score += 1

    # Determine signal - BUY only
    if buy_score >= 7:
        signal, strength = 'BUY', 'Strong'
        reasons = buy_reasons
    elif buy_score >= 4:
        signal, strength = 'BUY', 'Moderate'
        reasons = buy_reasons
    elif buy_score >= 2:
        signal, strength = 'BUY', 'Weak'
        reasons = buy_reasons
    else:
        signal, strength = 'NEUTRAL', ''
        reasons = ['No clear long-term buying opportunity at current levels.']
        if ema_200 is not None and ema_50 < ema_200:
            reasons.append('EMA50 below EMA200 \u2014 long-term downtrend. Wait for reversal.')

    # SL: below EMA200 or swing low
    if signal == 'BUY':
        swing_low = _find_recent_swing_low(df, lookback=40)
        if ema_200 is not None and ema_200 < price:
            sl_level = round(min(ema_200, swing_low) if swing_low < price else ema_200, 2)
        else:
            sl_level = round(swing_low if swing_low < price else price * (1 - stop_loss_pct / 100), 2)
        actual_sl_pct = round((price - sl_level) / price * 100, 2)
        if actual_sl_pct < 1.0:
            sl_level = round(price * (1 - stop_loss_pct / 100), 2)
            actual_sl_pct = stop_loss_pct
    else:
        sl_level = round(price * (1 - stop_loss_pct / 100), 2)
        actual_sl_pct = stop_loss_pct

    exit1_price = round(price * (1 + exit1_pct / 100), 2)
    exit2_price = round(price * (1 + exit2_pct / 100), 2)
    exit3_price = round(price * (1 + exit3_pct / 100), 2)

    exit_plan = [
        {'level': 'Target 1', 'target_pct': exit1_pct, 'target_price': exit1_price,
         'action': f'Book 25% at +{exit1_pct}%', 'new_sl': round(price, 2),
         'new_sl_note': 'Move SL to entry (breakeven)'},
        {'level': 'Target 2', 'target_pct': exit2_pct, 'target_price': exit2_price,
         'action': f'Book 25% at +{exit2_pct}%', 'new_sl': exit1_price,
         'new_sl_note': f'Move SL to T1 (\u20b9{exit1_price})'},
        {'level': 'Target 3', 'target_pct': exit3_pct, 'target_price': exit3_price,
         'action': f'Trail remaining with EMA50', 'new_sl': exit2_price,
         'new_sl_note': f'Move SL to T2 (\u20b9{exit2_price})'},
    ]

    risk_per_share = round(abs(price - sl_level), 2)

    return {
        'signal': signal,
        'strength': strength,
        'current_price': round(price, 2),
        'buy_price': round(price, 2) if signal == 'BUY' else None,
        'sell_price': None,
        'stop_loss': sl_level,
        'stop_loss_pct': actual_sl_pct,
        'risk_per_share': risk_per_share,
        'trade_type': signal,
        'exit_plan': exit_plan,
        'indicators': {
            'rsi': round(rsi_now, 2),
            'ema_50': round(ema_50, 2) if ema_50 else None,
            'ema_200': round(ema_200, 2) if ema_200 else None,
            'volume': int(vol),
            'vol_avg': int(vol_avg) if vol_avg else 0,
            'volume_ratio': round(vol / vol_avg, 2) if vol_avg and vol_avg > 0 else 0,
        },
        'reasoning': reasons,
        'buy_score': buy_score,
        'sell_score': 0,
        'trading_mode': 'longterm',
    }


# ---------------------------------------------------------------------------
# Swing signal generation
# ---------------------------------------------------------------------------
def generate_swing_signal(df, stop_loss_pct=3.0, exit1_pct=3.0, exit2_pct=5.0, exit3_pct=10.0):
    """Swing signal: EMA21/50 + RSI + MACD. BUY or SELL."""
    if len(df) < 52:
        return {'signal': 'NEUTRAL', 'error': 'Not enough data for swing analysis.'}

    latest = df.iloc[-1]
    prev = df.iloc[-2]
    price = float(latest['Close'])

    def _safe(val):
        return float(val) if pd.notna(val) and not np.isnan(val) else None

    rsi_now = _safe(latest['RSI'])
    rsi_prev = _safe(prev['RSI'])
    ema_21 = _safe(latest['EMA_21'])
    ema_50 = _safe(latest['EMA_50'])
    macd = _safe(latest['MACD'])
    macd_sig = _safe(latest['MACD_Signal'])
    macd_hist = _safe(latest['MACD_Hist'])
    prev_macd_hist = _safe(prev['MACD_Hist'])
    vol = float(latest['Volume'])
    vol_avg = _safe(latest['Vol_Avg'])

    if any(v is None for v in [rsi_now, ema_21, ema_50, macd, macd_sig, vol_avg]):
        return {'signal': 'NEUTRAL', 'error': 'Indicators not ready yet.'}

    prev_ema_21 = _safe(prev['EMA_21']) or ema_21
    prev_ema_50 = _safe(prev['EMA_50']) or ema_50

    # --- BUY scoring ---
    buy_reasons = []
    buy_score = 0

    if ema_21 > ema_50:
        buy_reasons.append(f'EMA21 \u20b9{ema_21:.2f} > EMA50 \u20b9{ema_50:.2f} (uptrend)')
        buy_score += 2
    if prev_ema_21 <= prev_ema_50 and ema_21 > ema_50:
        buy_reasons.append('EMA21 crossed above EMA50 (bullish crossover)')
        buy_score += 3

    if price > ema_21:
        buy_reasons.append(f'Price \u20b9{price:.2f} above EMA21')
        buy_score += 1

    if rsi_prev and rsi_prev <= 40 and rsi_now > 40:
        buy_reasons.append(f'RSI recovered above 40 ({rsi_now:.1f})')
        buy_score += 2
    elif rsi_now and 40 <= rsi_now <= 65:
        buy_reasons.append(f'RSI {rsi_now:.1f} in healthy range')
        buy_score += 1

    if macd > macd_sig:
        buy_reasons.append(f'MACD {macd:.2f} > Signal {macd_sig:.2f}')
        buy_score += 2
    if prev_macd_hist and prev_macd_hist <= 0 and macd_hist > 0:
        buy_reasons.append('MACD histogram turned positive')
        buy_score += 1

    if vol > vol_avg:
        buy_reasons.append(f'Volume {vol:,.0f} above average')
        buy_score += 1

    # --- SELL scoring ---
    sell_reasons = []
    sell_score = 0

    if ema_21 < ema_50:
        sell_reasons.append(f'EMA21 \u20b9{ema_21:.2f} < EMA50 \u20b9{ema_50:.2f} (downtrend)')
        sell_score += 2
    if prev_ema_21 >= prev_ema_50 and ema_21 < ema_50:
        sell_reasons.append('EMA21 crossed below EMA50 (bearish crossover)')
        sell_score += 3

    if price < ema_21:
        sell_reasons.append(f'Price \u20b9{price:.2f} below EMA21')
        sell_score += 1

    if rsi_prev and rsi_prev >= 70 and rsi_now < 70:
        sell_reasons.append(f'RSI dropped from overbought ({rsi_now:.1f})')
        sell_score += 2
    elif rsi_now and rsi_now > 65:
        sell_reasons.append(f'RSI {rsi_now:.1f} approaching overbought')
        sell_score += 1

    if macd < macd_sig:
        sell_reasons.append(f'MACD {macd:.2f} < Signal {macd_sig:.2f}')
        sell_score += 2
    if prev_macd_hist and prev_macd_hist >= 0 and macd_hist < 0:
        sell_reasons.append('MACD histogram turned negative')
        sell_score += 1

    if vol > vol_avg and price < float(prev['Close']):
        sell_reasons.append('High volume on decline (selling pressure)')
        sell_score += 1

    # --- Determine signal ---
    if buy_score >= 5:
        signal = 'BUY'
        strength = 'Strong' if buy_score >= 8 else 'Moderate'
        reasons = buy_reasons
    elif sell_score >= 5:
        signal = 'SELL'
        strength = 'Strong' if sell_score >= 8 else 'Moderate'
        reasons = sell_reasons
    elif buy_score > sell_score and buy_score >= 3:
        signal = 'BUY'
        strength = 'Weak'
        reasons = buy_reasons
    elif sell_score > buy_score and sell_score >= 3:
        signal = 'SELL'
        strength = 'Weak'
        reasons = sell_reasons
    else:
        signal = 'NEUTRAL'
        strength = ''
        reasons = ['No clear swing signal \u2014 wait for EMA/MACD alignment.']

    is_sell = signal == 'SELL'

    if is_sell:
        swing_high = _find_recent_swing_high(df, lookback=30)
        sl_level = round(max(swing_high, price * (1 + stop_loss_pct / 100)), 2)
        actual_sl_pct = round((sl_level - price) / price * 100, 2)

        exit1_price = round(price * (1 - exit1_pct / 100), 2)
        exit2_price = round(price * (1 - exit2_pct / 100), 2)
        exit3_price = round(price * (1 - exit3_pct / 100), 2)

        sl_after_exit1 = round(price, 2)
        sl_after_exit2 = round(exit1_price * (1 + 0.25 / 100), 2)
        sl_after_exit3 = round(exit2_price * (1 + 0.25 / 100), 2)

        exit_plan = [
            {'level': 'Target 1', 'target_pct': exit1_pct, 'target_price': exit1_price,
             'action': f'Book 33% at -{exit1_pct}%', 'new_sl': sl_after_exit1,
             'new_sl_note': 'SL to entry (breakeven)'},
            {'level': 'Target 2', 'target_pct': exit2_pct, 'target_price': exit2_price,
             'action': f'Book 50% at -{exit2_pct}%', 'new_sl': sl_after_exit2,
             'new_sl_note': f'SL to T1 + buffer = \u20b9{sl_after_exit2}'},
            {'level': 'Target 3', 'target_pct': exit3_pct, 'target_price': exit3_price,
             'action': f'Exit all at -{exit3_pct}%', 'new_sl': sl_after_exit3,
             'new_sl_note': f'SL to T2 + buffer = \u20b9{sl_after_exit3}'},
        ]
    else:
        swing_low = _find_recent_swing_low(df, lookback=30)
        sl_level = round(min(swing_low, price * (1 - stop_loss_pct / 100)), 2)
        actual_sl_pct = round((price - sl_level) / price * 100, 2)
        if actual_sl_pct < 0.5:
            sl_level = round(price * (1 - stop_loss_pct / 100), 2)
            actual_sl_pct = stop_loss_pct

        exit1_price = round(price * (1 + exit1_pct / 100), 2)
        exit2_price = round(price * (1 + exit2_pct / 100), 2)
        exit3_price = round(price * (1 + exit3_pct / 100), 2)

        exit_plan = [
            {'level': 'Target 1', 'target_pct': exit1_pct, 'target_price': exit1_price,
             'action': f'Book 33% at +{exit1_pct}%', 'new_sl': round(price, 2),
             'new_sl_note': 'Move SL to entry (breakeven)'},
            {'level': 'Target 2', 'target_pct': exit2_pct, 'target_price': exit2_price,
             'action': f'Book 50% at +{exit2_pct}%', 'new_sl': exit1_price,
             'new_sl_note': f'Move SL to T1 (\u20b9{exit1_price})'},
            {'level': 'Target 3', 'target_pct': exit3_pct, 'target_price': exit3_price,
             'action': f'Exit all at +{exit3_pct}%', 'new_sl': exit2_price,
             'new_sl_note': f'Move SL to T2 (\u20b9{exit2_price})'},
        ]

    risk_per_share = round(abs(price - sl_level), 2)

    return {
        'signal': signal,
        'strength': strength,
        'current_price': round(price, 2),
        'buy_price': round(price, 2) if signal == 'BUY' else None,
        'sell_price': round(price, 2) if signal == 'SELL' else None,
        'stop_loss': sl_level,
        'stop_loss_pct': actual_sl_pct,
        'risk_per_share': risk_per_share,
        'trade_type': signal,
        'exit_plan': exit_plan,
        'indicators': {
            'rsi': round(rsi_now, 2),
            'ema_21': round(ema_21, 2),
            'ema_50': round(ema_50, 2),
            'macd': round(macd, 2),
            'macd_signal': round(macd_sig, 2),
            'macd_hist': round(macd_hist, 2),
            'volume': int(vol),
            'vol_avg': int(vol_avg),
            'volume_ratio': round(vol / vol_avg, 2) if vol_avg > 0 else 0,
        },
        'reasoning': reasons,
        'buy_score': buy_score,
        'sell_score': sell_score,
        'trading_mode': 'swing',
    }


# ---------------------------------------------------------------------------
# Breakout signal generation
# ---------------------------------------------------------------------------
def generate_breakout_signal(df, stop_loss_pct=2.0, exit1_pct=3.0, exit2_pct=5.0, exit3_pct=8.0):
    """Breakout signal: BB + Volume spike + Support/Resistance. BUY or SELL."""
    if len(df) < 30:
        return {'signal': 'NEUTRAL', 'error': 'Not enough data for breakout analysis.'}

    latest = df.iloc[-1]
    prev = df.iloc[-2]
    price = float(latest['Close'])

    def _safe(val):
        return float(val) if pd.notna(val) and not np.isnan(val) else None

    rsi_now = _safe(latest['RSI'])
    bb_upper = _safe(latest['BB_Upper'])
    bb_lower = _safe(latest['BB_Lower'])
    bb_mid = _safe(latest['BB_Mid'])
    ema_20 = _safe(latest['EMA_20'])
    vol = float(latest['Volume'])
    vol_avg = _safe(latest['Vol_Avg'])

    if any(v is None for v in [rsi_now, bb_upper, bb_lower, bb_mid, vol_avg]):
        return {'signal': 'NEUTRAL', 'error': 'Indicators not ready yet.'}

    # Identify nearby support / resistance from recent price action
    nearest_support = None
    nearest_resistance = None
    lookback = min(len(df) - 1, 60)
    if lookback >= 20:
        recent = df.iloc[-lookback:]
        support_levels = []
        resistance_levels = []
        for i in range(5, len(recent) - 5):
            low_val = float(recent['Low'].iloc[i])
            high_val = float(recent['High'].iloc[i])
            if low_val <= float(recent['Low'].iloc[max(0, i-5):i].min()) and \
               low_val <= float(recent['Low'].iloc[i+1:i+6].min()):
                support_levels.append(low_val)
            if high_val >= float(recent['High'].iloc[max(0, i-5):i].max()) and \
               high_val >= float(recent['High'].iloc[i+1:i+6].max()):
                resistance_levels.append(high_val)
        sups_below = [s for s in support_levels if s < price]
        res_above = [r for r in resistance_levels if r > price]
        nearest_support = max(sups_below) if sups_below else None
        nearest_resistance = min(res_above) if res_above else None

    vol_ratio = vol / vol_avg if vol_avg > 0 else 1.0
    bb_range = bb_upper - bb_lower if bb_upper and bb_lower else 1.0

    # --- BUY scoring (upside breakout) ---
    buy_reasons = []
    buy_score = 0

    if price > bb_upper:
        buy_reasons.append(f'Price \u20b9{price:.2f} broke above BB Upper \u20b9{bb_upper:.2f} (breakout)')
        buy_score += 3
    elif bb_range > 0 and (bb_upper - price) / bb_range < 0.1:
        buy_reasons.append('Price approaching BB Upper (near breakout)')
        buy_score += 1

    if vol_ratio >= 1.5:
        buy_reasons.append(f'Volume spike {vol_ratio:.1f}x average (breakout confirmation)')
        buy_score += 3
    elif vol_ratio >= 1.2:
        buy_reasons.append(f'Volume above average ({vol_ratio:.1f}x)')
        buy_score += 1

    if rsi_now and 50 < rsi_now < 80:
        buy_reasons.append(f'RSI {rsi_now:.1f} shows momentum without exhaustion')
        buy_score += 1

    if nearest_resistance and price > nearest_resistance:
        buy_reasons.append(f'Price above resistance \u20b9{nearest_resistance:.2f}')
        buy_score += 2

    if float(latest['Close']) > float(latest['Open']) and float(prev['Close']) > float(prev['Open']):
        buy_reasons.append('Consecutive bullish candles')
        buy_score += 1

    # --- SELL scoring (downside breakdown) ---
    sell_reasons = []
    sell_score = 0

    if price < bb_lower:
        sell_reasons.append(f'Price \u20b9{price:.2f} broke below BB Lower \u20b9{bb_lower:.2f} (breakdown)')
        sell_score += 3
    elif bb_range > 0 and (price - bb_lower) / bb_range < 0.1:
        sell_reasons.append('Price approaching BB Lower (near breakdown)')
        sell_score += 1

    if vol_ratio >= 1.5:
        sell_reasons.append(f'Volume spike {vol_ratio:.1f}x average (breakdown confirmation)')
        sell_score += 3
    elif vol_ratio >= 1.2:
        sell_reasons.append(f'Volume above average ({vol_ratio:.1f}x)')
        sell_score += 1

    if rsi_now and 20 < rsi_now < 50:
        sell_reasons.append(f'RSI {rsi_now:.1f} confirms weakness')
        sell_score += 1

    if nearest_support and price < nearest_support:
        sell_reasons.append(f'Price below support \u20b9{nearest_support:.2f}')
        sell_score += 2

    if float(latest['Close']) < float(latest['Open']) and float(prev['Close']) < float(prev['Open']):
        sell_reasons.append('Consecutive bearish candles')
        sell_score += 1

    # --- Determine signal ---
    if buy_score >= 5:
        signal = 'BUY'
        strength = 'Strong' if buy_score >= 8 else 'Moderate'
        reasons = buy_reasons
    elif sell_score >= 5:
        signal = 'SELL'
        strength = 'Strong' if sell_score >= 8 else 'Moderate'
        reasons = sell_reasons
    elif buy_score > sell_score and buy_score >= 3:
        signal = 'BUY'
        strength = 'Weak'
        reasons = buy_reasons
    elif sell_score > buy_score and sell_score >= 3:
        signal = 'SELL'
        strength = 'Weak'
        reasons = sell_reasons
    else:
        signal = 'NEUTRAL'
        strength = ''
        reasons = ['No breakout detected \u2014 price within normal range.']

    is_sell = signal == 'SELL'

    if is_sell:
        sl_level = round(bb_mid, 2) if bb_mid > price else round(price * (1 + stop_loss_pct / 100), 2)
        actual_sl_pct = round((sl_level - price) / price * 100, 2)

        exit1_price = round(price * (1 - exit1_pct / 100), 2)
        exit2_price = round(price * (1 - exit2_pct / 100), 2)
        exit3_price = round(price * (1 - exit3_pct / 100), 2)

        sl_after_exit1 = round(price, 2)
        sl_after_exit2 = round(exit1_price * (1 + 0.25 / 100), 2)
        sl_after_exit3 = round(exit2_price * (1 + 0.25 / 100), 2)

        exit_plan = [
            {'level': 'Target 1', 'target_pct': exit1_pct, 'target_price': exit1_price,
             'action': f'Book 33% at -{exit1_pct}%', 'new_sl': sl_after_exit1,
             'new_sl_note': 'SL to entry (breakeven)'},
            {'level': 'Target 2', 'target_pct': exit2_pct, 'target_price': exit2_price,
             'action': f'Book 50% at -{exit2_pct}%', 'new_sl': sl_after_exit2,
             'new_sl_note': f'SL to T1 + buffer = \u20b9{sl_after_exit2}'},
            {'level': 'Target 3', 'target_pct': exit3_pct, 'target_price': exit3_price,
             'action': f'Exit all at -{exit3_pct}%', 'new_sl': sl_after_exit3,
             'new_sl_note': f'SL to T2 + buffer = \u20b9{sl_after_exit3}'},
        ]
    else:
        sl_level = round(bb_mid, 2) if bb_mid and bb_mid < price else round(price * (1 - stop_loss_pct / 100), 2)
        actual_sl_pct = round((price - sl_level) / price * 100, 2)
        if actual_sl_pct < 0.5:
            sl_level = round(price * (1 - stop_loss_pct / 100), 2)
            actual_sl_pct = stop_loss_pct

        exit1_price = round(price * (1 + exit1_pct / 100), 2)
        exit2_price = round(price * (1 + exit2_pct / 100), 2)
        exit3_price = round(price * (1 + exit3_pct / 100), 2)

        exit_plan = [
            {'level': 'Target 1', 'target_pct': exit1_pct, 'target_price': exit1_price,
             'action': f'Book 33% at +{exit1_pct}%', 'new_sl': round(price, 2),
             'new_sl_note': 'Move SL to entry (breakeven)'},
            {'level': 'Target 2', 'target_pct': exit2_pct, 'target_price': exit2_price,
             'action': f'Book 50% at +{exit2_pct}%', 'new_sl': exit1_price,
             'new_sl_note': f'Move SL to T1 (\u20b9{exit1_price})'},
            {'level': 'Target 3', 'target_pct': exit3_pct, 'target_price': exit3_price,
             'action': f'Exit all at +{exit3_pct}%', 'new_sl': exit2_price,
             'new_sl_note': f'Move SL to T2 (\u20b9{exit2_price})'},
        ]

    risk_per_share = round(abs(price - sl_level), 2)

    return {
        'signal': signal,
        'strength': strength,
        'current_price': round(price, 2),
        'buy_price': round(price, 2) if signal == 'BUY' else None,
        'sell_price': round(price, 2) if signal == 'SELL' else None,
        'stop_loss': sl_level,
        'stop_loss_pct': actual_sl_pct,
        'risk_per_share': risk_per_share,
        'trade_type': signal,
        'exit_plan': exit_plan,
        'indicators': {
            'rsi': round(rsi_now, 2),
            'bb_upper': round(bb_upper, 2),
            'bb_mid': round(bb_mid, 2),
            'bb_lower': round(bb_lower, 2),
            'ema_20': round(ema_20, 2) if ema_20 else None,
            'volume': int(vol),
            'vol_avg': int(vol_avg),
            'volume_ratio': round(vol_ratio, 2),
            'nearest_support': round(nearest_support, 2) if nearest_support else None,
            'nearest_resistance': round(nearest_resistance, 2) if nearest_resistance else None,
        },
        'reasoning': reasons,
        'buy_score': buy_score,
        'sell_score': sell_score,
        'trading_mode': 'breakout',
    }


def run_backtest(df, stop_loss_pct=3.0, exit1_pct=2.0, exit2_pct=5.0, exit3_pct=8.0):
    """
    Run the RSI + Volume + MA backtest with staged exits.

    Returns:
        trades: list of completed trade dicts
        df: dataframe with signal columns added
    """
    close = df['Close'].values
    rsi = df['RSI'].values
    sma_short = df['SMA_Short'].values
    sma_long = df['SMA_Long'].values
    volume = df['Volume'].values
    vol_avg = df['Vol_Avg'].values
    dates = df.index

    n = len(df)
    signals = np.zeros(n)         # 1=buy, -1=sell, 0=hold
    exit_markers = np.zeros(n)    # 1=exit1, 2=exit2, 3=exit3
    stoploss_markers = np.zeros(n)

    trades = []
    position = None  # dict tracking current trade

    for i in range(1, n):
        # Skip if indicators not ready
        if np.isnan(rsi[i]) or np.isnan(sma_short[i]) or np.isnan(sma_long[i]) or np.isnan(vol_avg[i]):
            continue

        price = float(close[i])
        prev_rsi = float(rsi[i - 1]) if not np.isnan(rsi[i - 1]) else 50.0
        curr_rsi = float(rsi[i])

        # --- ENTRY LOGIC ---
        if position is None:
            rsi_cross_above_30 = prev_rsi <= 30 and curr_rsi > 30
            price_above_sma = price > float(sma_short[i])
            volume_confirm = float(volume[i]) > float(vol_avg[i])

            if rsi_cross_above_30 and price_above_sma and volume_confirm:
                signals[i] = 1
                position = {
                    'entry_date': dates[i],
                    'entry_price': price,
                    'stop_loss': price * (1 - stop_loss_pct / 100),
                    'exit1_hit': False,
                    'exit2_hit': False,
                    'exit3_hit': False,
                    'remaining_qty': 1.0,  # fraction of position
                    'partial_exits': [],
                }
            continue

        # --- EXIT LOGIC (in position) ---
        entry_price = position['entry_price']
        gain_pct = (price - entry_price) / entry_price * 100

        # Trailing stop-loss: raise stop if price moved favorably
        new_trailing_stop = price * (1 - stop_loss_pct / 100)
        if new_trailing_stop > position['stop_loss']:
            position['stop_loss'] = new_trailing_stop

        exit_reason = None

        # Check stop-loss
        if price <= position['stop_loss']:
            exit_reason = 'stop_loss'
            stoploss_markers[i] = 1

        # Check sell signal: RSI crosses below 70 + price below SMA + volume spike
        rsi_cross_below_70 = prev_rsi >= 70 and curr_rsi < 70
        price_below_sma = price < float(sma_short[i])
        volume_spike = float(volume[i]) > float(vol_avg[i])
        if rsi_cross_below_70 and price_below_sma and volume_spike:
            exit_reason = 'sell_signal'
            signals[i] = -1

        # Staged exits (partial profit booking)
        if exit_reason is None and not position['exit1_hit'] and gain_pct >= exit1_pct:
            position['exit1_hit'] = True
            qty_exited = position['remaining_qty'] * 0.33
            position['remaining_qty'] -= qty_exited
            position['partial_exits'].append({
                'date': str(dates[i].date()) if hasattr(dates[i], 'date') else str(dates[i]),
                'price': price,
                'gain_pct': round(gain_pct, 2),
                'qty_fraction': round(qty_exited, 4),
                'level': 'Exit 1 (+2%)',
            })
            exit_markers[i] = 1

        if exit_reason is None and not position['exit2_hit'] and gain_pct >= exit2_pct:
            position['exit2_hit'] = True
            qty_exited = position['remaining_qty'] * 0.5
            position['remaining_qty'] -= qty_exited
            position['partial_exits'].append({
                'date': str(dates[i].date()) if hasattr(dates[i], 'date') else str(dates[i]),
                'price': price,
                'gain_pct': round(gain_pct, 2),
                'qty_fraction': round(qty_exited, 4),
                'level': 'Exit 2 (+5%)',
            })
            exit_markers[i] = 2

        if exit_reason is None and not position['exit3_hit'] and (gain_pct >= exit3_pct or curr_rsi > 70):
            exit_reason = 'exit3'
            exit_markers[i] = 3

        # Full exit
        if exit_reason is not None:
            if exit_reason != 'exit3':
                signals[i] = -1
            else:
                signals[i] = -1

            trade = {
                'entry_date': str(position['entry_date'].date()) if hasattr(position['entry_date'], 'date') else str(position['entry_date']),
                'entry_price': round(position['entry_price'], 2),
                'exit_date': str(dates[i].date()) if hasattr(dates[i], 'date') else str(dates[i]),
                'exit_price': round(price, 2),
                'gain_pct': round(gain_pct, 2),
                'exit_reason': exit_reason,
                'partial_exits': position['partial_exits'],
                'stop_loss_final': round(position['stop_loss'], 2),
            }
            trades.append(trade)
            position = None

    # If still in a position at end, record as open
    if position is not None:
        final_price = float(close[-1])
        gain_pct = (final_price - position['entry_price']) / position['entry_price'] * 100
        trades.append({
            'entry_date': str(position['entry_date'].date()) if hasattr(position['entry_date'], 'date') else str(position['entry_date']),
            'entry_price': round(position['entry_price'], 2),
            'exit_date': 'OPEN',
            'exit_price': round(final_price, 2),
            'gain_pct': round(gain_pct, 2),
            'exit_reason': 'still_open',
            'partial_exits': position['partial_exits'],
            'stop_loss_final': round(position['stop_loss'], 2),
        })

    df['Signal'] = signals
    df['Exit_Marker'] = exit_markers
    df['StopLoss_Marker'] = stoploss_markers

    return trades, df


def compute_performance(trades):
    """Compute performance metrics from trade list."""
    closed = [t for t in trades if t['exit_reason'] != 'still_open']
    if not closed:
        return {
            'total_trades': 0,
            'win_rate': 0,
            'avg_gain_pct': 0,
            'avg_loss_pct': 0,
            'max_gain_pct': 0,
            'max_loss_pct': 0,
            'total_return_pct': 0,
            'max_drawdown_pct': 0,
            'open_trades': len([t for t in trades if t['exit_reason'] == 'still_open']),
        }

    gains = [t['gain_pct'] for t in closed]
    wins = [g for g in gains if g > 0]
    losses = [g for g in gains if g <= 0]

    # Drawdown from cumulative returns
    cum = np.cumsum(gains)
    peak = np.maximum.accumulate(cum)
    drawdown = cum - peak
    max_dd = float(np.min(drawdown)) if len(drawdown) > 0 else 0

    return {
        'total_trades': len(closed),
        'win_rate': round(len(wins) / len(closed) * 100, 1) if closed else 0,
        'avg_gain_pct': round(np.mean(wins), 2) if wins else 0,
        'avg_loss_pct': round(np.mean(losses), 2) if losses else 0,
        'max_gain_pct': round(max(gains), 2) if gains else 0,
        'max_loss_pct': round(min(gains), 2) if gains else 0,
        'total_return_pct': round(sum(gains), 2),
        'max_drawdown_pct': round(max_dd, 2),
        'open_trades': len([t for t in trades if t['exit_reason'] == 'still_open']),
    }
