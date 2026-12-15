# Penny Stock Radar – India Edition
# Screener logic for Indian penny stocks as per requirements

import datetime
from typing import List, Dict

# Placeholder for data source imports (e.g., yfinance, NSEpy, custom DB, etc.)

class PennyStockRadar:
    def __init__(self, stock_data_provider):
        self.provider = stock_data_provider

    def screen(self) -> List[Dict]:
        # Fetch all stocks with required base info
        stocks = self.provider.get_all_stocks()
        results = []
        for stock in stocks:
            # 1. Definition filters
            if not self._is_penny_stock(stock):
                continue
            # 2. Core filters
            if not self._passes_core_filters(stock):
                continue
            # 3. Risk flags
            risk_flags, risk_score = self._risk_flags(stock)
            # 4. Momentum indicators
            momentum = self._momentum_indicators(stock)
            # 5. Output formatting
            results.append({
                'symbol': stock['symbol'],
                'name': stock['name'],
                'sector': stock.get('sector', 'Unknown'),
                'price': stock['price'],
                'market_cap': stock['market_cap'],
                'volume': stock['avg_volume'],
                'promoter_holding': stock['promoter_holding'],
                'debt_to_equity': stock['debt_to_equity'],
                'revenue_growth': stock['revenue_growth'],
                'cash_flow': stock['cash_flow'],
                'risk_flags': risk_flags,
                'risk_score': risk_score,
                'liquidity_rank': stock.get('liquidity_rank', None),
                'momentum': momentum,
            })
        return results

    def _is_penny_stock(self, stock):
        return (
            stock['price'] < 50 and
            stock['market_cap'] < 500e7 and  # 500 crore in INR (10M = 1 crore)
            stock['exchange'] in {'NSE', 'BSE'} and
            stock['listing_age'] >= 365
        )

    def _passes_core_filters(self, stock):
        return (
            stock['avg_volume'] > 100000 and
            stock['promoter_holding'] > 40 and
            stock['promoter_holding_stable'] and
            stock['debt_to_equity'] < 1.0 and
            stock['revenue_growth'] > 15 and
            stock['cash_flow'] > 0
        )

    def _risk_flags(self, stock):
        flags = []
        if stock.get('promoter_pledge', 0) > 20:
            flags.append('High promoter pledge')
        if stock.get('equity_dilution', False):
            flags.append('Frequent equity dilution')
        if stock.get('auditor_qualification', False):
            flags.append('Auditor qualification in report')
        if stock.get('insider_selling', False):
            flags.append('Sudden insider selling')
        score = 'Low' if not flags else ('High' if len(flags) > 2 else 'Medium')
        return flags, score

    def _momentum_indicators(self, stock):
        return {
            'dma_crossover': stock.get('dma_50') > stock.get('dma_200'),
            'rsi': stock.get('rsi', 0),
            'macd_weekly_positive': stock.get('macd_weekly', 0) > 0
        }
