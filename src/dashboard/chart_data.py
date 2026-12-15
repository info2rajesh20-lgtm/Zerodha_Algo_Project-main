"""
Chart data provider for dashboard visualization
"""

import logging
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List

logger = logging.getLogger(__name__)


class ChartDataProvider:
    """Provides formatted chart data for various stock visualizations"""
    
    @staticmethod
    def get_candlestick_data(df, limit=100):
        """
        Format data for candlestick charts
        
        Args:
            df: DataFrame with OHLCV data
            limit: Max number of candles to return
            
        Returns:
            List of candle data with timestamps
        """
        try:
            if df is None or len(df) == 0:
                return []
            
            # Take last 'limit' records
            df = df.tail(limit).copy()
            
            candles = []
            for idx, row in df.iterrows():
                date_str = str(row.get('date', idx)) if 'date' in row else str(idx)
                
                candle = {
                    'time': date_str,
                    'open': float(row.get('open_price', 0)),
                    'high': float(row.get('high', 0)),
                    'low': float(row.get('low', 0)),
                    'close': float(row.get('close_price', 0)),
                    'volume': int(row.get('volume', 0))
                }
                candles.append(candle)
            
            return candles
        except Exception as e:
            logger.error(f"Error formatting candlestick data: {str(e)}")
            return []
    
    @staticmethod
    def get_price_chart_data(df):
        """
        Format data for line chart (price over time)
        
        Args:
            df: DataFrame with price data
            
        Returns:
            Dict with dates and close prices
        """
        try:
            if df is None or len(df) == 0:
                return {'labels': [], 'data': []}
            
            df = df.copy()
            df['date'] = pd.to_datetime(df.get('date', df.index))
            df = df.sort_values('date')
            
            labels = [d.strftime('%Y-%m-%d') for d in df['date']]
            data = df['close_price'].tolist() if 'close_price' in df else df['close'].tolist()
            
            return {
                'labels': labels,
                'data': data
            }
        except Exception as e:
            logger.error(f"Error formatting price chart data: {str(e)}")
            return {'labels': [], 'data': []}
    
    @staticmethod
    def get_indicator_chart_data(df, indicators):
        """
        Format data for technical indicators chart
        
        Args:
            df: DataFrame with price and indicator data
            indicators: List of indicator names (e.g., ['SMA_20', 'SMA_50', 'RSI'])
            
        Returns:
            Dict with datasets for multi-line chart
        """
        try:
            if df is None or len(df) == 0:
                return {'labels': [], 'datasets': []}
            
            df = df.copy()
            df['date'] = pd.to_datetime(df.get('date', df.index))
            df = df.sort_values('date')
            
            labels = [d.strftime('%Y-%m-%d') for d in df['date']]
            
            # Color scheme for indicators
            colors = {
                'SMA_20': '#FF6B6B',   # Red
                'SMA_50': '#4ECDC4',   # Teal
                'EMA_12': '#95E1D3',   # Light Green
                'EMA_26': '#F38181',   # Light Red
                'RSI': '#FFA502',      # Orange
                'MACD': '#6C5CE7',     # Purple
                'BB_Upper': '#00B894', # Green
                'BB_Lower': '#D63031', # Red
                'Stoch_K': '#74B9FF',  # Blue
                'Stoch_D': '#A29BFE'   # Light Purple
            }
            
            datasets = []
            for indicator in indicators:
                if indicator in df.columns:
                    data = df[indicator].tolist()
                    
                    # Fill NaN with None for proper chart rendering
                    data = [float(x) if pd.notna(x) else None for x in data]
                    
                    datasets.append({
                        'label': indicator,
                        'data': data,
                        'borderColor': colors.get(indicator, '#' + str(hash(indicator))[-6:]),
                        'backgroundColor': 'transparent',
                        'borderWidth': 2,
                        'tension': 0.4,
                        'fill': False,
                        'pointRadius': 0,
                        'pointHoverRadius': 6
                    })
            
            return {
                'labels': labels,
                'datasets': datasets
            }
        except Exception as e:
            logger.error(f"Error formatting indicator chart data: {str(e)}")
            return {'labels': [], 'datasets': []}
    
    @staticmethod
    def get_volume_chart_data(df):
        """
        Format data for volume bar chart
        
        Args:
            df: DataFrame with volume data
            
        Returns:
            Dict with dates and volumes
        """
        try:
            if df is None or len(df) == 0:
                return {'labels': [], 'data': []}
            
            df = df.copy()
            df['date'] = pd.to_datetime(df.get('date', df.index))
            df = df.sort_values('date')
            
            labels = [d.strftime('%Y-%m-%d') for d in df['date']]
            
            # Color volume bars based on price direction
            volumes = df['volume'].tolist()
            colors = []
            
            for i, row in df.iterrows():
                open_price = row.get('open_price', 0)
                close_price = row.get('close_price', 0)
                color = '#4CAF50' if close_price >= open_price else '#F44336'  # Green/Red
                colors.append(color)
            
            return {
                'labels': labels,
                'data': volumes,
                'colors': colors
            }
        except Exception as e:
            logger.error(f"Error formatting volume chart data: {str(e)}")
            return {'labels': [], 'data': []}
    
    @staticmethod
    def get_portfolio_heatmap(holdings):
        """
        Format data for portfolio heatmap (sector/stock performance)
        
        Args:
            holdings: Dict of stock holdings with metrics
            
        Returns:
            List of heatmap data
        """
        try:
            if not holdings:
                return []
            
            heatmap_data = []
            for symbol, data in holdings.items():
                change_pct = data.get('change_pct', 0)
                
                heatmap_data.append({
                    'symbol': symbol,
                    'value': change_pct,
                    'gain': data.get('current_price', 0),
                    'color': '#4CAF50' if change_pct >= 0 else '#F44336'
                })
            
            return sorted(heatmap_data, key=lambda x: abs(x['value']), reverse=True)
        except Exception as e:
            logger.error(f"Error formatting heatmap data: {str(e)}")
            return []
    
    @staticmethod
    def get_correlation_matrix(symbols_data):
        """
        Calculate and format correlation matrix for multiple stocks
        
        Args:
            symbols_data: Dict with price data for each symbol
            
        Returns:
            Correlation matrix for heatmap
        """
        try:
            if not symbols_data:
                return None
            
            # Prepare price series
            prices = {}
            for symbol, df in symbols_data.items():
                if df is not None and len(df) > 0:
                    prices[symbol] = df['close_price'].values
            
            if len(prices) < 2:
                return None
            
            # Convert to DataFrame for correlation calculation
            price_df = pd.DataFrame(prices)
            correlation = price_df.corr()
            
            # Format as nested array
            matrix = correlation.values.tolist()
            labels = correlation.columns.tolist()
            
            return {
                'matrix': matrix,
                'labels': labels
            }
        except Exception as e:
            logger.error(f"Error calculating correlation matrix: {str(e)}")
            return None
    
    @staticmethod
    def get_risk_return_scatter(holdings):
        """
        Create risk vs return scatter plot data
        
        Args:
            holdings: Dict of holdings with volatility and return data
            
        Returns:
            Scatter plot data points
        """
        try:
            if not holdings:
                return []
            
            scatter_points = []
            for symbol, data in holdings.items():
                # Estimate volatility from price swings (simplified)
                volatility = data.get('volatility', 0)  # Standard deviation of returns
                return_pct = data.get('change_pct', 0)
                
                scatter_points.append({
                    'x': volatility,  # Risk (volatility)
                    'y': return_pct,   # Return
                    'symbol': symbol,
                    'size': int(data.get('quantity', 1))
                })
            
            return scatter_points
        except Exception as e:
            logger.error(f"Error formatting scatter plot data: {str(e)}")
            return []
    
    @staticmethod
    def get_drawdown_chart(df, capital):
        """
        Calculate and format drawdown chart data
        
        Args:
            df: DataFrame with price/portfolio value data
            capital: Initial capital
            
        Returns:
            Drawdown percentage data
        """
        try:
            if df is None or len(df) == 0:
                return {'labels': [], 'data': []}
            
            df = df.copy()
            
            # Get close prices
            prices = df['close_price'].values if 'close_price' in df else df['close'].values
            
            # Calculate running maximum
            running_max = pd.Series(prices).expanding().max()
            
            # Calculate drawdown
            drawdown = (prices - running_max) / running_max * 100
            
            df['date'] = pd.to_datetime(df.get('date', df.index))
            df = df.sort_values('date')
            
            labels = [d.strftime('%Y-%m-%d') for d in df['date']]
            
            return {
                'labels': labels,
                'data': drawdown.tolist()
            }
        except Exception as e:
            logger.error(f"Error formatting drawdown data: {str(e)}")
            return {'labels': [], 'data': []}


__all__ = ['ChartDataProvider']
