"""
Trading API routes for order execution and management
"""

from flask import Blueprint, jsonify, request
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

trading_bp = Blueprint('trading', __name__, url_prefix='/api/trading')


@trading_bp.route('/orders/place', methods=['POST'])
def place_order():
    """Place a new order"""
    try:
        from flask import current_app
        
        if not hasattr(current_app, 'trade_executor'):
            return jsonify({'status': 'error', 'message': 'Trading not initialized'}), 400
        
        data = request.json or {}
        symbol = str(data.get('symbol', '')).upper().strip()
        quantity = data.get('quantity', 0)
        price = data.get('price', 0)
        side = str(data.get('side', 'BUY')).upper().strip()
        order_type = str(data.get('order_type', 'LIMIT')).upper().strip()
        exchange = str(data.get('exchange', 'NSE')).upper().strip()
        trigger_price = data.get('trigger_price')
        product = str(data.get('product', 'CNC')).upper().strip()
        variety = str(data.get('variety', 'Regular')).strip()
        gtt_trigger = data.get('gtt_trigger')  # GTT trigger price
        market_protection = data.get('market_protection')  # Market protection %
        comments = data.get('comments', '')

        logger.info(
            "Order request received | symbol=%s exchange=%s side=%s type=%s qty=%s price=%s trigger=%s product=%s variety=%s gtt=%s mp=%s",
            symbol, exchange, side, order_type, quantity, price, trigger_price, product, variety, gtt_trigger, market_protection,
        )

        # Log audit trail (algo recommendation vs user overrides)
        if comments and 'Algo:' in comments:
            logger.info("Audit trail | %s", comments)
        
        # Validate input (MARKET orders can be sent without a positive price).
        if not symbol or quantity <= 0:
            return jsonify({'status': 'error', 'message': 'Invalid order parameters'}), 400

        if order_type != 'MARKET' and price <= 0:
            return jsonify({'status': 'error', 'message': 'Price must be greater than 0 for non-market orders'}), 400
        
        # Place primary order
        from src.trading.executor import OrderSide, OrderType
        
        order, message = current_app.trade_executor.place_order(
            symbol=symbol,
            quantity=quantity,
            price=price,
            side=OrderSide[side],
            order_type=OrderType[order_type],
            exchange=exchange,
            trigger_price=trigger_price,
            product=product,
            variety=variety,
            comments=comments
        )

        gtt_id = None
        
        if order:
            logger.info("Order request success | order_id=%s symbol=%s", order.order_id, symbol)

            # Place GTT order if enabled
            if gtt_trigger and hasattr(current_app, 'zerodha_client'):
                try:
                    gtt_id = current_app.zerodha_client.place_gtt(
                        tradingsymbol=symbol,
                        exchange=exchange,
                        trigger_values=[float(gtt_trigger)],
                        last_price=float(price) if price > 0 else float(gtt_trigger),
                        orders=[{
                            'transaction_type': side,
                            'quantity': int(quantity),
                            'price': float(gtt_trigger),
                            'order_type': 'LIMIT',
                            'product': product,
                        }],
                    )
                    logger.info("GTT placed | gtt_id=%s symbol=%s trigger=%s", gtt_id, symbol, gtt_trigger)
                except Exception as gtt_err:
                    logger.warning("GTT placement failed: %s", gtt_err)

            # Track position in position_manager for BUY orders
            if hasattr(current_app, 'position_manager') and side == 'BUY':
                try:
                    current_app.position_manager.add_position(symbol, quantity, price)
                except Exception as pm_err:
                    logger.warning("Could not update position_manager: %s", pm_err)

            # Invalidate dashboard caches so fresh data is fetched
            if hasattr(current_app, '_api_cache') and hasattr(current_app, '_api_cache_lock'):
                with current_app._api_cache_lock:
                    current_app._api_cache.pop('portfolio-summary', None)
                    current_app._api_cache.pop('dashboard-batch', None)

            resp_data = {
                'status': 'success',
                'message': message,
                'order': order.to_dict()
            }
            if gtt_id:
                resp_data['gtt_id'] = gtt_id

            return jsonify(resp_data), 200
        else:
            logger.warning("Order request failed | symbol=%s reason=%s", symbol, message)
            return jsonify({
                'status': 'error',
                'message': message
            }), 400
    
    except KeyError as e:
        logger.error(f"Invalid order enum value: {str(e)}")
        return jsonify({'status': 'error', 'message': f'Invalid order parameter: {str(e)}'}), 400
    except Exception as e:
        logger.error(f"Error placing order: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@trading_bp.route('/orders/<order_id>/cancel', methods=['POST'])
def cancel_order(order_id):
    """Cancel an order"""
    try:
        from flask import current_app
        
        if not hasattr(current_app, 'trade_executor'):
            return jsonify({'status': 'error', 'message': 'Trading not initialized'}), 400
        
        success, message = current_app.trade_executor.cancel_order(order_id)
        
        if success:
            return jsonify({
                'status': 'success',
                'message': message
            }), 200
        else:
            return jsonify({
                'status': 'error',
                'message': message
            }), 400
    
    except Exception as e:
        logger.error(f"Error cancelling order: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@trading_bp.route('/orders/<order_id>/modify', methods=['POST'])
def modify_order(order_id):
    """Modify an order"""
    try:
        from flask import current_app
        
        if not hasattr(current_app, 'trade_executor'):
            return jsonify({'status': 'error', 'message': 'Trading not initialized'}), 400
        
        data = request.json
        quantity = data.get('quantity')
        price = data.get('price')
        trigger_price = data.get('trigger_price')
        
        success, message = current_app.trade_executor.modify_order(
            order_id=order_id,
            quantity=quantity,
            price=price,
            trigger_price=trigger_price
        )
        
        if success:
            order = current_app.trade_executor.get_order(order_id)
            return jsonify({
                'status': 'success',
                'message': message,
                'order': order.to_dict() if order else None
            }), 200
        else:
            return jsonify({
                'status': 'error',
                'message': message
            }), 400
    
    except Exception as e:
        logger.error(f"Error modifying order: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@trading_bp.route('/orders', methods=['GET'])
def get_orders():
    """Get all orders"""
    try:
        from flask import current_app
        
        if not hasattr(current_app, 'trade_executor'):
            return jsonify({'status': 'error', 'message': 'Trading not initialized'}), 400
        
        order_type = request.args.get('type', 'all')  # all, pending, executed
        
        if order_type == 'pending':
            orders = current_app.trade_executor.get_pending_orders()
        elif order_type == 'executed':
            orders = current_app.trade_executor.get_executed_orders()
        else:
            orders = current_app.trade_executor.get_all_orders()
        
        return jsonify({
            'status': 'success',
            'orders': [order.to_dict() for order in orders],
            'count': len(orders)
        }), 200
    
    except Exception as e:
        logger.error(f"Error getting orders: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@trading_bp.route('/orders/<order_id>', methods=['GET'])
def get_order(order_id):
    """Get a specific order"""
    try:
        from flask import current_app
        
        if not hasattr(current_app, 'trade_executor'):
            return jsonify({'status': 'error', 'message': 'Trading not initialized'}), 400
        
        order = current_app.trade_executor.get_order(order_id)
        
        if order:
            return jsonify({
                'status': 'success',
                'order': order.to_dict()
            }), 200
        else:
            return jsonify({
                'status': 'error',
                'message': f'Order {order_id} not found'
            }), 404
    
    except Exception as e:
        logger.error(f"Error getting order: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@trading_bp.route('/positions', methods=['GET'])
def get_positions():
    """Get all open positions"""
    try:
        from flask import current_app
        
        if not hasattr(current_app, 'position_manager'):
            return jsonify({'status': 'error', 'message': 'Position tracking not initialized'}), 400
        
        positions = current_app.position_manager.get_all_positions()
        stats = current_app.position_manager.get_statistics()
        
        return jsonify({
            'status': 'success',
            'positions': [pos.to_dict() for pos in positions],
            'statistics': stats
        }), 200
    
    except Exception as e:
        logger.error(f"Error getting positions: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@trading_bp.route('/positions/<symbol>', methods=['GET'])
def get_position(symbol):
    """Get a specific position"""
    try:
        from flask import current_app
        
        if not hasattr(current_app, 'position_manager'):
            return jsonify({'status': 'error', 'message': 'Position tracking not initialized'}), 400
        
        position = current_app.position_manager.get_position(symbol.upper())
        
        if position:
            return jsonify({
                'status': 'success',
                'position': position.to_dict()
            }), 200
        else:
            return jsonify({
                'status': 'error',
                'message': f'No position found for {symbol}'
            }), 404
    
    except Exception as e:
        logger.error(f"Error getting position: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@trading_bp.route('/risk/validate', methods=['POST'])
def validate_trade():
    """Validate a trade against risk parameters"""
    try:
        from flask import current_app
        
        if not hasattr(current_app, 'risk_manager'):
            return jsonify({'status': 'error', 'message': 'Risk manager not initialized'}), 400
        
        data = request.json
        entry_price = data.get('entry_price', 0)
        stop_loss = data.get('stop_loss', 0)
        target_price = data.get('target_price', 0)
        shares = data.get('shares', 0)
        order_side = data.get('side', 'BUY')
        
        current_positions = len(current_app.position_manager.get_all_positions())
        
        validation = current_app.risk_manager.validate_trade(
            entry_price=entry_price,
            stop_loss=stop_loss,
            target_price=target_price,
            shares=shares,
            current_positions=current_positions,
            order_side=order_side
        )
        
        return jsonify({
            'status': 'success',
            'validation': validation
        }), 200
    
    except Exception as e:
        logger.error(f"Error validating trade: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@trading_bp.route('/risk/calculate-position-size', methods=['POST'])
def calculate_position_size():
    """Calculate optimal position size based on risk"""
    try:
        from flask import current_app
        
        if not hasattr(current_app, 'risk_manager'):
            return jsonify({'status': 'error', 'message': 'Risk manager not initialized'}), 400
        
        data = request.json
        current_price = data.get('current_price', 0)
        stop_loss_price = data.get('stop_loss_price', 0)
        risk_percent = data.get('risk_percent', 1.0)
        
        shares = current_app.risk_manager.calculate_position_size(
            current_price=current_price,
            stop_loss_price=stop_loss_price,
            risk_percent=risk_percent
        )
        
        stop_loss = current_app.risk_manager.calculate_stop_loss(current_price, risk_percent)
        target_price = current_app.risk_manager.calculate_target_price(current_price, risk_percent * 2)
        rr_ratio = current_app.risk_manager.calculate_risk_reward_ratio(
            current_price, stop_loss, target_price
        )
        
        return jsonify({
            'status': 'success',
            'shares': shares,
            'position_value': current_price * shares,
            'stop_loss': stop_loss,
            'target_price': target_price,
            'rr_ratio': rr_ratio
        }), 200
    
    except Exception as e:
        logger.error(f"Error calculating position size: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@trading_bp.route('/trading-summary', methods=['GET'])
def get_trading_summary():
    """Get trading summary and stats"""
    try:
        from flask import current_app
        
        summary = {
            'orders': {
                'total': len(current_app.trade_executor.get_all_orders()),
                'pending': len(current_app.trade_executor.get_pending_orders()),
                'executed': len(current_app.trade_executor.get_executed_orders())
            },
            'positions': {
                'total_positions': len(current_app.position_manager.get_all_positions()),
                'total_value': current_app.position_manager.get_total_value(),
                'total_pnl': current_app.position_manager.get_total_pnl(),
                'total_pnl_percent': current_app.position_manager.get_total_pnl_percent()
            },
            'risk': {
                'account_balance': current_app.risk_manager.account_balance,
                'daily_loss': current_app.risk_manager.daily_loss,
                'daily_pnl': current_app.risk_manager.daily_pnl
            }
        }
        
        return jsonify({
            'status': 'success',
            'summary': summary,
            'timestamp': datetime.now().isoformat()
        }), 200
    
    except Exception as e:
        logger.error(f"Error getting trading summary: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


__all__ = ['trading_bp']
