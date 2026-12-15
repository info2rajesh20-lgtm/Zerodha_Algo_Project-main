"""
WebSocket handler for real-time dashboard updates
"""

import logging
from flask import current_app
from flask_socketio import emit, join_room, leave_room
from datetime import datetime

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Manages WebSocket connections and real-time data streaming"""
    
    def __init__(self):
        self.active_connections = {}
        self.price_subscriptions = {}  # symbol -> list of session_ids
        
    def emit_portfolio_update(self, data, room=None):
        """Emit portfolio update to connected clients"""
        try:
            emit('portfolio_update', {
                'timestamp': datetime.now().isoformat(),
                'data': data,
                'status': 'success'
            }, room=room)
            logger.info(f"Portfolio update emitted to room: {room}")
        except Exception as e:
            logger.error(f"Error emitting portfolio update: {str(e)}")
    
    def emit_price_update(self, symbol, price, change, change_pct):
        """Emit real-time price update for a stock"""
        try:
            if symbol in self.price_subscriptions:
                rooms = self.price_subscriptions[symbol]
                for room in rooms:
                    emit('price_update', {
                        'symbol': symbol,
                        'price': price,
                        'change': change,
                        'change_pct': change_pct,
                        'timestamp': datetime.now().isoformat()
                    }, room=room)
            logger.debug(f"Price update for {symbol}: ₹{price} ({change_pct:+.2f}%)")
        except Exception as e:
            logger.error(f"Error emitting price update: {str(e)}")
    
    def emit_recommendation_update(self, recommendations, room=None):
        """Emit new recommendations to connected clients"""
        try:
            emit('recommendation_update', {
                'timestamp': datetime.now().isoformat(),
                'recommendations': recommendations,
                'status': 'success'
            }, room=room)
            logger.info(f"Recommendations updated for room: {room}")
        except Exception as e:
            logger.error(f"Error emitting recommendations: {str(e)}")
    
    def emit_scan_progress(self, progress, status, room=None):
        """Emit market scan progress"""
        try:
            emit('scan_progress', {
                'progress': progress,
                'status': status,
                'timestamp': datetime.now().isoformat()
            }, room=room)
            logger.info(f"Scan progress: {progress}% - {status}")
        except Exception as e:
            logger.error(f"Error emitting scan progress: {str(e)}")
    
    def emit_alert(self, alert_type, title, message, room=None):
        """Emit alert/notification to connected clients"""
        try:
            emit('alert', {
                'type': alert_type,
                'title': title,
                'message': message,
                'timestamp': datetime.now().isoformat()
            }, room=room)
            logger.info(f"Alert sent: {alert_type} - {title}")
        except Exception as e:
            logger.error(f"Error emitting alert: {str(e)}")
    
    def subscribe_to_price(self, symbol, session_id):
        """Subscribe a client to price updates for a symbol"""
        if symbol not in self.price_subscriptions:
            self.price_subscriptions[symbol] = []
        if session_id not in self.price_subscriptions[symbol]:
            self.price_subscriptions[symbol].append(session_id)
        logger.info(f"Subscribed {session_id} to {symbol} price updates")
    
    def unsubscribe_from_price(self, symbol, session_id):
        """Unsubscribe a client from price updates"""
        if symbol in self.price_subscriptions:
            if session_id in self.price_subscriptions[symbol]:
                self.price_subscriptions[symbol].remove(session_id)
            if not self.price_subscriptions[symbol]:
                del self.price_subscriptions[symbol]
        logger.info(f"Unsubscribed {session_id} from {symbol} price updates")


# Global instance
ws_manager = WebSocketManager()


def register_websocket_handlers(socketio):
    """Register WebSocket event handlers"""
    
    @socketio.on('connect')
    def on_connect():
        """Handle client connection"""
        from flask import session, request
        if current_app.config.get('SESSION_TYPE') == 'redis' and (
                not session.get('user_id') or not session.get('broker_connected')):
            return False
        logger.info(f"Client connected: {request.sid}")
        emit('connection_response', {
            'status': 'connected',
            'message': 'Connected to Zerodha Trading Agent',
            'timestamp': datetime.now().isoformat()
        })
    
    @socketio.on('disconnect')
    def on_disconnect():
        """Handle client disconnection"""
        from flask import request
        logger.info(f"Client disconnected: {request.sid}")
        # Clean up subscriptions
        symbols_to_remove = []
        for symbol in ws_manager.price_subscriptions:
            if request.sid in ws_manager.price_subscriptions[symbol]:
                ws_manager.unsubscribe_from_price(symbol, request.sid)
    
    @socketio.on('subscribe_portfolio')
    def on_subscribe_portfolio():
        """Subscribe to portfolio updates"""
        from flask import request
        join_room('portfolio_updates')
        logger.info(f"Client {request.sid} subscribed to portfolio updates")
        emit('subscription_status', {
            'channel': 'portfolio',
            'status': 'subscribed',
            'message': 'Now receiving portfolio updates'
        })
    
    @socketio.on('unsubscribe_portfolio')
    def on_unsubscribe_portfolio():
        """Unsubscribe from portfolio updates"""
        from flask import request
        leave_room('portfolio_updates')
        logger.info(f"Client {request.sid} unsubscribed from portfolio updates")
    
    @socketio.on('subscribe_price')
    def on_subscribe_price(data):
        """Subscribe to price updates for specific stock"""
        from flask import request
        symbol = data.get('symbol', '').upper()
        if symbol:
            join_room(f'price_{symbol}')
            ws_manager.subscribe_to_price(symbol, request.sid)
            emit('subscription_status', {
                'channel': 'price',
                'symbol': symbol,
                'status': 'subscribed',
                'message': f'Now receiving price updates for {symbol}'
            })
    
    @socketio.on('unsubscribe_price')
    def on_unsubscribe_price(data):
        """Unsubscribe from price updates"""
        from flask import request
        symbol = data.get('symbol', '').upper()
        if symbol:
            leave_room(f'price_{symbol}')
            ws_manager.unsubscribe_from_price(symbol, request.sid)
    
    @socketio.on('request_portfolio_update')
    def on_request_portfolio_update():
        """Client requests immediate portfolio update"""
        from flask import request
        from src.portfolio.analyzer import PortfolioAnalyzer
        try:
            if current_app.api_client:
                analyzer = PortfolioAnalyzer(current_app.api_client)
                summary = analyzer.get_portfolio_summary()
                ws_manager.emit_portfolio_update(summary, room=request.sid)
            else:
                emit('error', {'message': 'API client not initialized'})
        except Exception as e:
            logger.error(f"Error getting portfolio update: {str(e)}")
            emit('error', {'message': str(e)})
    
    @socketio.on('start_market_scan')
    def on_start_market_scan(data):
        """Start market scan and emit progress updates"""
        from flask import request
        from src.scanner.market_scanner import StockScanner
        try:
            limit = data.get('limit', 100)
            ws_manager.emit_scan_progress(0, 'Initializing scan...', room=request.sid)
            
            if current_app.stock_scanner is None:
                current_app.stock_scanner = StockScanner()
            
            scanner = current_app.stock_scanner
            ws_manager.emit_scan_progress(10, 'Fetching instruments...', room=request.sid)
            
            # Get symbols to scan
            symbols = scanner.get_symbols_to_scan(limit)
            
            ws_manager.emit_scan_progress(25, f'Scanning {len(symbols)} stocks...', room=request.sid)
            
            # Run scan with progress tracking
            results = scanner.scan_market(limit=limit)
            
            ws_manager.emit_scan_progress(90, 'Processing results...', room=request.sid)
            
            # Emit recommendations
            buy_recs = scanner.get_buy_recommendations()
            sell_recs = scanner.get_sell_recommendations()
            
            ws_manager.emit_scan_progress(100, 'Scan complete!', room=request.sid)
            
            emit('scan_complete', {
                'status': 'success',
                'buy_count': len(buy_recs),
                'sell_count': len(sell_recs),
                'total_scanned': len(symbols),
                'recommendations': {
                    'buy': buy_recs[:5],  # Top 5
                    'sell': sell_recs[:5]
                }
            }, room=request.sid)
            
            # Alert all subscribers
            ws_manager.emit_alert('scan', 'Market Scan Complete', 
                                f'Found {len(buy_recs)} buy signals and {len(sell_recs)} sell signals',
                                room='portfolio_updates')
            
        except Exception as e:
            logger.error(f"Error in market scan: {str(e)}")
            ws_manager.emit_scan_progress(0, f'Error: {str(e)}', room=request.sid)
            emit('error', {'message': str(e)})
    
    @socketio.on('get_price_history')
    def on_get_price_history(data):
        """Get price history for charting"""
        from flask import request
        try:
            symbol = data.get('symbol', '').upper()
            days = data.get('days', 30)
            
            if current_app.api_client:
                from src.analysis.indicators import TechnicalIndicators
                import pandas as pd
                
                # Fetch historical data
                hist = current_app.api_client.get_historical_data(symbol, days=days)
                
                if hist is not None and len(hist) > 0:
                    # Convert to list format for JSON serialization
                    history = []
                    for idx, row in hist.iterrows():
                        history.append({
                            'date': str(row.get('date', idx)) if 'date' in row else str(idx),
                            'open': float(row.get('open_price', 0)),
                            'high': float(row.get('high', 0)),
                            'low': float(row.get('low', 0)),
                            'close': float(row.get('close_price', 0)),
                            'volume': int(row.get('volume', 0))
                        })
                    
                    emit('price_history', {
                        'symbol': symbol,
                        'data': history,
                        'status': 'success'
                    }, room=request.sid)
                else:
                    emit('error', {'message': f'No data available for {symbol}'})
            else:
                emit('error', {'message': 'API client not initialized'})
        except Exception as e:
            logger.error(f"Error getting price history: {str(e)}")
            emit('error', {'message': str(e)})
    
    logger.info("WebSocket handlers registered successfully")


__all__ = ['WebSocketManager', 'ws_manager', 'register_websocket_handlers']
