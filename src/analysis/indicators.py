"""
Technical Indicators Module
Calculate all technical indicators for trading analysis
"""

import numpy as np
import pandas as pd
from typing import Tuple, Optional
import logging

logger = logging.getLogger(__name__)


class TechnicalIndicators:
    """Calculate various technical indicators"""
    
    @staticmethod
    def calculate_sma(data: pd.Series, period: int) -> pd.Series:
        """
        Simple Moving Average
        
        Args:
            data: Price series
            period: Number of periods
            
        Returns:
            SMA series
        """
        return data.rolling(window=period).mean()
    
    @staticmethod
    def calculate_ema(data: pd.Series, period: int) -> pd.Series:
        """
        Exponential Moving Average
        
        Args:
            data: Price series
            period: Number of periods
            
        Returns:
            EMA series
        """
        return data.ewm(span=period, adjust=False).mean()
    
    @staticmethod
    def calculate_rsi(data: pd.Series, period: int = 14) -> pd.Series:
        """
        Relative Strength Index
        Measures momentum: values > 70 = overbought, < 30 = oversold
        
        Args:
            data: Close price series
            period: Period (default 14)
            
        Returns:
            RSI series (0-100)
        """
        delta = data.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
        
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    @staticmethod
    def calculate_macd(data: pd.Series, fast: int = 12, slow: int = 26, 
                       signal: int = 9) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """
        MACD (Moving Average Convergence Divergence)
        
        Args:
            data: Close price series
            fast: Fast EMA period (default 12)
            slow: Slow EMA period (default 26)
            signal: Signal line period (default 9)
            
        Returns:
            Tuple of (MACD line, Signal line, Histogram)
        """
        ema_fast = data.ewm(span=fast, adjust=False).mean()
        ema_slow = data.ewm(span=slow, adjust=False).mean()
        
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()
        histogram = macd_line - signal_line
        
        return macd_line, signal_line, histogram
    
    @staticmethod
    def calculate_bollinger_bands(data: pd.Series, period: int = 20, 
                                   std_dev: float = 2.0) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """
        Bollinger Bands
        
        Args:
            data: Close price series
            period: Period (default 20)
            std_dev: Standard deviations (default 2.0)
            
        Returns:
            Tuple of (Upper band, Middle band, Lower band)
        """
        sma = data.rolling(window=period).mean()
        std = data.rolling(window=period).std()
        
        upper_band = sma + (std * std_dev)
        lower_band = sma - (std * std_dev)
        
        return upper_band, sma, lower_band
    
    @staticmethod
    def calculate_atr(high: pd.Series, low: pd.Series, close: pd.Series, 
                      period: int = 14) -> pd.Series:
        """
        Average True Range
        Measures volatility
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            period: Period (default 14)
            
        Returns:
            ATR series
        """
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(window=period).mean()
        
        return atr
    
    @staticmethod
    def calculate_stochastic(high: pd.Series, low: pd.Series, close: pd.Series, 
                            period: int = 14, smooth_k: int = 3, 
                            smooth_d: int = 3) -> Tuple[pd.Series, pd.Series]:
        """
        Stochastic Oscillator
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            period: Period (default 14)
            smooth_k: K period (default 3)
            smooth_d: D period (default 3)
            
        Returns:
            Tuple of (%K, %D)
        """
        lowest_low = low.rolling(window=period).min()
        highest_high = high.rolling(window=period).max()
        
        k_percent = 100 * ((close - lowest_low) / (highest_high - lowest_low))
        k_smooth = k_percent.rolling(window=smooth_k).mean()
        d_smooth = k_smooth.rolling(window=smooth_d).mean()
        
        return k_smooth, d_smooth
    
    @staticmethod
    def calculate_adx(high: pd.Series, low: pd.Series, close: pd.Series, 
                     period: int = 14) -> pd.Series:
        """
        Average Directional Index
        Measures trend strength
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            period: Period (default 14)
            
        Returns:
            ADX series (0-100)
        """
        plus_dm = high.diff()
        minus_dm = -low.diff()
        
        plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0)
        minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0)
        
        tr = TechnicalIndicators.calculate_atr(high, low, close, 1)
        
        plus_di = 100 * (plus_dm.rolling(window=period).mean() / tr)
        minus_di = 100 * (minus_dm.rolling(window=period).mean() / tr)
        
        di_diff = abs(plus_di - minus_di)
        di_sum = plus_di + minus_di
        
        dx = 100 * (di_diff / di_sum)
        adx = dx.rolling(window=period).mean()
        
        return adx
    
    @staticmethod
    def calculate_obv(close: pd.Series, volume: pd.Series) -> pd.Series:
        """
        On-Balance Volume
        Measures buying/selling pressure
        
        Args:
            close: Close price series
            volume: Volume series
            
        Returns:
            OBV series
        """
        obv = volume.copy()
        obv[close > close.shift(1)] = volume
        obv[close < close.shift(1)] = -volume
        obv[close == close.shift(1)] = 0
        
        return obv.cumsum()
    
    @staticmethod
    def calculate_vpt(close: pd.Series, volume: pd.Series) -> pd.Series:
        """
        Volume Price Trend
        
        Args:
            close: Close price series
            volume: Volume series
            
        Returns:
            VPT series
        """
        price_change_pct = (close - close.shift(1)) / close.shift(1) * 100
        vpt = (volume * price_change_pct).fillna(0).cumsum()
        
        return vpt
    
    @staticmethod
    def calculate_mfi(high: pd.Series, low: pd.Series, close: pd.Series, 
                     volume: pd.Series, period: int = 14) -> pd.Series:
        """
        Money Flow Index
        Similar to RSI but incorporates volume
        
        Args:
            high: High price series
            low: Low price series
            close: Close price series
            volume: Volume series
            period: Period (default 14)
            
        Returns:
            MFI series (0-100)
        """
        typical_price = (high + low + close) / 3
        raw_money_flow = typical_price * volume
        
        positive_flow = raw_money_flow.where(typical_price > typical_price.shift(1), 0)
        negative_flow = raw_money_flow.where(typical_price < typical_price.shift(1), 0)
        
        positive_mf = positive_flow.rolling(window=period).sum()
        negative_mf = negative_flow.rolling(window=period).sum()
        
        money_flow_ratio = positive_mf / negative_mf
        mfi = 100 - (100 / (1 + money_flow_ratio))
        
        return mfi
    
    @staticmethod
    def identify_support_resistance(high: pd.Series, low: pd.Series, 
                                    period: int = 10) -> Tuple[list, list]:
        """
        Identify support and resistance levels
        
        Args:
            high: High price series
            low: Low price series
            period: Period for identification
            
        Returns:
            Tuple of (support_levels, resistance_levels)
        """
        support = []
        resistance = []
        
        for i in range(period, len(low) - period):
            # Check for support (local minimum)
            if low.iloc[i] < low.iloc[i-period:i].min() and \
               low.iloc[i] < low.iloc[i+1:i+period+1].min():
                support.append(low.iloc[i])
            
            # Check for resistance (local maximum)
            if high.iloc[i] > high.iloc[i-period:i].max() and \
               high.iloc[i] > high.iloc[i+1:i+period+1].max():
                resistance.append(high.iloc[i])
        
        return support[-3:] if support else [], resistance[-3:] if resistance else []
    
    @staticmethod
    def calculate_all_indicators(df: pd.DataFrame, 
                                rsi_period: int = 14,
                                macd_fast: int = 12,
                                macd_slow: int = 26,
                                macd_signal: int = 9,
                                bb_period: int = 20,
                                bb_std: float = 2.0) -> pd.DataFrame:
        """
        Calculate all indicators at once
        
        Args:
            df: DataFrame with OHLCV data
            rsi_period: RSI period
            macd_fast: MACD fast period
            macd_slow: MACD slow period
            macd_signal: MACD signal period
            bb_period: Bollinger Bands period
            bb_std: Bollinger Bands std dev
            
        Returns:
            DataFrame with all indicators added
        """
        close = df['close_price']
        high = df['high']
        low = df['low']
        volume = df['volume']
        
        # Trend indicators
        df['SMA_20'] = TechnicalIndicators.calculate_sma(close, 20)
        df['SMA_50'] = TechnicalIndicators.calculate_sma(close, 50)
        df['SMA_200'] = TechnicalIndicators.calculate_sma(close, 200)
        df['EMA_12'] = TechnicalIndicators.calculate_ema(close, 12)
        df['EMA_26'] = TechnicalIndicators.calculate_ema(close, 26)
        
        # Momentum indicators
        df['RSI'] = TechnicalIndicators.calculate_rsi(close, rsi_period)
        df['MACD'], df['MACD_Signal'], df['MACD_Histogram'] = \
            TechnicalIndicators.calculate_macd(close, macd_fast, macd_slow, macd_signal)
        
        # Volatility indicators
        df['BB_Upper'], df['BB_Middle'], df['BB_Lower'] = \
            TechnicalIndicators.calculate_bollinger_bands(close, bb_period, bb_std)
        df['ATR'] = TechnicalIndicators.calculate_atr(high, low, close)
        
        # Volume indicators
        df['OBV'] = TechnicalIndicators.calculate_obv(close, volume)
        df['MFI'] = TechnicalIndicators.calculate_mfi(high, low, close, volume)
        
        # Oscillators
        df['Stoch_K'], df['Stoch_D'] = \
            TechnicalIndicators.calculate_stochastic(high, low, close)
        df['ADX'] = TechnicalIndicators.calculate_adx(high, low, close)
        
        logger.info(f"Calculated all indicators for {len(df)} candles")
        return df


__all__ = ['TechnicalIndicators']
