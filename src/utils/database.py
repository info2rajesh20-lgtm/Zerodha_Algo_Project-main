"""
Database setup and models for Zerodha Trading Agent
"""

import logging
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean, Text, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship

logger = logging.getLogger(__name__)

Base = declarative_base()


class User(Base):
    """Application user model for login/registration"""
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=True, index=True)
    phone = Column(String(20), unique=True, nullable=True, index=True)
    otp_hash = Column(String(128), nullable=True)
    otp_expires = Column(DateTime, nullable=True)
    broker = Column(String(50), nullable=True)
    broker_user_id = Column(String(100), nullable=True)
    is_broker_linked = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<User {self.email or self.phone}>"


class Stock(Base):
    """Stock information model"""
    __tablename__ = 'stocks'
    
    id = Column(Integer, primary_key=True)
    symbol = Column(String(50), unique=True, nullable=False, index=True)
    trading_symbol = Column(String(50), nullable=True)
    instrument_token = Column(Integer, nullable=True)
    name = Column(String(255), nullable=True)
    sector = Column(String(100), nullable=True)
    industry = Column(String(100), nullable=True)
    market_cap = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    candles = relationship('Candle', back_populates='stock', cascade='all, delete-orphan')
    signals = relationship('Signal', back_populates='stock', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f"<Stock {self.symbol}>"


class Candle(Base):
    """OHLC candlestick data model"""
    __tablename__ = 'candles'
    
    id = Column(Integer, primary_key=True)
    stock_id = Column(Integer, ForeignKey('stocks.id'), nullable=False, index=True)
    open_price = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close_price = Column(Float, nullable=False)
    volume = Column(Integer, nullable=False)
    timestamp = Column(DateTime, nullable=False, index=True)
    interval = Column(String(20), default='day')  # day, 5minute, hour, etc.
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    stock = relationship('Stock', back_populates='candles')
    
    def __repr__(self):
        return f"<Candle {self.stock_id} {self.timestamp}>"


class Signal(Base):
    """Trading signal model"""
    __tablename__ = 'signals'
    
    id = Column(Integer, primary_key=True)
    stock_id = Column(Integer, ForeignKey('stocks.id'), nullable=False, index=True)
    signal_type = Column(String(20), nullable=False)  # BUY, SELL, HOLD
    confidence = Column(Float, nullable=False)  # 0-100
    entry_price = Column(Float, nullable=False)
    target_price = Column(Float, nullable=True)
    stop_loss = Column(Float, nullable=True)
    reason = Column(Text, nullable=True)
    technical_indicators = Column(Text, nullable=True)  # JSON string
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    triggered = Column(Boolean, default=False)
    triggered_at = Column(DateTime, nullable=True)
    
    # Relationships
    stock = relationship('Stock', back_populates='signals')
    
    def __repr__(self):
        return f"<Signal {self.signal_type} {self.stock.symbol if self.stock else 'N/A'}>"


class Trade(Base):
    """Executed trade record model"""
    __tablename__ = 'trades'
    
    id = Column(Integer, primary_key=True)
    stock_id = Column(Integer, ForeignKey('stocks.id'), nullable=True)
    stock_symbol = Column(String(50), nullable=False, index=True)
    order_id = Column(String(100), unique=True, nullable=False)
    trade_type = Column(String(10), nullable=False)  # BUY, SELL
    quantity = Column(Integer, nullable=False)
    entry_price = Column(Float, nullable=False)
    exit_price = Column(Float, nullable=True)
    stop_loss = Column(Float, nullable=True)
    target_price = Column(Float, nullable=True)
    status = Column(String(20), nullable=False)  # PENDING, EXECUTED, CANCELLED, CLOSED
    entry_time = Column(DateTime, nullable=False)
    exit_time = Column(DateTime, nullable=True)
    profit_loss = Column(Float, nullable=True)
    profit_loss_percent = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<Trade {self.stock_symbol} {self.trade_type}>"


class PortfolioSnapshot(Base):
    """Portfolio snapshot for historical tracking"""
    __tablename__ = 'portfolio_snapshots'
    
    id = Column(Integer, primary_key=True)
    total_value = Column(Float, nullable=False)
    cash_available = Column(Float, nullable=False)
    invested_value = Column(Float, nullable=False)
    total_pnl = Column(Float, nullable=False)
    total_pnl_percent = Column(Float, nullable=False)
    holdings_count = Column(Integer, nullable=False)
    top_holding = Column(String(50), nullable=True)
    top_holding_percent = Column(Float, nullable=True)
    sector_concentration = Column(Text, nullable=True)  # JSON
    snapshot_time = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f"<PortfolioSnapshot {self.snapshot_time}>"


class Recommendation(Base):
    """AI-generated recommendation model"""
    __tablename__ = 'recommendations'
    
    id = Column(Integer, primary_key=True)
    stock_id = Column(Integer, ForeignKey('stocks.id'), nullable=True)
    stock_symbol = Column(String(50), nullable=False, index=True)
    recommendation_type = Column(String(20), nullable=False)  # BUY, SELL, HOLD, REBALANCE
    confidence_score = Column(Float, nullable=False)  # 0-100
    current_price = Column(Float, nullable=False)
    suggested_price = Column(Float, nullable=False)
    rationale = Column(Text, nullable=False)
    risk_level = Column(String(20), nullable=False)  # LOW, MEDIUM, HIGH
    time_horizon = Column(String(50), nullable=True)  # SHORT_TERM, MEDIUM_TERM, LONG_TERM
    status = Column(String(20), default='ACTIVE')  # ACTIVE, EXECUTED, REJECTED, EXPIRED
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    executed_at = Column(DateTime, nullable=True)
    expired_at = Column(DateTime, nullable=True)
    
    def __repr__(self):
        return f"<Recommendation {self.recommendation_type} {self.stock_symbol}>"


class DatabaseManager:
    """Manages database connections and operations"""
    
    def __init__(self, database_url: str):
        """
        Initialize database manager
        
        Args:
            database_url: SQLAlchemy database URL
        """
        self.engine = create_engine(database_url, echo=False)
        self.Session = sessionmaker(bind=self.engine)
        logger.info(f"Database configured: {database_url}")
    
    def init_db(self):
        """Create all database tables"""
        try:
            Base.metadata.create_all(self.engine)
            logger.info("Database tables created successfully")
        except Exception as e:
            logger.error(f"Failed to create database tables: {str(e)}")
            raise
    
    def get_session(self):
        """Get a new database session"""
        return self.Session()
    
    def add_stock(self, symbol: str, name: str = None, trading_symbol: str = None,
                  instrument_token: int = None, sector: str = None):
        """Add a new stock to the database"""
        session = self.get_session()
        try:
            stock = Stock(
                symbol=symbol,
                name=name,
                trading_symbol=trading_symbol,
                instrument_token=instrument_token,
                sector=sector
            )
            session.add(stock)
            session.commit()
            logger.info(f"Added stock: {symbol}")
            return stock
        except Exception as e:
            session.rollback()
            logger.error(f"Failed to add stock: {str(e)}")
            raise
        finally:
            session.close()
    
    def get_stock(self, symbol: str):
        """Get stock by symbol"""
        session = self.get_session()
        try:
            stock = session.query(Stock).filter_by(symbol=symbol).first()
            return stock
        except Exception as e:
            logger.error(f"Failed to get stock: {str(e)}")
            raise
        finally:
            session.close()
    
    def close(self):
        """Close database connection"""
        self.engine.dispose()


__all__ = [
    'Base',
    'User',
    'Stock',
    'Candle',
    'Signal',
    'Trade',
    'PortfolioSnapshot',
    'Recommendation',
    'DatabaseManager'
]
