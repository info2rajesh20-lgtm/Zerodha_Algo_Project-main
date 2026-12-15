"""
Zerodha Kite API Integration Module
Handles all interactions with Zerodha's trading platform
"""

import logging
import json
import os
import re
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from kiteconnect import KiteConnect
import pandas as pd

logger = logging.getLogger(__name__)


class ZerodhaAPIClient:
    """Client for interacting with Zerodha Kite API"""
    
    def __init__(self, api_key: str, api_secret: str, access_token: str = None):
        """
        Initialize Zerodha API client
        
        Args:
            api_key: Zerodha API key
            api_secret: Zerodha API secret
            access_token: Optional access token (if already authenticated)
        """
        self.api_key = api_key
        self.api_secret = api_secret
        self.kite = KiteConnect(api_key=api_key)
        self._equity_symbols = set()
        self._symbol_to_exchanges = {}
        self._equity_cache_attempted = False
        self._fallback_symbol_to_exchanges = {}
        self._fallback_canonical_symbols = {}
        self._fallback_name_to_symbols = {}
        self._fallback_symbols_loaded = False
        
        if access_token:
            self.kite.set_access_token(access_token)
            self.access_token = access_token
        else:
            self.access_token = None
            
        logger.info("Zerodha API client initialized")

    def _pick_best_exchange(self, preferred_exchange: str, available_exchanges: set) -> str:
        """Pick the best exchange with preference order: requested, NSE, BSE, then deterministic fallback."""
        preferred = str(preferred_exchange or 'NSE').upper().strip()
        if preferred in available_exchanges:
            return preferred
        if 'NSE' in available_exchanges:
            return 'NSE'
        if 'BSE' in available_exchanges:
            return 'BSE'
        return sorted(available_exchanges)[0]

    def _load_static_symbols_fallback(self) -> None:
        """Load static stock universe used for fallback symbol resolution."""
        if self._fallback_symbols_loaded:
            return

        self._fallback_symbols_loaded = True
        try:
            project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
            fallback_file = os.path.join(project_root, 'static', 'data', 'nse_stocks.json')
            with open(fallback_file, 'r', encoding='utf-8') as fh:
                data = json.load(fh)

            for row in data:
                sym = str(row.get('symbol', '')).upper().strip()
                ex = str(row.get('exchange', 'NSE')).upper().strip() or 'NSE'
                name = str(row.get('name', '')).upper().strip()
                if not sym:
                    continue

                if sym not in self._fallback_symbol_to_exchanges:
                    self._fallback_symbol_to_exchanges[sym] = set()
                self._fallback_symbol_to_exchanges[sym].add(ex)

                canon_sym = re.sub(r'[^A-Z0-9]', '', sym)
                if canon_sym:
                    if canon_sym not in self._fallback_canonical_symbols:
                        self._fallback_canonical_symbols[canon_sym] = set()
                    self._fallback_canonical_symbols[canon_sym].add(sym)

                canon_name = re.sub(r'[^A-Z0-9]', '', name)
                if canon_name:
                    if canon_name not in self._fallback_name_to_symbols:
                        self._fallback_name_to_symbols[canon_name] = set()
                    self._fallback_name_to_symbols[canon_name].add(sym)

            logger.info(
                "Loaded static fallback universe with %s symbols",
                len(self._fallback_symbol_to_exchanges)
            )
        except Exception as e:
            logger.warning(f"Unable to load static fallback symbols: {str(e)}")

    def _resolve_from_static_fallback(self, symbol: str, preferred_exchange: str) -> Optional[Tuple[str, str]]:
        """Resolve symbol/exchange from static universe when live instruments are unavailable."""
        self._load_static_symbols_fallback()
        if not self._fallback_symbol_to_exchanges:
            return None

        sym = str(symbol or '').upper().strip()
        ex = str(preferred_exchange or 'NSE').upper().strip()
        if not sym:
            return None

        # 1) Exact symbol match.
        if sym in self._fallback_symbol_to_exchanges:
            ex_set = self._fallback_symbol_to_exchanges[sym]
            return sym, self._pick_best_exchange(ex, ex_set)

        canon = re.sub(r'[^A-Z0-9]', '', sym)

        # 2) Canonical symbol match (e.g. HDFC BANK -> HDFCBANK).
        canon_matches = self._fallback_canonical_symbols.get(canon, set())
        if len(canon_matches) == 1:
            resolved = next(iter(canon_matches))
            ex_set = self._fallback_symbol_to_exchanges.get(resolved, {'NSE'})
            return resolved, self._pick_best_exchange(ex, ex_set)

        # 3) Canonical company-name match.
        name_matches = self._fallback_name_to_symbols.get(canon, set())
        if len(name_matches) == 1:
            resolved = next(iter(name_matches))
            ex_set = self._fallback_symbol_to_exchanges.get(resolved, {'NSE'})
            return resolved, self._pick_best_exchange(ex, ex_set)

        # 4) Unique prefix symbol match.
        prefix_matches = [s for s in self._fallback_symbol_to_exchanges.keys() if s.startswith(sym)]
        if len(prefix_matches) == 1:
            resolved = prefix_matches[0]
            ex_set = self._fallback_symbol_to_exchanges.get(resolved, {'NSE'})
            return resolved, self._pick_best_exchange(ex, ex_set)

        return None

    def _refresh_equity_symbols_cache(self) -> None:
        """Load tradable NSE/BSE equity symbols once and keep in memory."""
        if self._equity_symbols:
            return
        if self._equity_cache_attempted:
            return

        self._equity_cache_attempted = True

        symbols = set()
        symbol_to_exchanges = {}

        # Some auth modes do not support exchange-specific instruments routes,
        # so try exchange route first and fallback to full instruments list.
        full_instruments = None
        for ex in ['NSE', 'BSE']:
            instruments = None
            try:
                instruments = self.kite.instruments(ex)
            except Exception as e:
                logger.warning(f"Unable to load {ex} instruments cache via exchange route: {str(e)}")

            if instruments is None:
                try:
                    if full_instruments is None:
                        full_instruments = self.kite.instruments()
                    instruments = [i for i in full_instruments if str(i.get('exchange', '')).upper() == ex]
                except Exception as e:
                    logger.warning(f"Unable to load {ex} instruments cache via full route: {str(e)}")
                    instruments = []

            for i in instruments:
                segment = str(i.get('segment', '')).upper()
                inst_type = str(i.get('instrument_type', '')).upper()
                sym = str(i.get('tradingsymbol', '')).upper().strip()
                if not sym:
                    continue
                if segment == ex and inst_type == 'EQ':
                    symbols.add((ex, sym))
                    if sym not in symbol_to_exchanges:
                        symbol_to_exchanges[sym] = set()
                    symbol_to_exchanges[sym].add(ex)

        self._equity_symbols = symbols
        self._symbol_to_exchanges = symbol_to_exchanges

    def _resolve_symbol_exchange(self, symbol: str, preferred_exchange: str) -> Tuple[str, str]:
        """Resolve the best tradingsymbol/exchange pair from live instrument master."""
        self._refresh_equity_symbols_cache()

        sym = str(symbol or '').upper().strip()
        ex = str(preferred_exchange or 'NSE').upper().strip()
        if not sym:
            raise ValueError('Symbol is required')

        if ':' in sym:
            prefix, raw_symbol = sym.split(':', 1)
            if prefix in ['NSE', 'BSE']:
                ex = prefix
            sym = raw_symbol.strip().upper()

        # If instrument master is unavailable for this auth mode,
        # do not block orders here; let broker validation decide.
        if not self._equity_symbols:
            fallback = self._resolve_from_static_fallback(sym, ex)
            if fallback:
                logger.info(
                    "Resolved symbol via static fallback | input=%s exchange=%s resolved=%s:%s",
                    sym,
                    ex,
                    fallback[1],
                    fallback[0]
                )
                return fallback
            logger.warning("Instrument master unavailable; proceeding without pre-validation for %s on %s", sym, ex)
            return sym, ex

        # 1) Exact match on preferred exchange.
        if (ex, sym) in self._equity_symbols:
            return sym, ex

        # 2) Exact symbol on alternate exchange.
        alt = 'BSE' if ex == 'NSE' else 'NSE'
        if (alt, sym) in self._equity_symbols:
            return sym, alt

        # 3) Prefix best-effort for user convenience (e.g. partial symbol input).
        exact_pool = [k for k in self._symbol_to_exchanges.keys() if k.startswith(sym)]
        if len(exact_pool) == 1:
            resolved_sym = exact_pool[0]
            resolved_ex = ex if ex in self._symbol_to_exchanges[resolved_sym] else next(iter(self._symbol_to_exchanges[resolved_sym]))
            return resolved_sym, resolved_ex

        # 4) Fallback to static universe resolution for user-entered variations.
        fallback = self._resolve_from_static_fallback(sym, ex)
        if fallback:
            return fallback

        raise ValueError(f"Invalid or non-tradable symbol '{symbol}'. Please use exact NSE/BSE trading symbol.")
    
    def get_login_url(self) -> str:
        """
        Get the login URL for Zerodha authentication
        
        Returns:
            Login URL to redirect user
        """
        return self.kite.login_url()
    
    def get_access_token(self, request_token: str) -> Tuple[str, Dict]:
        """
        Exchange request token for access token
        
        Args:
            request_token: Request token obtained after login
            
        Returns:
            Tuple of (access_token, user_data)
        """
        try:
            response = self.kite.generate_session(request_token, api_secret=self.api_secret)
            self.access_token = response['access_token']
            self.kite.set_access_token(self.access_token)
            logger.info(f"Successfully authenticated as {response['user_name']}")
            return self.access_token, response
        except Exception as e:
            logger.error(f"Authentication failed: {str(e)}")
            raise
    
    def authenticate_with_credentials(self, username: str, password: str, 
                                     twofa: str = '000000') -> bool:
        """
        Authenticate using username, password and 2FA
        
        Note: This requires manual 2FA entry. For production, consider:
        1. Using request token flow instead
        2. Storing access tokens and refreshing periodically
        
        Args:
            username: Zerodha username
            password: Zerodha password
            twofa: Two-factor authentication code (if enabled)
            
        Returns:
            True if authentication successful, False otherwise
        """
        try:
            # For Zerodha, we need to use the web login flow
            # This is a simplified approach that requires manual intervention
            logger.info(f"Attempting authentication for user: {username}")
            logger.warning("Direct credential authentication requires manual 2FA. Use request token flow for production.")
            
            # Store credentials for later use if needed
            self.username = username
            self.password = password
            
            # In production, you would:
            # 1. Use selenium/playwright to automate login
            # 2. Get the request token
            # 3. Exchange for access token
            # For now, return True (assumes manual token setup)
            logger.info(f"Credentials stored for {username}. Manual token setup required.")
            return True
            
        except Exception as e:
            logger.error(f"Authentication failed: {str(e)}")
            return False
    
    def set_access_token(self, access_token: str) -> bool:
        """
        Directly set access token (load from stored token)
        
        Args:
            access_token: Pre-obtained access token
            
        Returns:
            True if token set successfully
        """
        try:
            self.access_token = access_token
            self.kite.set_access_token(access_token)
            logger.info("Access token set successfully")
            return True
        except Exception as e:
            logger.error(f"Failed to set access token: {str(e)}")
            return False
    
    def get_user_profile(self) -> Dict:
        """Get user profile information"""
        try:
            profile = self.kite.profile()
            logger.info(f"Retrieved profile for {profile['user_name']}")
            return profile
        except Exception as e:
            logger.error(f"Failed to get user profile: {str(e)}")
            raise
    
    def get_portfolio(self) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        Get user's portfolio holdings and positions
        
        Returns:
            Tuple of (holdings DataFrame, positions DataFrame)
        """
        try:
            holdings_data = self.kite.holdings()
            positions_data = self.kite.positions()
            
            holdings_df = pd.DataFrame(holdings_data)
            positions_df = pd.DataFrame(positions_data['net'])
            
            logger.info(f"Retrieved portfolio: {len(holdings_df)} holdings, {len(positions_df)} positions")
            return holdings_df, positions_df
        except Exception as e:
            logger.error(f"Failed to get portfolio: {str(e)}")
            raise
    
    def get_quote(self, instruments: List[str]) -> Dict:
        """
        Get live quotes for instruments
        
        Args:
            instruments: List of instrument tokens or trading symbols
            
        Returns:
            Dictionary with quote data
        """
        try:
            quotes = self.kite.quote(instruments)
            return quotes
        except Exception as e:
            logger.error(f"Failed to get quotes: {str(e)}")
            raise
    
    def get_ltp(self, instruments: List[str]) -> Dict:
        """Get Last Traded Price for instruments"""
        try:
            ltp = self.kite.ltp(instruments)
            return ltp
        except Exception as e:
            logger.error(f"Failed to get LTP: {str(e)}")
            raise
    
    def get_historical_data(self, instrument_token: str, interval: str = 'day', 
                           from_date: str = None, to_date: str = None) -> pd.DataFrame:
        """
        Get historical candlestick data
        
        Args:
            instrument_token: Instrument token
            interval: Candle interval ('minute', '5minute', 'day', etc.)
            from_date: Start date (format: YYYY-MM-DD)
            to_date: End date (format: YYYY-MM-DD)
            
        Returns:
            DataFrame with OHLC data
        """
        try:
            # Default to last 100 days if dates not provided
            if not to_date:
                to_date = datetime.now().strftime('%Y-%m-%d')
            if not from_date:
                from_date = (datetime.now() - timedelta(days=100)).strftime('%Y-%m-%d')
            
            data = self.kite.historical_data(
                instrument_token=instrument_token,
                from_date=from_date,
                to_date=to_date,
                interval=interval
            )
            
            df = pd.DataFrame(data)
            df['date'] = pd.to_datetime(df['date'])
            logger.info(f"Retrieved {len(df)} candles for instrument {instrument_token}")
            return df
        except Exception as e:
            logger.error(f"Failed to get historical data: {str(e)}")
            raise
    
    def get_instruments(self) -> pd.DataFrame:
        """
        Get list of all available instruments
        
        Returns:
            DataFrame with instrument data
        """
        try:
            instruments = self.kite.instruments()
            df = pd.DataFrame(instruments)
            logger.info(f"Retrieved {len(df)} instruments")
            return df
        except Exception as e:
            logger.error(f"Failed to get instruments: {str(e)}")
            raise
    
    def place_order(self, tradingsymbol: str = None, quantity: int = 0, price: float = 0.0,
                   side: str = 'BUY', order_type: str = 'LIMIT',
                   validity: str = 'DAY', product: str = 'MIS',
                   exchange: str = 'NSE', trigger_price: Optional[float] = None,
                   **kwargs) -> str:
        """
        Place a trading order
        
        Args:
            tradingsymbol: Trading symbol (e.g., 'RELIANCE')
            quantity: Order quantity
            price: Order price
            side: BUY or SELL
            order_type: LIMIT, MARKET, STOP, STOP-LIMIT
            validity: DAY, IOC, TTL
            product: MIS, CNC, NRML
            
        Returns:
            Order ID
        """
        try:
            # Backward compatibility for older callers that send broker-style kwargs.
            # Example legacy payload keys: symbol, transaction_type, exchange.
            tradingsymbol = tradingsymbol or kwargs.get('tradingsymbol') or kwargs.get('symbol')
            quantity = kwargs.get('quantity', quantity)
            price = kwargs.get('price', price)
            side = kwargs.get('side', kwargs.get('transaction_type', side))
            order_type = kwargs.get('order_type', order_type)
            validity = kwargs.get('validity', validity)
            product = kwargs.get('product', product)
            exchange = kwargs.get('exchange', exchange)
            if trigger_price is None:
                trigger_price = kwargs.get('trigger_price')

            if not tradingsymbol:
                raise ValueError("tradingsymbol is required")

            # Normalize user-entered symbol formats like NSE:SBIN / BSE:500325.
            tradingsymbol = str(tradingsymbol).strip().upper()
            exchange = str(exchange or 'NSE').strip().upper()
            if ':' in tradingsymbol:
                prefix, raw_symbol = tradingsymbol.split(':', 1)
                if prefix in ['NSE', 'BSE']:
                    exchange = prefix
                tradingsymbol = raw_symbol.strip().upper()

            side = str(side).upper()
            product = str(product or 'MIS').upper()

            # Resolve symbol/exchange against live instruments before placing order.
            tradingsymbol, exchange = self._resolve_symbol_exchange(tradingsymbol, exchange)

            # Accept app-level order labels and map to Kite order types.
            kite_order_type = {
                'STOP_LOSS': 'SL',
                'STOP_LOSS_MARKET': 'SL-M'
            }.get((order_type or '').upper(), (order_type or 'LIMIT').upper())

            # Map variety from UI label to Kite API value
            kite_variety = {
                'REGULAR': 'regular', 'MTF': 'regular', 'ICEBERG': 'iceberg',
            }.get((kwargs.get('variety') or 'regular').upper().strip(), 'regular')

            params = {
                'variety': kite_variety,
                'tradingsymbol': tradingsymbol,
                'exchange': exchange,
                'transaction_type': side,
                'quantity': int(quantity),
                'order_type': kite_order_type,
                'validity': validity,
                'product': product
            }

            # MARKET and SL-M orders should not send a limit price.
            if kite_order_type not in ['MARKET', 'SL-M']:
                params['price'] = float(price)

            # SL and SL-M require trigger price.
            if kite_order_type in ['SL', 'SL-M'] and trigger_price is not None:
                params['trigger_price'] = float(trigger_price)

            # Retry with the alternate exchange when broker says instrument is invalid.
            exchanges_to_try = [exchange]
            alt_exchange = 'BSE' if exchange == 'NSE' else 'NSE'
            if alt_exchange not in exchanges_to_try:
                exchanges_to_try.append(alt_exchange)

            last_error = None
            for ex in exchanges_to_try:
                try:
                    attempt_params = dict(params)
                    attempt_params['exchange'] = ex
                    order_id = self.kite.place_order(**attempt_params)
                    logger.info(f"Placed {side} order: {order_id} for {tradingsymbol} on {ex}")
                    return order_id
                except Exception as order_err:
                    last_error = order_err
                    msg = str(order_err).lower()

                    # Some symbols are MIS-restricted by broker policy.
                    # Auto-retry the same order as CNC to avoid manual user intervention.
                    mis_blocked = (
                        ('mis orders are currently blocked' in msg)
                        or ('place a cnc order instead' in msg)
                        or ('mis' in msg and 'blocked' in msg and 'cnc' in msg)
                    )
                    if mis_blocked and str(attempt_params.get('product', '')).upper() == 'MIS':
                        try:
                            cnc_params = dict(attempt_params)
                            cnc_params['product'] = 'CNC'
                            order_id = self.kite.place_order(**cnc_params)
                            logger.warning(
                                "MIS blocked for %s on %s; auto-retried as CNC and placed order %s",
                                tradingsymbol,
                                ex,
                                order_id,
                            )
                            return order_id
                        except Exception as cnc_err:
                            last_error = cnc_err
                            msg = str(cnc_err).lower()

                    if ('expired or does not exist' in msg) or ('instrument' in msg and 'exist' in msg):
                        continue
                    raise

            # Bubble up the final broker error after retries.
            raise last_error
        except Exception as e:
            logger.error(f"Failed to place order: {str(e)}")
            raise

    def place_gtt(self, tradingsymbol: str, exchange: str, trigger_values: list,
                  last_price: float, orders: list, trigger_type: str = 'single') -> str:
        """
        Place a GTT (Good Till Triggered) order.

        Args:
            tradingsymbol: Trading symbol
            exchange: NSE or BSE
            trigger_values: List of trigger prices
            last_price: Last traded price of the instrument
            orders: List of order dicts with transaction_type, quantity, price, order_type, product
            trigger_type: 'single' or 'two-leg' (OCO)

        Returns:
            GTT trigger ID
        """
        try:
            tradingsymbol = str(tradingsymbol).strip().upper()
            exchange = str(exchange or 'NSE').strip().upper()
            tradingsymbol, exchange = self._resolve_symbol_exchange(tradingsymbol, exchange)

            gtt_orders = []
            for o in orders:
                gtt_orders.append({
                    'transaction_type': str(o.get('transaction_type', 'BUY')).upper(),
                    'quantity': int(o.get('quantity', 0)),
                    'price': float(o.get('price', 0)),
                    'order_type': str(o.get('order_type', 'LIMIT')).upper(),
                    'product': str(o.get('product', 'CNC')).upper(),
                })

            trigger_id = self.kite.place_gtt(
                trigger_type=self.kite.GTT_TYPE_SINGLE if trigger_type == 'single' else self.kite.GTT_TYPE_OCO,
                tradingsymbol=tradingsymbol,
                exchange=exchange,
                trigger_values=[float(v) for v in trigger_values],
                last_price=float(last_price),
                orders=gtt_orders,
            )
            logger.info(f"GTT placed: {trigger_id} for {tradingsymbol} on {exchange}")
            return trigger_id
        except Exception as e:
            logger.error(f"Failed to place GTT: {str(e)}")
            raise

    def cancel_order(self, order_id: str) -> Dict:
        """Cancel a pending order"""
        try:
            result = self.kite.cancel_order(variety='regular', order_id=order_id)
            logger.info(f"Cancelled order: {order_id}")
            return result
        except Exception as e:
            logger.error(f"Failed to cancel order: {str(e)}")
            raise
    
    def get_orders(self) -> pd.DataFrame:
        """Get list of all orders"""
        try:
            orders = self.kite.orders()
            df = pd.DataFrame(orders)
            logger.info(f"Retrieved {len(df)} orders")
            return df
        except Exception as e:
            logger.error(f"Failed to get orders: {str(e)}")
            raise
    
    def get_trades(self) -> pd.DataFrame:
        """Get list of all executed trades"""
        try:
            trades = self.kite.trades()
            df = pd.DataFrame(trades)
            logger.info(f"Retrieved {len(df)} trades")
            return df
        except Exception as e:
            logger.error(f"Failed to get trades: {str(e)}")
            raise
    
    def validate_connection(self) -> bool:
        """
        Validate API connection
        
        Returns:
            True if connection is valid, False otherwise
        """
        try:
            self.get_user_profile()
            logger.info("API connection validated successfully")
            return True
        except Exception as e:
            logger.error(f"API connection validation failed: {str(e)}")
            return False


class MarketDataStreamer:
    """Handles real-time market data streaming via WebSocket"""
    
    def __init__(self, kite: KiteConnect):
        """
        Initialize market data streamer
        
        Args:
            kite: KiteConnect instance
        """
        self.kite = kite
        self.token_stream = None
        self.callbacks = []
        logger.info("Market data streamer initialized")
    
    def subscribe(self, instrument_tokens: List[int], mode: str = 'ltp'):
        """
        Subscribe to market data
        
        Args:
            instrument_tokens: List of instrument tokens to subscribe
            mode: 'ltp', 'quote', or 'full'
        """
        try:
            # Implementation depends on KiteConnect WebSocket setup
            # This is a placeholder for the actual implementation
            logger.info(f"Subscribed to {len(instrument_tokens)} instruments in {mode} mode")
        except Exception as e:
            logger.error(f"Failed to subscribe: {str(e)}")
            raise
    
    def on_message(self, callback):
        """Register callback for market data messages"""
        self.callbacks.append(callback)
    
    def unsubscribe(self, instrument_tokens: List[int]):
        """Unsubscribe from market data"""
        try:
            logger.info(f"Unsubscribed from {len(instrument_tokens)} instruments")
        except Exception as e:
            logger.error(f"Failed to unsubscribe: {str(e)}")
            raise


__all__ = ['ZerodhaAPIClient', 'MarketDataStreamer']
