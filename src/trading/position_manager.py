"""
Position management for tracking open positions and P&L
"""

import logging
from typing import Dict, List, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class Position:
    """Open position data structure"""
    symbol: str
    quantity: int
    average_price: float
    current_price: float
    buy_value: float = 0.0
    current_value: float = 0.0
    profit_loss: float = 0.0
    profit_loss_percent: float = 0.0
    
    def __post_init__(self):
        self.buy_value = self.quantity * self.average_price
        self.current_value = self.quantity * self.current_price
        self.profit_loss = self.current_value - self.buy_value
        if self.buy_value != 0:
            self.profit_loss_percent = (self.profit_loss / self.buy_value) * 100
    
    def update_price(self, new_price: float):
        """Update current price and recalculate P&L"""
        self.current_price = new_price
        self.current_value = self.quantity * new_price
        self.profit_loss = self.current_value - self.buy_value
        if self.buy_value != 0:
            self.profit_loss_percent = (self.profit_loss / self.buy_value) * 100
    
    def to_dict(self):
        """Convert to dictionary"""
        return {
            'symbol': self.symbol,
            'quantity': self.quantity,
            'average_price': self.average_price,
            'current_price': self.current_price,
            'buy_value': self.buy_value,
            'current_value': self.current_value,
            'profit_loss': self.profit_loss,
            'profit_loss_percent': self.profit_loss_percent
        }


class PositionManager:
    """Manages open positions and calculates metrics"""
    
    def __init__(self):
        self.positions: Dict[str, Position] = {}
    
    def add_position(self, symbol: str, quantity: int, average_price: float):
        """Add or update a position"""
        try:
            symbol = symbol.upper()
            
            if symbol in self.positions:
                # Update existing position
                pos = self.positions[symbol]
                total_quantity = pos.quantity + quantity
                total_cost = (pos.quantity * pos.average_price) + (quantity * average_price)
                new_avg_price = total_cost / total_quantity if total_quantity != 0 else 0
                
                pos.quantity = total_quantity
                pos.average_price = new_avg_price
                pos.buy_value = total_cost
            else:
                # Create new position
                self.positions[symbol] = Position(
                    symbol=symbol,
                    quantity=quantity,
                    average_price=average_price,
                    current_price=average_price
                )
            
            logger.info(f"Position updated: {symbol} {quantity} @ ₹{average_price}")
            return True
        except Exception as e:
            logger.error(f"Error adding position: {str(e)}")
            return False
    
    def reduce_position(self, symbol: str, quantity: int) -> Optional[float]:
        """
        Reduce or close a position
        Returns the current price of the position
        """
        try:
            symbol = symbol.upper()
            
            if symbol not in self.positions:
                logger.warning(f"Position not found: {symbol}")
                return None
            
            pos = self.positions[symbol]
            
            if quantity >= pos.quantity:
                # Close position
                current_price = pos.current_price
                del self.positions[symbol]
                logger.info(f"Position closed: {symbol}")
            else:
                # Reduce position
                pos.quantity -= quantity
                logger.info(f"Position reduced: {symbol} by {quantity}")
            
            return pos.current_price
        except Exception as e:
            logger.error(f"Error reducing position: {str(e)}")
            return None
    
    def update_prices(self, prices: Dict[str, float]):
        """Update current prices for all positions"""
        try:
            for symbol, price in prices.items():
                symbol = symbol.upper()
                if symbol in self.positions:
                    self.positions[symbol].update_price(price)
            
            logger.debug(f"Updated prices for {len(prices)} symbols")
        except Exception as e:
            logger.error(f"Error updating prices: {str(e)}")
    
    def get_position(self, symbol: str) -> Optional[Position]:
        """Get a specific position"""
        return self.positions.get(symbol.upper())
    
    def get_all_positions(self) -> List[Position]:
        """Get all positions"""
        return list(self.positions.values())
    
    def get_total_value(self) -> float:
        """Get total current value of all positions"""
        return sum(pos.current_value for pos in self.positions.values())
    
    def get_total_invested(self) -> float:
        """Get total invested amount"""
        return sum(pos.buy_value for pos in self.positions.values())
    
    def get_total_pnl(self) -> float:
        """Get total profit/loss"""
        return sum(pos.profit_loss for pos in self.positions.values())
    
    def get_total_pnl_percent(self) -> float:
        """Get total P&L percentage"""
        total_invested = self.get_total_invested()
        if total_invested == 0:
            return 0
        return (self.get_total_pnl() / total_invested) * 100
    
    def get_winning_positions(self) -> List[Position]:
        """Get positions with profit"""
        return [pos for pos in self.positions.values() if pos.profit_loss > 0]
    
    def get_losing_positions(self) -> List[Position]:
        """Get positions with loss"""
        return [pos for pos in self.positions.values() if pos.profit_loss < 0]
    
    def get_position_count(self) -> int:
        """Get number of open positions"""
        return len(self.positions)
    
    def get_largest_position(self) -> Optional[Position]:
        """Get position with largest value"""
        if not self.positions:
            return None
        return max(self.positions.values(), key=lambda p: p.current_value)
    
    def get_statistics(self) -> Dict:
        """Get position statistics"""
        total_value = self.get_total_value()
        total_invested = self.get_total_invested()
        total_pnl = self.get_total_pnl()
        
        return {
            'total_positions': self.get_position_count(),
            'total_invested': total_invested,
            'total_current_value': total_value,
            'total_pnl': total_pnl,
            'total_pnl_percent': self.get_total_pnl_percent(),
            'winning_positions': len(self.get_winning_positions()),
            'losing_positions': len(self.get_losing_positions()),
            'largest_position': self.get_largest_position().to_dict() if self.get_largest_position() else None
        }


__all__ = ['PositionManager', 'Position']
