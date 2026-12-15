import pandas as pd
from src.analysis.patterns import PatternRecognition
from src.utils.coinmarketcap_fetcher import CoinMarketCapFetcher
import os

def analyze_crypto_patterns_multi_timeframe(api_key, top_n=5, timeframes=None, ohlcv_limit=100):
    """
    Fetch top N cryptos and analyze patterns across multiple timeframes.
    Returns a list of dicts with symbol, timeframe, pattern results.
    """
    if timeframes is None:
        timeframes = ['1d', '4h', '1h', '30m', '15m', '5m']
    fetcher = CoinMarketCapFetcher(api_key)
    results = []
    top_cryptos = fetcher.get_top_cryptos(limit=top_n)
    for symbol in top_cryptos:
        for tf in timeframes:
            df = fetcher.get_ohlcv(symbol, interval=tf, limit=ohlcv_limit)
            if df is not None and not df.empty:
                # Ensure columns match pattern recognition expectations
                df = df.rename(columns={
                    'open': 'open_price',
                    'close': 'close_price',
                    'high': 'high',
                    'low': 'low',
                    'volume': 'volume'
                })
                patterns = PatternRecognition.analyze_patterns(df)
                results.append({
                    'symbol': symbol,
                    'asset_type': 'crypto',
                    'timeframe': tf,
                    'patterns': patterns
                })
            else:
                results.append({
                    'symbol': symbol,
                    'asset_type': 'crypto',
                    'timeframe': tf,
                    'patterns': 'No data'
                })
    return results
