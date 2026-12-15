"""
Order execution engine for Zerodha Trading Agent
Handles order placement, validation, and tracking
"""

import logging
from enum import Enum
from datetime import datetime
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class OrderType(Enum):
    """Order types supported"""
    LIMIT = "LIMIT"
    MARKET = "MARKET"
    STOP_LOSS = "STOP_LOSS"
    STOP_LOSS_MARKET = "STOP_LOSS_MARKET"


class OrderSide(Enum):
    """Order direction"""
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(Enum):
    """Order execution status"""
    PENDING = "PENDING"
    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


@dataclass
class Order:
    """Order data structure"""
    order_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: int
    price: float
    trigger_price: Optional[float] = None
    status: OrderStatus = OrderStatus.PENDING
    filled_quantity: int = 0
    average_price: float = 0.0
    created_at: str = ""
    updated_at: str = ""
    comments: str = ""
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()
        if not self.updated_at:
            self.updated_at = datetime.now().isoformat()
    
    def to_dict(self):
        """Convert to dictionary"""
        return {
            'order_id': self.order_id,
            'symbol': self.symbol,
            'side': self.side.value,
            'order_type': self.order_type.value,
            'quantity': self.quantity,
            'price': self.price,
            'trigger_price': self.trigger_price,
            'status': self.status.value,
            'filled_quantity': self.filled_quantity,
            'average_price': self.average_price,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'comments': self.comments
        }


