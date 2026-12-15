"""EMA/VWAP/RVOL signal analysis, without order execution."""

from decimal import Decimal, InvalidOperation, ROUND_FLOOR

import numpy as np
import pandas as pd


def _ema_vwap_direction(row):
    bullish = row['EMA20'] > row['EMA50']
    bearish = row['EMA20'] < row['EMA50']
    above = row['Close'] > row['VWAP']
    below = row['Close'] < row['VWAP']
    volume_ok = row['RVOL'] > 2
    return 'BUY' if bullish and above and volume_ok else (
        'SELL' if bearish and below and volume_ok else 'NEUTRAL')


def _ema_vwap_levels(row, signal):
    direction = 1 if signal == 'BUY' else -1
    entry = float(row['Close'])
    risk = 1.5 * float(row['ATR'])
    levels = {
        'entry': round(entry, 2),
        'stop_loss': round(entry - direction * risk, 2),
        'targets': [round(entry + direction * risk * r, 2) for r in (2, 3, 5)],
    }
    if min([levels['stop_loss']] + levels['targets']) <= 0:
        raise ValueError('ATR-based stop or target is not a positive price.')
    if (levels['entry'] - levels['stop_loss']) * direction <= 0:
        raise ValueError('ATR-based risk is too small to display at two decimal places.')
    return levels


def ema_vwap_history(df):
    """Return each completed candle's valid strategy signal using its computed indicators."""
    history = []
    for index, (_, row) in enumerate(df.iterrows()):
        required = row[['EMA20', 'EMA50', 'VWAP', 'RVOL', 'ATR']]
        signal = 'NEUTRAL'
        if index >= 49 and np.isfinite(required.to_numpy(dtype=float)).all() and row['ATR'] > 0:
            signal = _ema_vwap_direction(row)
            if signal != 'NEUTRAL':
                try:
                    _ema_vwap_levels(row, signal)
                except ValueError:
                    signal = 'NEUTRAL'
        history.append(signal)
    return history


def completed_candles(df, timeframe, now=None):
    """Keep only candles whose scheduled NSE candle end has passed."""
    index = pd.DatetimeIndex(df.index)
    if index.tz is None:
        index = index.tz_localize('Asia/Kolkata')
    else:
        index = index.tz_convert('Asia/Kolkata')
    now = pd.Timestamp.now(tz='Asia/Kolkata') if now is None else pd.Timestamp(now)
    now = now.tz_localize('Asia/Kolkata') if now.tzinfo is None else now.tz_convert('Asia/Kolkata')
    day = index.normalize()
    market_close = day + pd.Timedelta(hours=15, minutes=30)
    intervals = {'5m': 5, '15m': 15, '30m': 30, '1h': 60}
    if timeframe in intervals:
        end = index + pd.Timedelta(minutes=intervals[timeframe])
        end = end.where(end <= market_close, market_close)
    elif timeframe == '1d':
        end = market_close
    elif timeframe == '1wk':
        end = market_close + pd.to_timedelta(4 - index.dayofweek, unit='D')
    elif timeframe == '1mo':
        end = (day + pd.offsets.MonthEnd(0)) + pd.Timedelta(hours=15, minutes=30)
    else:
        raise ValueError('Unsupported timeframe.')
    return df.loc[(index <= now) & (end <= now)].copy()


