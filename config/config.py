"""
Configuration management for Zerodha Trading Agent
"""

import os
from datetime import time
from dotenv import load_dotenv

# Production secrets are provided by the service environment.
if os.getenv('FLASK_ENV') != 'production':
    load_dotenv()


class Config:
    """Base configuration"""
    
    # Zerodha API Configuration
    ZERODHA_API_KEY = os.getenv('ZERODHA_API_KEY', '')
    ZERODHA_API_SECRET = os.getenv('ZERODHA_API_SECRET', '')
    ZERODHA_ACCESS_TOKEN = os.getenv('ZERODHA_ACCESS_TOKEN', '')
    
    # Database Configuration
    DB_TYPE = os.getenv('DB_TYPE', 'sqlite')
    SQLITE_DB_PATH = os.getenv('SQLITE_DB_PATH', 'data/trading.db')
    
    if DB_TYPE == 'postgresql':
        DB_HOST = os.getenv('DB_HOST', 'localhost')
        DB_PORT = os.getenv('DB_PORT', '5432')
        DB_NAME = os.getenv('DB_NAME', 'zerodha_trading')
        DB_USER = os.getenv('DB_USER', 'admin')
        DB_PASSWORD = os.getenv('DB_PASSWORD', '')
        SQLALCHEMY_DATABASE_URI = f'postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}'
    else:
        SQLALCHEMY_DATABASE_URI = f'sqlite:///{SQLITE_DB_PATH}'
    
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Redis Cache Configuration
    REDIS_HOST = os.getenv('REDIS_HOST', 'localhost')
    REDIS_PORT = os.getenv('REDIS_PORT', '6379')
    REDIS_DB = os.getenv('REDIS_DB', '0')
    REDIS_PASSWORD = os.getenv('REDIS_PASSWORD', None)
    
    # Flask Configuration
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
    JSON_SORT_KEYS = False
    
    # Application Configuration
    APP_PORT = int(os.getenv('APP_PORT', '5000'))
    APP_HOST = os.getenv('APP_HOST', '0.0.0.0')
    
    # Scanning Configuration
    SCANNER_INTERVAL = int(os.getenv('SCANNER_INTERVAL', '60'))  # seconds
    SCANNER_ENABLED = os.getenv('SCANNER_ENABLED', 'True').lower() == 'true'
    MAX_STOCKS_TO_SCAN = int(os.getenv('MAX_STOCKS_TO_SCAN', '500'))
    
    # Technical Analysis Parameters
    RSI_PERIOD = int(os.getenv('RSI_PERIOD', '14'))
    MACD_FAST = int(os.getenv('MACD_FAST', '12'))
    MACD_SLOW = int(os.getenv('MACD_SLOW', '26'))
    MACD_SIGNAL = int(os.getenv('MACD_SIGNAL', '9'))
    BB_PERIOD = int(os.getenv('BB_PERIOD', '20'))
    BB_STD = float(os.getenv('BB_STD', '2.0'))
    
    # Portfolio Settings
    MAX_POSITION_SIZE = float(os.getenv('MAX_POSITION_SIZE', '5'))  # % of portfolio
    MAX_SECTOR_CONCENTRATION = float(os.getenv('MAX_SECTOR_CONCENTRATION', '20'))  # %
    STOP_LOSS_PERCENT = float(os.getenv('STOP_LOSS_PERCENT', '2'))
    TARGET_PROFIT_PERCENT = float(os.getenv('TARGET_PROFIT_PERCENT', '5'))
    
    # Logging
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
    LOG_FILE = os.getenv('LOG_FILE', 'logs/trading_agent.log')
    
    # Notifications
    ENABLE_SMS_ALERTS = os.getenv('ENABLE_SMS_ALERTS', 'False').lower() == 'true'
    ENABLE_EMAIL_ALERTS = os.getenv('ENABLE_EMAIL_ALERTS', 'False').lower() == 'true'
    ALERT_EMAIL = os.getenv('ALERT_EMAIL', '')
    
    # Market Configuration
    MARKET_TIMEZONE = os.getenv('MARKET_TIMEZONE', 'Asia/Kolkata')
    MARKET_OPEN = time(9, 15)
    MARKET_CLOSE = time(15, 30)
    
    # API Rate Limiting
    API_RATE_LIMIT = int(os.getenv('API_RATE_LIMIT', '100'))  # requests per minute


class DevelopmentConfig(Config):
    """Development configuration"""
    DEBUG = True
    TESTING = False
    SQLALCHEMY_ECHO = True


class ProductionConfig(Config):
    """Production configuration"""
    DEBUG = False
    TESTING = False
    SQLALCHEMY_ECHO = False


class TestingConfig(Config):
    """Testing configuration"""
    DEBUG = True
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    REDIS_DB = '1'  # Use separate Redis DB for tests


def get_config():
    """Get configuration based on environment"""
    env = os.getenv('FLASK_ENV', 'development')
    
    if env == 'production':
        return ProductionConfig()
    elif env == 'testing':
        return TestingConfig()
    else:
        return DevelopmentConfig()


# Export main config instance
config = get_config()