class TradeExecutor:
    """Executes trades through Zerodha API"""
    
    def __init__(self, api_client):
        """
        Initialize executor with API client
        
        Args:
            api_client: Zerodha KiteConnect API client
        """
        self.api_client = api_client
        self.orders: Dict[str, Order] = {}
        self.pending_orders: List[str] = []
        self.executed_orders: List[str] = []
        self.order_counter = 0
    
    def validate_order(self, symbol: str, quantity: int, price: float, 
                      side: OrderSide, order_type: OrderType,
                      trigger_price: Optional[float] = None,
                      available_balance: float = 0) -> Tuple[bool, str]:
        """
        Validate order parameters before execution
        
        Args:
            symbol: Stock symbol
            quantity: Number of shares
            price: Limit price
            side: BUY or SELL
            order_type: LIMIT, MARKET, etc.
            trigger_price: Trigger price for stop loss orders
            available_balance: Available funds
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Validate quantity
        if quantity <= 0:
            return False, "Quantity must be greater than 0"
        
        if quantity > 100000:
            return False, "Quantity exceeds maximum (100,000)"
        
        # Validate price (MARKET/SL-M can omit limit price).
        if order_type not in [OrderType.MARKET, OrderType.STOP_LOSS_MARKET] and price <= 0:
            return False, "Price must be greater than 0"

        if order_type not in [OrderType.MARKET, OrderType.STOP_LOSS_MARKET] and price > 100000:
            return False, "Price seems unrealistic (> ₹100,000)"
        
        # Validate trigger price for stop loss
        if order_type in [OrderType.STOP_LOSS, OrderType.STOP_LOSS_MARKET]:
            if trigger_price is None or trigger_price <= 0:
                return False, "Trigger price required for stop loss orders"

            # For SL-LIMIT, trigger must be on the correct side of limit price.
            if order_type == OrderType.STOP_LOSS and side == OrderSide.SELL and trigger_price >= price:
                return False, "Trigger price must be below limit price for sell SL"

            if order_type == OrderType.STOP_LOSS and side == OrderSide.BUY and trigger_price <= price:
                return False, "Trigger price must be above limit price for buy SL"
        
        # Validate symbol
        if not symbol or len(symbol) > 20:
            return False, "Invalid symbol"
        
        # Check margin requirement for BUY orders
        if side == OrderSide.BUY and available_balance > 0:
            estimated_cost = quantity * price
            if estimated_cost > available_balance:
                return False, f"Insufficient funds. Required: ₹{estimated_cost:,.0f}, Available: ₹{available_balance:,.0f}"
        
        return True, ""
    
    def place_order(self, symbol: str, quantity: int, price: float,
                   side: OrderSide, order_type: OrderType = OrderType.LIMIT,
                   exchange: str = 'NSE',
                   trigger_price: Optional[float] = None,
                   product: str = 'CNC',
                   variety: str = 'Regular',
                   comments: str = "") -> Tuple[Optional[Order], str]:
        """
        Place an order in the market
        
        Args:
            symbol: Stock symbol
            quantity: Number of shares
            price: Limit price (for LIMIT orders)
            side: BUY or SELL
            order_type: Order type (default: LIMIT)
            trigger_price: Trigger price for SL orders
            comments: Order comments/notes
            
        Returns:
            Tuple of (Order object or None, status_message)
        """
        try:
            # Validate order
            is_valid, error_msg = self.validate_order(
                symbol, quantity, price, side, order_type, trigger_price
            )
            
            if not is_valid:
                logger.warning(f"Order validation failed: {error_msg}")
                return None, error_msg
            
            # Generate order ID
            self.order_counter += 1
            order_id = f"ORD{datetime.now().strftime('%Y%m%d%H%M%S')}{self.order_counter:04d}"
            
            # Create order object
            order = Order(
                order_id=order_id,
                symbol=symbol.upper(),
                side=side,
                order_type=order_type,
                quantity=quantity,
                price=price,
                trigger_price=trigger_price,
                status=OrderStatus.PENDING,
                comments=comments
            )
            
            # Place order through API
            if self.api_client:
                try:
                    # Use the client signature directly to avoid unexpected kwargs.
                    broker_order_id = self.api_client.place_order(
                        tradingsymbol=symbol,
                        quantity=quantity,
                        price=0.0 if order_type == OrderType.MARKET else price,
                        side=side.value,
                        order_type=order_type.value,
                        validity='DAY',
                        product=product or 'CNC',
                        exchange=exchange or self._get_exchange(symbol),
                        trigger_price=trigger_price,
                        variety=variety or 'Regular',
                    )

                    if broker_order_id:
                        order.order_id = broker_order_id
                        order.status = OrderStatus.OPEN
                        order.updated_at = datetime.now().isoformat()

                        logger.info(f"Order placed: {broker_order_id} - {symbol} {side.value} {quantity}")
                    else:
                        order.status = OrderStatus.REJECTED
                        return None, "Failed to place order through API"
                
                except Exception as api_error:
                    logger.error(f"API error placing order: {str(api_error)}")
                    order.status = OrderStatus.REJECTED
                    err = str(api_error)
                    if 'Invalid or non-tradable symbol' in err or 'expired or does not exist' in err:
                        return None, f"Invalid symbol for selected exchange. Use stock search and pick exact tradingsymbol. Details: {err}"
                    return None, f"API Error: {err}"
            else:
                # Simulation mode (no API)
                order.status = OrderStatus.OPEN
                logger.info(f"Order placed (simulation): {order_id}")
            
            # Store order
            self.orders[order.order_id] = order
            self.pending_orders.append(order.order_id)
            
            return order, f"Order placed successfully: {order.order_id}"
        
        except Exception as e:
            logger.error(f"Error placing order: {str(e)}")
            return None, f"Error: {str(e)}"
    
    def modify_order(self, order_id: str, quantity: Optional[int] = None,
                    price: Optional[float] = None,
                    trigger_price: Optional[float] = None) -> Tuple[bool, str]:
        """
        Modify an existing order
        
        Args:
            order_id: Order ID to modify
            quantity: New quantity
            price: New price
            trigger_price: New trigger price
            
        Returns:
            Tuple of (success, message)
        """
        try:
            if order_id not in self.orders:
                return False, f"Order {order_id} not found"
            
            order = self.orders[order_id]
            
            # Can only modify pending/open orders
            if order.status not in [OrderStatus.PENDING, OrderStatus.OPEN]:
                return False, f"Cannot modify order with status: {order.status.value}"
            
            # Update order parameters
            if quantity is not None and quantity > 0:
                order.quantity = quantity
            
            if price is not None and price > 0:
                order.price = price
            
            if trigger_price is not None:
                order.trigger_price = trigger_price
            
            # Update through API if available
            if self.api_client:
                try:
                    self.api_client.modify_order(
                        order_id=order_id,
                        quantity=order.quantity if quantity else None,
                        price=order.price if price else None
                    )
                except Exception as api_error:
                    logger.error(f"API error modifying order: {str(api_error)}")
                    return False, f"API Error: {str(api_error)}"
            
            order.updated_at = datetime.now().isoformat()
            logger.info(f"Order modified: {order_id}")
            return True, f"Order modified successfully"
        
        except Exception as e:
            logger.error(f"Error modifying order: {str(e)}")
            return False, f"Error: {str(e)}"
    
    def cancel_order(self, order_id: str) -> Tuple[bool, str]:
        """
        Cancel an existing order
        
        Args:
            order_id: Order ID to cancel
            
        Returns:
            Tuple of (success, message)
        """
        try:
            if order_id not in self.orders:
                return False, f"Order {order_id} not found"
            
            order = self.orders[order_id]
            
            # Can only cancel open orders
            if order.status not in [OrderStatus.PENDING, OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED]:
                return False, f"Cannot cancel order with status: {order.status.value}"
            
            # Cancel through API if available
            if self.api_client:
                try:
                    self.api_client.cancel_order(order_id)
                except Exception as api_error:
                    logger.error(f"API error cancelling order: {str(api_error)}")
                    return False, f"API Error: {str(api_error)}"
            
            order.status = OrderStatus.CANCELLED
            order.updated_at = datetime.now().isoformat()
            
            if order_id in self.pending_orders:
                self.pending_orders.remove(order_id)
            
            logger.info(f"Order cancelled: {order_id}")
            return True, f"Order cancelled successfully"
        
        except Exception as e:
            logger.error(f"Error cancelling order: {str(e)}")
            return False, f"Error: {str(e)}"
    
    def get_order(self, order_id: str) -> Optional[Order]:
        """Get order by ID"""
        return self.orders.get(order_id)
    
    def get_all_orders(self) -> List[Order]:
        """Get all orders"""
        return list(self.orders.values())
    
    def get_pending_orders(self) -> List[Order]:
        """Get pending orders"""
        return [self.orders[oid] for oid in self.pending_orders if oid in self.orders]
    
    def get_executed_orders(self) -> List[Order]:
        """Get executed orders"""
        executed = []
        for order in self.orders.values():
            if order.status in [OrderStatus.FILLED, OrderStatus.PARTIALLY_FILLED]:
                executed.append(order)
        return executed
    
    def update_order_status(self, order_id: str, status: OrderStatus,
                           filled_qty: int = 0, avg_price: float = 0) -> bool:
        """
        Update order execution status
        (Called when order fills or partially fills)
        """
        try:
            if order_id not in self.orders:
                return False
            
            order = self.orders[order_id]
            order.status = status
            order.filled_quantity = filled_qty
            order.average_price = avg_price
            order.updated_at = datetime.now().isoformat()
            
            if status == OrderStatus.FILLED:
                if order_id in self.pending_orders:
                    self.pending_orders.remove(order_id)
                self.executed_orders.append(order_id)
            
            return True
        except Exception as e:
            logger.error(f"Error updating order status: {str(e)}")
            return False
    
    @staticmethod
    def _get_exchange(symbol: str) -> str:
        """Determine exchange from symbol"""
        # Simple heuristic - can be enhanced
        if symbol.endswith('-BE') or symbol.endswith('-BO'):
            return 'NSE'
        return 'NSE'  # Default to NSE


__all__ = ['TradeExecutor', 'Order', 'OrderType', 'OrderSide', 'OrderStatus']
