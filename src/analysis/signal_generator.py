"""
Signal Generator Module
Generate trading signals based on indicators and patterns
"""

import pandas as pd
from typing import Dict, List, Tuple
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class SignalGenerator:
    """Generates trading signals from technical analysis"""
    
    @staticmethod
    def calculate_signal_score(data: Dict) -> Tuple[float, str]:
        """
        Calculate confidence score for a signal (0-100)
        
        Args:
            data: Dictionary with indicator values
            
        Returns:
            Tuple of (confidence_score, signal_type)
        """
        score = 0
        bullish_signals = 0
        bearish_signals = 0
        
        # RSI (Relative Strength Index)
        if 'RSI' in data and data['RSI'] is not None:
            if data['RSI'] < 30:
                bullish_signals += 2
            elif data['RSI'] > 70:
                bearish_signals += 2
            elif 30 <= data['RSI'] <= 70:
                bullish_signals += 1 if data['RSI'] < 50 else 0
                bearish_signals += 1 if data['RSI'] > 50 else 0
        
        # MACD
        if 'MACD' in data and 'MACD_Signal' in data:
            if data['MACD'] is not None and data['MACD_Signal'] is not None:
                if data['MACD'] > data['MACD_Signal']:
                    bullish_signals += 2
                else:
                    bearish_signals += 2
        
        # Moving Averages
        if 'SMA_20' in data and 'SMA_50' in data and 'SMA_200' in data:
            sma_20 = data['SMA_20']
            sma_50 = data['SMA_50']
            sma_200 = data['SMA_200']
            
            if sma_20 is not None and sma_50 is not None and sma_200 is not None:
                current_price = data.get('close_price')
                
                # Price above all MAs
                if current_price > sma_20 > sma_50 > sma_200:
                    bullish_signals += 3
                # Price below all MAs
                elif current_price < sma_20 < sma_50 < sma_200:
                    bearish_signals += 3
                # Golden Cross
                elif sma_50 > sma_200:
                    bullish_signals += 2
                # Death Cross
                elif sma_50 < sma_200:
                    bearish_signals += 2
        
        # Bollinger Bands
        if 'BB_Upper' in data and 'BB_Lower' in data and 'close_price' in data:
            bb_upper = data['BB_Upper']
            bb_lower = data['BB_Lower']
            close = data['close_price']
            
            if bb_upper is not None and bb_lower is not None:
                # Price near lower band (oversold - bullish)
                if close < bb_lower * 1.02:
                    bullish_signals += 1
                # Price near upper band (overbought - bearish)
                elif close > bb_upper * 0.98:
                    bearish_signals += 1
        
        # Stochastic
        if 'Stoch_K' in data and 'Stoch_D' in data:
            stoch_k = data['Stoch_K']
            stoch_d = data['Stoch_D']
            
            if stoch_k is not None and stoch_d is not None:
                if stoch_k < 20:
                    bullish_signals += 1
                elif stoch_k > 80:
                    bearish_signals += 1
        
        # Calculate final score
        total_signals = bullish_signals + bearish_signals
        if total_signals == 0:
            return 50, 'HOLD'  # Neutral
        
        score = (bullish_signals / total_signals) * 100
        
        if score >= 70:
            signal_type = 'BUY'
        elif score <= 30:
            signal_type = 'SELL'
        else:
            signal_type = 'HOLD'
        
        return score, signal_type
    
    @staticmethod
    def generate_buy_signal(df: pd.DataFrame) -> Dict:
        """
        Generate a buy signal if conditions are met
        
        Args:
            df: DataFrame with OHLCV and indicators
            
        Returns:
            Dictionary with signal details
        """
        if len(df) < 1:
            return {'signal': 'NO_DATA'}
        
        current = df.iloc[-1]
        
        data = {
            'close_price': current.get('close_price'),
            'RSI': current.get('RSI'),
            'MACD': current.get('MACD'),
            'MACD_Signal': current.get('MACD_Signal'),
            'SMA_20': current.get('SMA_20'),
            'SMA_50': current.get('SMA_50'),
            'SMA_200': current.get('SMA_200'),
            'BB_Upper': current.get('BB_Upper'),
            'BB_Lower': current.get('BB_Lower'),
            'Stoch_K': current.get('Stoch_K'),
            'Stoch_D': current.get('Stoch_D'),
        }
        
        confidence, signal_type = SignalGenerator.calculate_signal_score(data)
        
        if signal_type != 'BUY':
            return {'signal': 'NO_BUY_SIGNAL', 'confidence': confidence}
        
        # Calculate entry, target, and stop loss
        entry_price = current['close_price']
        atr = current.get('ATR', entry_price * 0.02)  # Default to 2% if no ATR
        
        target_price = entry_price + (atr * 2)
        stop_loss = entry_price - atr
        
        return {
            'signal': 'BUY',
            'confidence': confidence,
            'entry_price': entry_price,
            'target_price': target_price,
            'stop_loss': stop_loss,
            'risk_reward': (target_price - entry_price) / (entry_price - stop_loss),
            'timestamp': datetime.now()
        }
    
    @staticmethod
    def generate_sell_signal(df: pd.DataFrame) -> Dict:
        """
        Generate a sell signal if conditions are met
        
        Args:
            df: DataFrame with OHLCV and indicators
            
        Returns:
            Dictionary with signal details
        """
        if len(df) < 1:
            return {'signal': 'NO_DATA'}
        
        current = df.iloc[-1]
        
        data = {
            'close_price': current.get('close_price'),
            'RSI': current.get('RSI'),
            'MACD': current.get('MACD'),
            'MACD_Signal': current.get('MACD_Signal'),
            'SMA_20': current.get('SMA_20'),
            'SMA_50': current.get('SMA_50'),
            'SMA_200': current.get('SMA_200'),
            'BB_Upper': current.get('BB_Upper'),
            'BB_Lower': current.get('BB_Lower'),
            'Stoch_K': current.get('Stoch_K'),
            'Stoch_D': current.get('Stoch_D'),
        }
        
        confidence, signal_type = SignalGenerator.calculate_signal_score(data)
        
        if signal_type != 'SELL':
            return {'signal': 'NO_SELL_SIGNAL', 'confidence': confidence}
        
        # Calculate exit, target, and stop loss
        exit_price = current['close_price']
        atr = current.get('ATR', exit_price * 0.02)
        
        target_price = exit_price - (atr * 2)
        stop_loss = exit_price + atr
        
        return {
            'signal': 'SELL',
            'confidence': confidence,
            'exit_price': exit_price,
            'target_price': target_price,
            'stop_loss': stop_loss,
            'risk_reward': (exit_price - target_price) / (stop_loss - exit_price),
            'timestamp': datetime.now()
        }
    
    @staticmethod
    def generate_signals(df: pd.DataFrame) -> Dict:
        """
        Generate all available signals
        
        Args:
            df: DataFrame with OHLCV and indicators
            
        Returns:
            Dictionary with all signals
        """
        buy_signal = SignalGenerator.generate_buy_signal(df)
        sell_signal = SignalGenerator.generate_sell_signal(df)
        
        if len(df) < 1:
            return {'buy': buy_signal, 'sell': sell_signal}
        
        current = df.iloc[-1]
        
        data = {
            'close_price': current.get('close_price'),
            'RSI': current.get('RSI'),
            'MACD': current.get('MACD'),
            'MACD_Signal': current.get('MACD_Signal'),
            'SMA_20': current.get('SMA_20'),
            'SMA_50': current.get('SMA_50'),
            'SMA_200': current.get('SMA_200'),
            'BB_Upper': current.get('BB_Upper'),
            'BB_Lower': current.get('BB_Lower'),
            'Stoch_K': current.get('Stoch_K'),
            'Stoch_D': current.get('Stoch_D'),
        }
        
        confidence, hold_signal = SignalGenerator.calculate_signal_score(data)
        
        return {
            'buy': buy_signal,
            'sell': sell_signal,
            'hold': {
                'signal': 'HOLD',
                'confidence': confidence,
                'timestamp': datetime.now()
            }
        }


__all__ = ['SignalGenerator']
