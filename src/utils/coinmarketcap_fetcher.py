import requests
import pandas as pd
from datetime import datetime, timedelta

COINMARKETCAP_API_URL = "https://pro-api.coinmarketcap.com/v1/"

class CoinMarketCapFetcher:
    def __init__(self, api_key):
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({
            'Accepts': 'application/json',
            'X-CMC_PRO_API_KEY': self.api_key,
        })

    def get_top_cryptos(self, limit=100):
        """
        Returns a list of dicts with symbol, name, price (INR), 1h/24h change %, and market cap.
        """
        url = COINMARKETCAP_API_URL + "cryptocurrency/listings/latest"
        params = {
            'start': 1,
            'limit': limit,
            'convert': 'INR'
        }
        response = self.session.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        cryptos = []
        for crypto in data['data']:
            quote = crypto.get('quote', {}).get('INR', {})
            cryptos.append({
                'symbol': crypto.get('symbol'),
                'name': crypto.get('name'),
                'price_inr': quote.get('price'),
                'percent_change_1h': quote.get('percent_change_1h'),
                'percent_change_24h': quote.get('percent_change_24h'),
                'market_cap': quote.get('market_cap'),
            })
        return cryptos

    def get_ohlcv(self, symbol, interval='1h', limit=100):
        # CoinMarketCap OHLCV historical endpoint is only available for paid plans.
        # For free plans, we can use the 'quotes_historical' endpoint for daily data.
        url = COINMARKETCAP_API_URL + f"cryptocurrency/ohlcv/historical"
        params = {
            'symbol': symbol,
            'convert': 'USD',
            'time_start': (datetime.utcnow() - timedelta(days=limit)).strftime('%Y-%m-%d'),
            'time_end': datetime.utcnow().strftime('%Y-%m-%d'),
            'interval': interval
        }
        response = self.session.get(url, params=params)
        if response.status_code != 200:
            return None
        data = response.json()
        if 'data' not in data or 'quotes' not in data['data']:
            return None
        quotes = data['data']['quotes']
        df = pd.DataFrame([{
            'timestamp': q['timestamp'],
            'open': q['quote']['USD']['open'],
            'high': q['quote']['USD']['high'],
            'low': q['quote']['USD']['low'],
            'close': q['quote']['USD']['close'],
            'volume': q['quote']['USD']['volume']
        } for q in quotes])
        return df

# Usage example (replace 'YOUR_API_KEY' with your actual CoinMarketCap API key):
# fetcher = CoinMarketCapFetcher(api_key='YOUR_API_KEY')
# top_cryptos = fetcher.get_top_cryptos()
# btc_ohlcv = fetcher.get_ohlcv('BTC', interval='1d', limit=30)
