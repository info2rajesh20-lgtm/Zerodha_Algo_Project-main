"""Configuration module"""
from .config import Config, DevelopmentConfig, ProductionConfig, TestingConfig, get_config, config

__all__ = ['Config', 'DevelopmentConfig', 'ProductionConfig', 'TestingConfig', 'get_config', 'config']
