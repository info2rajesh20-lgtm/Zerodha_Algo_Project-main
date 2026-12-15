"""
Stock Scanner Module
Scans the market for trading opportunities
"""

import logging
import pandas as pd
from typing import List, Dict, Optional
from datetime import datetime, timedelta
import time

logger = logging.getLogger(__name__)


class StockScanner:
    """Scans stocks for trading opportunities"""
    
    def __init__(self, api_client, db_manager):
        """
        Initialize scanner
        
        Args:
            api_client: Zerodha API client
            db_manager: Database manager instance
        """
        self.api_client = api_client
        self.db_manager = db_manager
        self.scan_results = []
        self.last_scan_time = None
    
    def get_tradeable_stocks(self, limit: int = 500) -> List[str]:
        """
        Get list of tradeable stocks
        
        Args:
            limit: Maximum number of stocks to scan
            
        Returns:
            List of trading symbols
        """
        try:
            instruments_df = self.api_client.get_instruments()
            
            # Filter for NSE equity stocks
            nse_stocks = instruments_df[
                (instruments_df['exchange'] == 'NSE') &
                (instruments_df['segment'] == 'NSE')
            ].copy()
            
            # Get top stocks by market activity (simple filter)
            # In production, you might use volume, market cap, etc.
            top_stocks = nse_stocks['tradingsymbol'].head(limit).tolist()
            
            logger.info(f"Retrieved {len(top_stocks)} tradeable stocks")
            return top_stocks
        except Exception as e:
            logger.error(f"Failed to get tradeable stocks: {str(e)}")
            return []
    
    def analyze_stock(self, symbol: str) -> Optional[Dict]:
        """
        Analyze a single stock
        
        Args:
            symbol: Stock trading symbol
            
        Returns:
            Dictionary with analysis results or None
        """
        try:
            from src.analysis import TechnicalIndicators, PatternRecognition, SignalGenerator
            
            # Get instrument token
            instruments_df = self.api_client.get_instruments()
            stock_data = instruments_df[instruments_df['tradingsymbol'] == symbol]
            
            if stock_data.empty:
                logger.warning(f"Symbol {symbol} not found")
                return None
            
            instrument_token = stock_data.iloc[0]['instrument_token']
            
            # Get historical data (last 100 days)
            df = self.api_client.get_historical_data(
                instrument_token=instrument_token,
                interval='day',
                from_date=(datetime.now() - timedelta(days=100)).strftime('%Y-%m-%d'),
                to_date=datetime.now().strftime('%Y-%m-%d')
            )
            
            if df.empty:
                logger.warning(f"No historical data for {symbol}")
                return None
            
            # Calculate indicators
            df = TechnicalIndicators.calculate_all_indicators(df)
            
            # Get current price
            quote = self.api_client.get_quote([symbol])
            current_price = quote[symbol]['last_price']
            
            # Analyze patterns
            patterns = PatternRecognition.analyze_patterns(df)
            
            # Generate signals
            signals = SignalGenerator.generate_signals(df)
            
            # Determine recommendation
            recommendation = self._determine_recommendation(patterns, signals, current_price)
            
            result = {
                'symbol': symbol,
                'current_price': current_price,
                'recommendation': recommendation['type'],
                'confidence': recommendation['confidence'],
                'entry_price': recommendation.get('entry_price'),
                'target_price': recommendation.get('target_price'),
                'stop_loss': recommendation.get('stop_loss'),
                'patterns': patterns,
                'signals': signals,
                'indicators': {
                    'RSI': df['RSI'].iloc[-1],
                    'MACD': df['MACD'].iloc[-1],
                    'Stoch_K': df['Stoch_K'].iloc[-1],
                    'ADX': df['ADX'].iloc[-1],
                },
                'volume': df['volume'].iloc[-1],
                'timestamp': datetime.now()
            }
            
            return result
        except Exception as e:
            logger.error(f"Failed to analyze stock {symbol}: {str(e)}")
            return None
    
    def _determine_recommendation(self, patterns: Dict, signals: Dict, 
                                 current_price: float) -> Dict:
        """
        Determine final recommendation from patterns and signals
        
        Args:
            patterns: Pattern analysis results
            signals: Signal analysis results
            current_price: Current stock price
            
        Returns:
            Dictionary with recommendation
        """
        # Count bullish and bearish indicators
        bullish_score = 0
        bearish_score = 0
        
        # Patterns
        if patterns.get('golden_cross'):
            bullish_score += 3
        if patterns.get('death_cross'):
            bearish_score += 3
        
        if patterns.get('bullish_engulfing'):
            bullish_score += 2
        if patterns.get('bearish_engulfing'):
            bearish_score += 2
        
        if patterns.get('hammer'):
            bullish_score += 1
        if patterns.get('shooting_star'):
            bearish_score += 1
        
        if patterns.get('double_bottom'):
            bullish_score += 2
        if patterns.get('double_top'):
            bearish_score += 2
        
        breakout = patterns.get('breakout', {})
        if breakout.get('type') == 'RESISTANCE_BREAKOUT':
            bullish_score += 2
        elif breakout.get('type') == 'SUPPORT_BREAKOUT':
            bearish_score += 2
        
        # Signals
        if signals.get('buy', {}).get('signal') == 'BUY':
            bullish_score += signals['buy'].get('confidence', 0) / 20
        if signals.get('sell', {}).get('signal') == 'SELL':
            bearish_score += signals['sell'].get('confidence', 0) / 20
        
        # Determine recommendation
        total_score = bullish_score + bearish_score
        if total_score == 0:
            return {'type': 'HOLD', 'confidence': 50}
        
        bullish_percent = (bullish_score / total_score) * 100
        
        if bullish_percent >= 70:
            rec_type = 'BUY'
            confidence = min(bullish_percent, 95)
        elif bullish_percent <= 30:
            rec_type = 'SELL'
            confidence = min(100 - bullish_percent, 95)
        else:
            rec_type = 'HOLD'
            confidence = 50
        
        # Get entry/target/SL from signals if applicable
        result = {
            'type': rec_type,
            'confidence': confidence,
        }
        
        if rec_type == 'BUY' and 'buy' in signals:
            buy_signal = signals['buy']
            if buy_signal.get('signal') == 'BUY':
                result['entry_price'] = buy_signal.get('entry_price', current_price)
                result['target_price'] = buy_signal.get('target_price')
                result['stop_loss'] = buy_signal.get('stop_loss')
        elif rec_type == 'SELL' and 'sell' in signals:
            sell_signal = signals['sell']
            if sell_signal.get('signal') == 'SELL':
                result['entry_price'] = sell_signal.get('exit_price', current_price)
                result['target_price'] = sell_signal.get('target_price')
                result['stop_loss'] = sell_signal.get('stop_loss')
        
        return result
    
    def scan_market(self, symbols: List[str] = None, limit: int = 100) -> List[Dict]:
        """
        Scan market for trading opportunities
        
        Args:
            symbols: List of symbols to scan (if None, uses top traded)
            limit: Maximum number of symbols to analyze
            
        Returns:
            List of analysis results
        """
        logger.info("Starting market scan...")
        self.last_scan_time = datetime.now()
        
        if symbols is None:
            symbols = self.get_tradeable_stocks(limit=limit)
        else:
            symbols = symbols[:limit]
        
        results = []
        for i, symbol in enumerate(symbols):
            try:
                logger.info(f"Analyzing {symbol} ({i+1}/{len(symbols)})")
                analysis = self.analyze_stock(symbol)
                
                if analysis:
                    results.append(analysis)
                    
                    # Rate limiting - avoid API throttling
                    if (i + 1) % 10 == 0:
                        time.sleep(1)
                
            except Exception as e:
                logger.error(f"Error scanning {symbol}: {str(e)}")
                continue
        
        # Sort by confidence (highest first)
        results = sorted(results, key=lambda x: x['confidence'], reverse=True)
        
        self.scan_results = results
        logger.info(f"Scan complete: analyzed {len(results)} stocks")
        
        return results
    
    def get_buy_recommendations(self, min_confidence: float = 70) -> List[Dict]:
        """
        Get current buy recommendations
        
        Args:
            min_confidence: Minimum confidence threshold
            
        Returns:
            List of buy recommendations
        """
        buy_recs = [
            r for r in self.scan_results
            if r['recommendation'] == 'BUY' and r['confidence'] >= min_confidence
        ]
        return sorted(buy_recs, key=lambda x: x['confidence'], reverse=True)
    
    def get_sell_recommendations(self, min_confidence: float = 70) -> List[Dict]:
        """
        Get current sell recommendations
        
        Args:
            min_confidence: Minimum confidence threshold
            
        Returns:
            List of sell recommendations
        """
        sell_recs = [
            r for r in self.scan_results
            if r['recommendation'] == 'SELL' and r['confidence'] >= min_confidence
        ]
        return sorted(sell_recs, key=lambda x: x['confidence'], reverse=True)
    
    def get_scan_summary(self) -> Dict:
        """
        Get summary of last scan
        
        Returns:
            Dictionary with scan statistics
        """
        if not self.scan_results:
            return {'status': 'NO_SCAN_YET'}
        
        buy_count = len(self.get_buy_recommendations())
        sell_count = len(self.get_sell_recommendations())
        hold_count = len([r for r in self.scan_results if r['recommendation'] == 'HOLD'])
        
        return {
            'status': 'COMPLETED',
            'last_scan_time': self.last_scan_time,
            'total_analyzed': len(self.scan_results),
            'buy_signals': buy_count,
            'sell_signals': sell_count,
            'hold_signals': hold_count,
            'top_buy': self.get_buy_recommendations(min_confidence=60)[:5] if buy_count > 0 else [],
            'top_sell': self.get_sell_recommendations(min_confidence=60)[:5] if sell_count > 0 else [],
        }


__all__ = ['StockScanner']
