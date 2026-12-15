import pandas as pd
from src.analysis.patterns import PatternRecognition
from src.utils.coinmarketcap_fetcher import CoinMarketCapFetcher
from src.scanner.market_scanner import StockScanner
import os

def analyze_all_assets_and_format_table(api_client, db_manager, coinmarketcap_api_key, stock_limit=5, crypto_limit=5, timeframes=None, ohlcv_limit=100):
    """
    Analyze both stocks and cryptos, multi-timeframe, and format as a table.
    Returns a list of dicts with all required fields for table output.
    """
    if timeframes is None:
        timeframes = ['5m', '15m', '30m', '1h', '2h', '4h', '8h', '1d']
    # --- Crypto Analysis ---
    import concurrent.futures
    fetcher = CoinMarketCapFetcher(coinmarketcap_api_key)
    crypto_results = []
    top_cryptos = fetcher.get_top_cryptos(limit=crypto_limit)

    def analyze_crypto_timeframe(crypto, tf):
        symbol = crypto['symbol']
        name = crypto.get('name')
        price_inr = crypto.get('price_inr')
        percent_change_1h = crypto.get('percent_change_1h')
        percent_change_24h = crypto.get('percent_change_24h')
        market_cap = crypto.get('market_cap')
        df = fetcher.get_ohlcv(symbol, interval=tf, limit=ohlcv_limit)
        pattern_str = ''
        signal = 'No Signal'
        chart_pattern = ''
        buy_point = ''
        sell_point = ''
        upside_pct = ''
        downside_pct = ''
        confidence = 'Low'
        trade_horizon = ''
        short_term = ''
        long_term = ''
        notes = ''
        pattern_summary = []
        if df is not None and not df.empty:
            df = df.rename(columns={
                'open': 'open_price',
                'close': 'close_price',
                'high': 'high',
                'low': 'low',
                'volume': 'volume'
            })
            patterns = PatternRecognition.analyze_patterns(df)
            pattern_str = str(patterns)
            detected_patterns = []
            # Bullish patterns
            if patterns.get('ascending_triangle'):
                chart_pattern = 'Ascending Triangle'
                signal = 'BUY'
                notes = 'Flat resistance, rising support. Volume confirmation recommended.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Ascending Triangle')
            if patterns.get('cup_and_handle'):
                chart_pattern = 'Cup & Handle'
                signal = 'BUY'
                notes = 'U-shaped bottom, handle pullback. Watch for breakout volume.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Cup & Handle')
            if patterns.get('double_bottom'):
                chart_pattern = 'Double Bottom'
                signal = 'BUY'
                notes = 'Two troughs at similar levels. Bullish reversal.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Double Bottom')
            if patterns.get('bullish_flag'):
                chart_pattern = 'Bullish Flag'
                signal = 'BUY'
                notes = 'Sharp rise, then consolidation. Look for breakout.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Bullish Flag')
            if patterns.get('falling_wedge'):
                chart_pattern = 'Falling Wedge'
                signal = 'BUY'
                notes = 'Downward sloping, converging trendlines. Bullish breakout likely.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Falling Wedge')
            # Bearish patterns
            if patterns.get('head_and_shoulders'):
                chart_pattern = 'Head & Shoulders'
                signal = 'SELL'
                notes = 'Three peaks, middle highest. Bearish reversal. Neckline retest important.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Head & Shoulders')
            if patterns.get('descending_triangle'):
                chart_pattern = 'Descending Triangle'
                signal = 'SELL'
                notes = 'Flat support, falling resistance. Volume drop confirms.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Descending Triangle')
            if patterns.get('double_top'):
                chart_pattern = 'Double Top'
                signal = 'SELL'
                notes = 'Two peaks at similar levels. Bearish reversal.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Double Top')
            if patterns.get('bearish_flag'):
                chart_pattern = 'Bearish Flag'
                signal = 'SELL'
                notes = 'Sharp drop, then consolidation. Look for breakdown.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Bearish Flag')
            if patterns.get('rising_wedge'):
                chart_pattern = 'Rising Wedge'
                signal = 'SELL'
                notes = 'Upward sloping, converging trendlines. Bearish breakdown likely.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Rising Wedge')
            # Classic candlestick/other patterns
            if patterns.get('bullish_engulfing'):
                chart_pattern = 'Bullish Engulfing'
                signal = 'BUY'
                notes = 'Bullish reversal candlestick.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Bullish Engulfing')
            if patterns.get('bearish_engulfing'):
                chart_pattern = 'Bearish Engulfing'
                signal = 'SELL'
                notes = 'Bearish reversal candlestick.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Bearish Engulfing')
            if patterns.get('hammer'):
                chart_pattern = 'Hammer'
                signal = 'BUY'
                notes = 'Bullish reversal candlestick.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Hammer')
            if patterns.get('shooting_star'):
                chart_pattern = 'Shooting Star'
                signal = 'SELL'
                notes = 'Bearish reversal candlestick.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Shooting Star')
            if patterns.get('doji'):
                chart_pattern = 'Doji'
                signal = 'No Signal'
                notes = 'Indecision. Wait for confirmation.'
                detected_patterns.append(chart_pattern)
                pattern_summary.append('Doji')
            if patterns.get('breakout', {}).get('breakout'):
                chart_pattern = patterns.get('breakout', {}).get('type', 'Breakout')
                signal = 'BUY' if chart_pattern == 'RESISTANCE_BREAKOUT' else 'SELL'
                notes = f"Breakout detected: {chart_pattern}. Strength: {patterns.get('breakout', {}).get('strength', ''):.2f}%"
                detected_patterns.append(chart_pattern)
                pattern_summary.append(chart_pattern)
            if not detected_patterns and patterns.get('trend'):
                chart_pattern = patterns.get('trend')
                if chart_pattern == 'UPTREND':
                    signal = 'BUY'
                elif chart_pattern == 'DOWNTREND':
                    signal = 'SELL'
                else:
                    signal = 'No Signal'
                notes = f"Trend: {chart_pattern}"
                detected_patterns.append(chart_pattern)
                pattern_summary.append(chart_pattern)
            # Buy/Sell points (always fill)
            try:
                buy_point = float(df['close_price'].iloc[-1])
            except Exception:
                buy_point = ''
            if signal == 'BUY' and len(df['high']) > 0:
                sell_point = float(df['high'].max())
            elif signal == 'SELL' and len(df['low']) > 0:
                sell_point = float(df['low'].min())
            else:
                sell_point = float(df['close_price'].iloc[-1]) if len(df['close_price']) > 0 else ''
            # Upside/Downside % (always fill)
            try:
                if signal == 'BUY' and sell_point:
                    upside_pct = round(((sell_point - buy_point) / buy_point) * 100, 2)
                    downside_pct = round(((buy_point - float(df['low'].min())) / buy_point) * 100, 2)
                elif signal == 'SELL' and sell_point:
                    upside_pct = round(((buy_point - sell_point) / buy_point) * 100, 2)
                    downside_pct = round(((float(df['high'].max()) - buy_point) / buy_point) * 100, 2)
                else:
                    upside_pct = 0.0
                    downside_pct = 0.0
            except Exception:
                upside_pct = 0.0
                downside_pct = 0.0
            # Confidence (simple: based on pattern count)
            if len(detected_patterns) > 1:
                confidence = 'High'
            elif len(detected_patterns) == 1:
                confidence = 'Medium'
            else:
                confidence = 'Low'
            # Trade horizon (both fields)
            if tf in ['5m', '15m', '30m', '1h', '2h']:
                trade_horizon = 'Short-term'
                short_term = 'Yes'
                long_term = 'No'
            else:
                trade_horizon = 'Long-term'
                short_term = 'No'
                long_term = 'Yes'
            pattern_str = ', '.join(detected_patterns) if detected_patterns else chart_pattern
        return {
            'symbol': symbol,
            'name': name,
            'price_inr': price_inr,
            'percent_change_1h': percent_change_1h,
            'percent_change_24h': percent_change_24h,
            'market_cap': market_cap,
            'asset_type': 'crypto',
            'timeframe': tf,
            'pattern': pattern_str,
            'pattern_summary': pattern_summary,
            'signal': signal,
            'entry': buy_point,
            'exit': sell_point,
            'upside_pct': upside_pct,
            'downside_pct': downside_pct,
            'confidence': confidence,
            'short_term': short_term,
            'long_term': long_term,
            'notes': notes
        }

    # Parallelize crypto scan
    jobs = []
    for crypto in top_cryptos:
        for tf in timeframes:
            jobs.append((crypto, tf))

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as executor:
        future_to_job = {executor.submit(analyze_crypto_timeframe, crypto, tf): (crypto, tf) for crypto, tf in jobs}
        for future in concurrent.futures.as_completed(future_to_job):
            result = future.result()
            crypto_results.append(result)
    # --- Stock Analysis ---
    stock_results = []
    scanner = StockScanner(api_client, db_manager)
    tradeable = scanner.get_tradeable_stocks(limit=stock_limit)
    for symbol in tradeable:
        for tf in timeframes:
            try:
                instruments_df = api_client.get_instruments()
                stock_data = instruments_df[instruments_df['tradingsymbol'] == symbol]
                if stock_data.empty:
                    continue
                instrument_token = stock_data.iloc[0]['instrument_token']
                df = api_client.get_historical_data(
                    instrument_token=instrument_token,
                    interval=tf,
                    from_date=(pd.Timestamp.now() - pd.Timedelta(days=ohlcv_limit)).strftime('%Y-%m-%d'),
                    to_date=pd.Timestamp.now().strftime('%Y-%m-%d')
                )
                pattern_str = ''
                signal = 'No Signal'
                chart_pattern = ''
                buy_point = ''
                sell_point = ''
                upside_pct = ''
                downside_pct = ''
                confidence = 'Low'
                trade_horizon = ''
                short_term = ''
                long_term = ''
                notes = ''
                if df is not None and not df.empty:
                    df = df.rename(columns={
                        'open': 'open_price',
                        'close': 'close_price',
                        'high': 'high',
                        'low': 'low',
                        'volume': 'volume'
                    })
                    patterns = PatternRecognition.analyze_patterns(df)
                    pattern_str = str(patterns)
                    # Pattern summary and mapping (same as crypto)
                    detected_patterns = []
                    if patterns.get('bullish_engulfing'):
                        chart_pattern = 'Bullish Engulfing'
                        detected_patterns.append(chart_pattern)
                    if patterns.get('bearish_engulfing'):
                        chart_pattern = 'Bearish Engulfing'
                        detected_patterns.append(chart_pattern)
                    if patterns.get('hammer'):
                        chart_pattern = 'Hammer'
                        detected_patterns.append(chart_pattern)
                    if patterns.get('shooting_star'):
                        chart_pattern = 'Shooting Star'
                        detected_patterns.append(chart_pattern)
                    if patterns.get('doji'):
                        chart_pattern = 'Doji'
                        detected_patterns.append(chart_pattern)
                    if patterns.get('double_top'):
                        chart_pattern = 'Double Top'
                        detected_patterns.append(chart_pattern)
                    if patterns.get('double_bottom'):
                        chart_pattern = 'Double Bottom'
                        detected_patterns.append(chart_pattern)
                    if patterns.get('breakout', {}).get('breakout'):
                        chart_pattern = patterns.get('breakout', {}).get('type', 'Breakout')
                        detected_patterns.append(chart_pattern)
                    if not detected_patterns and patterns.get('trend'):
                        chart_pattern = patterns.get('trend')
                        detected_patterns.append(chart_pattern)
                    # Signal logic
                    if 'Bullish Engulfing' in detected_patterns or 'Hammer' in detected_patterns or 'Double Bottom' in detected_patterns or 'UPTREND' in detected_patterns:
                        signal = 'BUY'
                    elif 'Bearish Engulfing' in detected_patterns or 'Shooting Star' in detected_patterns or 'Double Top' in detected_patterns or 'DOWNTREND' in detected_patterns:
                        signal = 'SELL'
                    else:
                        signal = 'No Signal'
                    # Buy/Sell points (always fill)
                    try:
                        buy_point = float(df['close_price'].iloc[-1])
                    except Exception:
                        buy_point = ''
                    if signal == 'BUY' and len(df['high']) > 0:
                        sell_point = float(df['high'].max())
                    elif signal == 'SELL' and len(df['low']) > 0:
                        sell_point = float(df['low'].min())
                    else:
                        sell_point = float(df['close_price'].iloc[-1]) if len(df['close_price']) > 0 else ''
                    # Upside/Downside % (always fill)
                    try:
                        if signal == 'BUY' and sell_point:
                            upside_pct = round(((sell_point - buy_point) / buy_point) * 100, 2)
                            downside_pct = round(((buy_point - float(df['low'].min())) / buy_point) * 100, 2)
                        elif signal == 'SELL' and sell_point:
                            upside_pct = round(((buy_point - sell_point) / buy_point) * 100, 2)
                            downside_pct = round(((float(df['high'].max()) - buy_point) / buy_point) * 100, 2)
                        else:
                            upside_pct = 0.0
                            downside_pct = 0.0
                    except Exception:
                        upside_pct = 0.0
                        downside_pct = 0.0
                    # Confidence (simple: based on pattern count)
                    if len(detected_patterns) > 1:
                        confidence = 'High'
                    elif len(detected_patterns) == 1:
                        confidence = 'Medium'
                    else:
                        confidence = 'Low'
                    # Trade horizon (both fields)
                    if tf in ['5m', '15m', '30m', '1h', '2h']:
                        trade_horizon = 'Short-term'
                        short_term = 'Yes'
                        long_term = 'No'
                    else:
                        trade_horizon = 'Long-term'
                        short_term = 'No'
                        long_term = 'Yes'
                    pattern_str = ', '.join(detected_patterns) if detected_patterns else chart_pattern
                stock_results.append({
                    'symbol': symbol,
                    'asset_type': 'stock',
                    'timeframe': tf,
                    'pattern': pattern_str,
                    'signal': signal,
                    'entry': buy_point,
                    'exit': sell_point,
                    'upside_pct': upside_pct,
                    'downside_pct': downside_pct,
                    'confidence': confidence,
                    'short_term': short_term,
                    'long_term': long_term,
                    'notes': notes
                })
            except Exception:
                continue
    # Combine and return
    return crypto_results + stock_results
