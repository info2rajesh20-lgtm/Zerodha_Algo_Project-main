"""
Risk management and position sizing constraints
"""

import logging
from typing import Dict, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class RiskParameters:
    """Risk management parameters"""
    max_position_size_percent: float = 5.0  # Max % of portfolio per position
    max_total_loss_percent: float = 10.0     # Max daily loss % to stop trading
    max_leverage: float = 2.0                 # Max leverage (2x = margin)
    min_stop_loss_percent: float = 1.0       # Minimum stop loss %
    max_positions: int = 20                   # Max open positions
    min_position_value: float = 5000.0        # Min position value (₹)
    max_position_value: float = 500000.0      # Max position value (₹)


class RiskManager:
    """Manages risk parameters and position sizing"""
    
    def __init__(self, account_balance: float = 100000, params: RiskParameters = None):
        """
        Initialize risk manager
        
        Args:
            account_balance: Total account balance
            params: Risk parameters
        """
        self.account_balance = account_balance
        self.params = params or RiskParameters()
        self.daily_loss = 0.0
        self.daily_pnl = 0.0
    
    def calculate_position_size(self, current_price: float, stop_loss_price: float,
                               risk_percent: float = 1.0) -> int:
        """
        Calculate position size based on risk parameters
        
        Args:
            current_price: Current stock price
            stop_loss_price: Stop loss price
            risk_percent: Risk percent of account (default 1%)
            
        Returns:
            Number of shares to buy
        """
        try:
            # Calculate risk amount
            risk_amount = self.account_balance * (risk_percent / 100)
            
            # Calculate price difference (risk per share)
            price_diff = abs(current_price - stop_loss_price)
            
            if price_diff == 0:
                logger.warning("Stop loss price same as entry price")
                return 0
            
            # Calculate shares
            shares = int(risk_amount / price_diff)
            
            # Apply constraints
            shares = self._apply_position_constraints(shares, current_price)
            
            return shares
        
        except Exception as e:
            logger.error(f"Error calculating position size: {str(e)}")
            return 0
    
    def _apply_position_constraints(self, shares: int, price: float) -> int:
        """Apply position size constraints"""
        try:
            position_value = shares * price
            
            # Check min/max position value
            if position_value < self.params.min_position_value:
                return 0
            
            if position_value > self.params.max_position_value:
                shares = int(self.params.max_position_value / price)
            
            # Check max % of portfolio
            max_position_value = self.account_balance * (self.params.max_position_size_percent / 100)
            if position_value > max_position_value:
                shares = int(max_position_value / price)
            
            return shares
        except Exception as e:
            logger.error(f"Error applying constraints: {str(e)}")
            return 0
    
    def calculate_stop_loss(self, entry_price: float, stop_loss_percent: float,
                           order_side: str = "BUY") -> float:
        """
        Calculate stop loss price
        
        Args:
            entry_price: Entry price
            stop_loss_percent: Stop loss percentage
            order_side: BUY or SELL
            
        Returns:
            Stop loss price
        """
        try:
            if stop_loss_percent < self.params.min_stop_loss_percent:
                logger.warning(f"Stop loss {stop_loss_percent}% below minimum {self.params.min_stop_loss_percent}%")
                stop_loss_percent = self.params.min_stop_loss_percent
            
            if order_side.upper() == "BUY":
                stop_loss = entry_price * (1 - stop_loss_percent / 100)
            else:  # SELL
                stop_loss = entry_price * (1 + stop_loss_percent / 100)
            
            return stop_loss
        
        except Exception as e:
            logger.error(f"Error calculating stop loss: {str(e)}")
            return entry_price
    
    def calculate_target_price(self, entry_price: float, target_percent: float,
                              order_side: str = "BUY") -> float:
        """
        Calculate target price
        
        Args:
            entry_price: Entry price
            target_percent: Target percentage
            order_side: BUY or SELL
            
        Returns:
            Target price
        """
        try:
            if order_side.upper() == "BUY":
                target = entry_price * (1 + target_percent / 100)
            else:  # SELL
                target = entry_price * (1 - target_percent / 100)
            
            return target
        
        except Exception as e:
            logger.error(f"Error calculating target price: {str(e)}")
            return entry_price
    
    def calculate_risk_reward_ratio(self, entry_price: float, stop_loss: float,
                                   target_price: float, order_side: str = "BUY") -> float:
        """
        Calculate risk/reward ratio
        
        Args:
            entry_price: Entry price
            stop_loss: Stop loss price
            target_price: Target price
            order_side: BUY or SELL
            
        Returns:
            Risk/reward ratio (e.g., 1:3 means 3x potential reward vs risk)
        """
        try:
            if order_side.upper() == "BUY":
                risk = entry_price - stop_loss
                reward = target_price - entry_price
            else:  # SELL
                risk = stop_loss - entry_price
                reward = entry_price - target_price
            
            if risk == 0:
                return 0
            
            return reward / risk
        
        except Exception as e:
            logger.error(f"Error calculating risk/reward: {str(e)}")
            return 0
    
    def check_daily_loss_limit(self, current_loss: float) -> Tuple[bool, str]:
        """
        Check if daily loss exceeds limit
        
        Args:
            current_loss: Current unrealized loss
            
        Returns:
            Tuple of (is_within_limit, message)
        """
        try:
            max_loss = self.account_balance * (self.params.max_total_loss_percent / 100)
            
            if current_loss > max_loss:
                message = f"Daily loss ({current_loss:.2f}) exceeds limit (₹{max_loss:.2f})"
                return False, message
            
            return True, "Within daily loss limit"
        
        except Exception as e:
            logger.error(f"Error checking daily loss: {str(e)}")
            return False, str(e)
    
    def check_position_limit(self, current_positions: int) -> Tuple[bool, str]:
        """
        Check if position count exceeds limit
        
        Args:
            current_positions: Current number of open positions
            
        Returns:
            Tuple of (is_within_limit, message)
        """
        try:
            if current_positions >= self.params.max_positions:
                message = f"Maximum positions ({self.params.max_positions}) reached"
                return False, message
            
            return True, "Position limit OK"
        
        except Exception as e:
            logger.error(f"Error checking position limit: {str(e)}")
            return False, str(e)
    
    def validate_trade(self, entry_price: float, stop_loss: float, target_price: float,
                      shares: int, current_positions: int,
                      current_loss: float = 0,
                      order_side: str = "BUY") -> Dict:
        """
        Validate trade against all risk parameters
        
        Args:
            entry_price: Entry price
            stop_loss: Stop loss price
            target_price: Target price
            shares: Number of shares
            current_positions: Current number of positions
            current_loss: Current unrealized loss
            order_side: BUY or SELL
            
        Returns:
            Dict with validation details
        """
        try:
            validation = {
                'is_valid': True,
                'errors': [],
                'warnings': [],
                'risk_metrics': {}
            }
            
            # Check position size
            position_value = entry_price * shares
            if position_value < self.params.min_position_value:
                validation['errors'].append(f"Position value too small: ₹{position_value:.0f}")
                validation['is_valid'] = False
            
            # Check position limit
            within_limit, msg = self.check_position_limit(current_positions)
            if not within_limit:
                validation['errors'].append(msg)
                validation['is_valid'] = False
            
            # Check daily loss limit
            within_loss, msg = self.check_daily_loss_limit(current_loss)
            if not within_loss:
                validation['warnings'].append(msg)
            
            # Risk/Reward ratio
            rr_ratio = self.calculate_risk_reward_ratio(entry_price, stop_loss, target_price, order_side)
            validation['risk_metrics']['rr_ratio'] = rr_ratio
            
            if rr_ratio < 1:
                validation['warnings'].append(f"Unfavorable risk/reward ratio: 1:{rr_ratio:.2f}")
            
            # Position value metrics
            position_percent = (position_value / self.account_balance) * 100
            validation['risk_metrics']['position_percentage'] = position_percent
            
            if position_percent > self.params.max_position_size_percent:
                validation['warnings'].append(f"Position exceeds max % threshold: {position_percent:.1f}%")
            
            # Stop loss distance
            if order_side.upper() == "BUY":
                sl_percent = ((entry_price - stop_loss) / entry_price) * 100
            else:
                sl_percent = ((stop_loss - entry_price) / entry_price) * 100
            
            if sl_percent < self.params.min_stop_loss_percent:
                validation['errors'].append(f"Stop loss too close: {sl_percent:.1f}%")
                validation['is_valid'] = False
            
            validation['risk_metrics']['stop_loss_percent'] = sl_percent
            
            return validation
        
        except Exception as e:
            logger.error(f"Error validating trade: {str(e)}")
            return {
                'is_valid': False,
                'errors': [str(e)],
                'warnings': [],
                'risk_metrics': {}
            }
    
    def update_account_balance(self, new_balance: float):
        """Update account balance"""
        self.account_balance = new_balance
        logger.info(f"Account balance updated: ₹{new_balance:,.2f}")
    
    def update_daily_pnl(self, pnl: float):
        """Update daily P&L"""
        self.daily_pnl = pnl
        if pnl < 0:
            self.daily_loss = abs(pnl)
        else:
            self.daily_loss = 0
    
    def reset_daily_metrics(self):
        """Reset daily loss/P&L tracking"""
        self.daily_loss = 0.0
        self.daily_pnl = 0.0
        logger.info("Daily metrics reset")


__all__ = ['RiskManager', 'RiskParameters']
