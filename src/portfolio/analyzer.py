"""
Portfolio Analyzer Module
Analyzes portfolio holdings and provides optimization suggestions
"""

import logging
import pandas as pd
from typing import Dict, List, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)


class PortfolioAnalyzer:
    """Analyzes portfolio holdings and risk"""
    
    def __init__(self, api_client):
        """
        Initialize portfolio analyzer
        
        Args:
            api_client: Zerodha API client
        """
        self.api_client = api_client
        self.holdings_df = None
        self.positions_df = None
        self.analysis_results = {}
    
    def fetch_portfolio(self) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        Fetch current portfolio holdings and positions
        
        Returns:
            Tuple of (holdings_df, positions_df)
        """
        try:
            holdings_df, positions_df = self.api_client.get_portfolio()
            self.holdings_df = holdings_df
            self.positions_df = positions_df
            logger.info(f"Fetched portfolio: {len(holdings_df)} holdings")
            return holdings_df, positions_df
        except Exception as e:
            logger.error(f"Failed to fetch portfolio: {str(e)}")
            return pd.DataFrame(), pd.DataFrame()
    
    def analyze_holdings(self) -> Dict:
        """
        Analyze current holdings
        
        Returns:
            Dictionary with analysis results
        """
        if self.holdings_df is None or self.holdings_df.empty:
            return {'error': 'Portfolio not loaded'}
        
        holdings = self.holdings_df
        
        analysis = {
            'total_holdings': len(holdings),
            'stocks': []
        }
        
        total_value = 0
        total_cost = 0
        
        for idx, holding in holdings.iterrows():
            try:
                stock = {
                    'symbol': holding.get('tradingsymbol', 'N/A'),
                    'quantity': holding.get('quantity', 0),
                    'ltp': holding.get('last_price', 0),
                    'avg_price': holding.get('average_price', 0),
                    'pnl': holding.get('pnl', 0),
                    'pnl_percent': holding.get('pnl_percent', 0),
                }
                
                stock['invested_value'] = stock['quantity'] * stock['avg_price']
                stock['current_value'] = stock['quantity'] * stock['ltp']
                
                analysis['stocks'].append(stock)
                total_value += stock['current_value']
                total_cost += stock['invested_value']
                
            except Exception as e:
                logger.error(f"Error analyzing holding at index {idx}: {str(e)}")
                continue
        
        analysis['total_invested'] = total_cost
        analysis['total_current_value'] = total_value
        analysis['total_pnl'] = total_value - total_cost
        analysis['total_pnl_percent'] = (analysis['total_pnl'] / total_cost * 100) if total_cost > 0 else 0
        
        return analysis
    
    def calculate_sector_concentration(self, sector_info: Dict = None) -> Dict:
        """
        Calculate sector concentration
        
        Args:
            sector_info: Dictionary mapping symbols to sectors
            
        Returns:
            Dictionary with sector allocation
        """
        if self.holdings_df is None or self.holdings_df.empty:
            return {}
        
        sector_allocation = {}
        total_value = 0
        
        for idx, holding in self.holdings_df.iterrows():
            symbol = holding.get('tradingsymbol', 'UNKNOWN')
            current_value = holding.get('quantity', 0) * holding.get('last_price', 0)
            
            # Try to get sector (simplified - in production, use external data)
            if sector_info and symbol in sector_info:
                sector = sector_info[symbol]
            else:
                sector = 'UNKNOWN'
            
            if sector not in sector_allocation:
                sector_allocation[sector] = 0
            
            sector_allocation[sector] += current_value
            total_value += current_value
        
        # Calculate percentages
        sector_percent = {}
        for sector, value in sector_allocation.items():
            sector_percent[sector] = (value / total_value * 100) if total_value > 0 else 0
        
        return sector_percent
    
    def identify_concentration_risk(self, max_position_percent: float = 10,
                                   max_sector_percent: float = 25) -> List[Dict]:
        """
        Identify concentration risks
        
        Args:
            max_position_percent: Maximum % per stock
            max_sector_percent: Maximum % per sector
            
        Returns:
            List of risk notifications
        """
        if self.holdings_df is None or self.holdings_df.empty:
            return []
        
        risks = []
        total_value = 0
        
        # Calculate total portfolio value
        for idx, holding in self.holdings_df.iterrows():
            total_value += holding.get('quantity', 0) * holding.get('last_price', 0)
        
        # Check individual positions
        for idx, holding in self.holdings_df.iterrows():
            position_value = holding.get('quantity', 0) * holding.get('last_price', 0)
            position_percent = (position_value / total_value * 100) if total_value > 0 else 0
            
            if position_percent > max_position_percent:
                risks.append({
                    'type': 'CONCENTRATION',
                    'severity': 'HIGH',
                    'symbol': holding.get('tradingsymbol'),
                    'allocation': position_percent,
                    'limit': max_position_percent,
                    'message': f"{holding.get('tradingsymbol')} is {position_percent:.2f}% of portfolio (limit: {max_position_percent}%)"
                })
        
        return risks
    
    def calculate_portfolio_metrics(self) -> Dict:
        """
        Calculate key portfolio metrics
        
        Returns:
            Dictionary with metrics
        """
        if self.holdings_df is None or self.holdings_df.empty:
            return {}
        
        metrics = {}
        
        # Portfolio distribution
        metrics['holdings_count'] = len(self.holdings_df)
        
        # P&L metrics
        total_pnl = self.holdings_df.get('pnl', pd.Series()).sum()
        total_invested = 0
        
        for idx, holding in self.holdings_df.iterrows():
            total_invested += holding.get('quantity', 0) * holding.get('average_price', 0)
        
        metrics['total_pnl'] = total_pnl
        metrics['total_invested'] = total_invested
        metrics['total_current_value'] = total_invested + total_pnl
        metrics['roi_percent'] = (total_pnl / total_invested * 100) if total_invested > 0 else 0
        
        # Best and worst performers
        holdings_with_pnl = self.holdings_df.copy()
        holdings_with_pnl['pnl_percent'] = pd.to_numeric(
            holdings_with_pnl.get('pnl_percent', 0),
            errors='coerce'
        ).fillna(0)
        
        best_performer = holdings_with_pnl.loc[holdings_with_pnl['pnl_percent'].idxmax()]
        worst_performer = holdings_with_pnl.loc[holdings_with_pnl['pnl_percent'].idxmin()]
        
        metrics['best_performer'] = {
            'symbol': best_performer.get('tradingsymbol'),
            'pnl_percent': best_performer.get('pnl_percent', 0)
        }
        
        metrics['worst_performer'] = {
            'symbol': worst_performer.get('tradingsymbol'),
            'pnl_percent': worst_performer.get('pnl_percent', 0)
        }
        
        return metrics
    
    def generate_recommendations(self, signals: Dict = None) -> List[Dict]:
        """
        Generate portfolio recommendations
        
        Args:
            signals: Trading signals for stocks
            
        Returns:
            List of recommendations
        """
        recommendations = []
        
        # Check concentration risks
        risks = self.identify_concentration_risk()
        
        for risk in risks:
            if risk['type'] == 'CONCENTRATION':
                recommendations.append({
                    'type': 'REDUCE_POSITION',
                    'symbol': risk['symbol'],
                    'reason': risk['message'],
                    'priority': 'HIGH' if risk['severity'] == 'CRITICAL' else 'MEDIUM'
                })
        
        # Check for sell signals in existing holdings
        if signals and self.holdings_df is not None:
            for idx, holding in self.holdings_df.iterrows():
                symbol = holding.get('tradingsymbol')
                if symbol in signals and signals[symbol].get('signal') == 'SELL':
                    recommendations.append({
                        'type': 'SELL_SIGNAL',
                        'symbol': symbol,
                        'reason': 'Technical sell signal detected',
                        'confidence': signals[symbol].get('confidence', 0),
                        'priority': 'HIGH'
                    })
        
        # Check for rebalancing needs
        metrics = self.calculate_portfolio_metrics()
        if metrics.get('roi_percent', 0) > 20:
            recommendations.append({
                'type': 'TAKE_PROFITS',
                'reason': f"Portfolio up {metrics.get('roi_percent', 0):.2f}%. Consider taking profits.",
                'priority': 'MEDIUM'
            })
        
        return recommendations
    
    def get_portfolio_summary(self, signals: Dict = None) -> Dict:
        """
        Get complete portfolio summary
        
        Args:
            signals: Trading signals for stocks
            
        Returns:
            Dictionary with complete portfolio summary
        """
        analysis = self.analyze_holdings()
        metrics = self.calculate_portfolio_metrics()
        sector_conc = self.calculate_sector_concentration()
        recommendations = self.generate_recommendations(signals)
        risks = self.identify_concentration_risk()
        
        summary = {
            'analysis': analysis,
            'metrics': metrics,
            'sector_concentration': sector_conc,
            'recommendations': recommendations,
            'risks': risks,
            'timestamp': datetime.now()
        }
        
        self.analysis_results = summary
        return summary


__all__ = ['PortfolioAnalyzer']