def analyze_ema_vwap(df, intraday):
    """Compute indicators and a rule-alignment score using completed OHLCV bars."""
    columns = ['Open', 'High', 'Low', 'Close', 'Volume']
    if len(df) < 50:
        raise ValueError('At least 50 completed candles are required.')
    if not df.index.is_monotonic_increasing or df.index.has_duplicates:
        raise ValueError('Candle timestamps must be unique and ordered.')
    if any(column not in df for column in columns):
        raise ValueError('Incomplete OHLCV data.')
    values = df[columns].apply(pd.to_numeric, errors='coerce')
    if (not np.isfinite(values.to_numpy()).all() or
            (values[['Open', 'High', 'Low', 'Close']] <= 0).any().any() or
            (values['Volume'] < 0).any() or
            (values['High'] < values[['Open', 'Close', 'Low']].max(axis=1)).any() or
            (values['Low'] > values[['Open', 'Close', 'High']].min(axis=1)).any()):
        raise ValueError('Invalid OHLCV data; analysis unavailable.')
    df = df.copy()
    df[columns] = values
    close, high, low, volume = (df[c] for c in ('Close', 'High', 'Low', 'Volume'))
    df['EMA20'] = close.ewm(span=20, adjust=False, min_periods=20).mean()
    df['EMA50'] = close.ewm(span=50, adjust=False, min_periods=50).mean()
    typical = (high + low + close) / 3
    if intraday:
        index = pd.DatetimeIndex(df.index)
        if index.tz is not None:
            index = index.tz_convert('Asia/Kolkata')
        session = index.date
        numerator = (typical * volume).groupby(session).cumsum()
        denominator = volume.groupby(session).cumsum()
    else:
        numerator = (typical * volume).rolling(20, min_periods=20).sum()
        denominator = volume.rolling(20, min_periods=20).sum()
    df['VWAP'] = numerator / denominator.replace(0, np.nan)
    df['VolumeAverage'] = volume.shift(1).rolling(20, min_periods=20).mean()
    df['RVOL'] = volume / df['VolumeAverage'].replace(0, np.nan)
    previous_close = close.shift(1)
    true_range = pd.concat([high - low, (high - previous_close).abs(),
                            (low - previous_close).abs()], axis=1).max(axis=1)
    seed = pd.Series(np.nan, index=df.index)
    seed.iloc[13] = true_range.iloc[:14].mean()
    seed.iloc[14:] = true_range.iloc[14:]
    df['ATR'] = seed.ewm(alpha=1 / 14, adjust=False).mean()
    last = df.iloc[-1]
    required = last[['EMA20', 'EMA50', 'VWAP', 'RVOL', 'ATR']]
    if not np.isfinite(required.to_numpy(dtype=float)).all() or last['ATR'] <= 0:
        raise ValueError('VWAP, RVOL or ATR unavailable for the latest candle.')

    bullish = last['EMA20'] > last['EMA50']
    bearish = last['EMA20'] < last['EMA50']
    above = last['Close'] > last['VWAP']
    below = last['Close'] < last['VWAP']
    volume_ok = last['RVOL'] > 2
    signal = _ema_vwap_direction(last)
    score = (40 if bullish or bearish else 0) + (
        30 if (bullish and above) or (bearish and below) else 0
    ) + (30 if volume_ok else 0)
    levels = None
    if signal != 'NEUTRAL':
        levels = _ema_vwap_levels(last, signal)
    reasons = [
        'EMA 20 above EMA 50' if bullish else 'EMA 20 below EMA 50' if bearish else 'EMA 20 equals EMA 50',
        'Price above VWAP' if above else 'Price below VWAP' if below else 'Price equals VWAP',
        'RVOL above 2x' if volume_ok else 'RVOL not above 2x',
    ]
    return df, {
        'signal': signal, 'alignment_score': score, 'levels': levels,
        'reasoning': reasons,
        'indicators': {
            'ema20': round(float(last['EMA20']), 2),
            'ema50': round(float(last['EMA50']), 2),
            'vwap': round(float(last['VWAP']), 2),
            'rvol': round(float(last['RVOL']), 2),
            'atr': round(float(last['ATR']), 2),
        },
    }


def compare_strategies(existing, quant, entry_price, budget, max_loss):
    """Compare signals and size a long setup against both cash and risk limits."""
    def money(value, label):
        if len(str(value)) > 32:
            raise ValueError(f'{label} must be a positive monetary amount.')
        try:
            number = Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise ValueError(f'{label} must be a positive monetary amount.') from None
        if not number.is_finite() or not Decimal('0.01') <= number <= Decimal('1000000000000'):
            raise ValueError(f'{label} must be between 0.01 and 1,000,000,000,000.')
        return number

    budget = money(budget, 'Budget')
    max_loss = money(max_loss, 'Maximum loss')
    entry = money(entry_price, 'Entry price').quantize(Decimal('0.01'))
    result = {'signal': 'NO SETUP', 'message': 'Both strategies must agree on BUY or SELL.'}
    if existing.get('error'):
        result['message'] = 'Existing strategy is unavailable; no final setup.'
        return result
    if existing.get('signal') != quant.get('signal'):
        return result
    direction = quant.get('signal')
    if direction == 'SELL':
        return {'signal': 'SELL', 'entry': float(entry),
                'message': 'Both strategies indicate SELL. Short setup only; no investment amount.'}
    if direction != 'BUY':
        return result

    try:
        old_stop = money(existing.get('stop_loss'), 'Existing stop loss')
        new_stop = money((quant.get('levels') or {}).get('stop_loss'), 'EMA/VWAP stop loss')
    except ValueError:
        return {'signal': 'NO SETUP', 'message': 'A valid stop loss is unavailable; no final setup.'}
    if old_stop >= entry or new_stop >= entry:
        return {'signal': 'NO SETUP', 'message': 'Both BUY stop losses must be below entry.'}
    stop = min(old_stop, new_stop)
    risk = entry - stop
    quantity = 100000
    if budget < entry * quantity:
        quantity = int((budget / entry).to_integral_value(rounding=ROUND_FLOOR))
    if max_loss < risk * quantity:
        quantity = int((max_loss / risk).to_integral_value(rounding=ROUND_FLOOR))
    if quantity < 1:
        return {'signal': 'NO SETUP', 'message': 'Budget or maximum loss does not cover one share.'}
    return {
        'signal': 'BUY', 'entry': float(entry), 'stop_loss': float(stop),
        'quantity': quantity, 'amount': float(entry * quantity),
        'estimated_loss': float(risk * quantity),
        'message': 'Size uses the wider stop and excludes fees, slippage and gaps.',
    }
