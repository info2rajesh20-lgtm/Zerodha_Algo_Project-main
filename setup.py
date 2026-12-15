"""
Setup script for Zerodha Trading Agent
Run: python setup.py develop
"""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="zerodha-algo-trader",
    version="1.0.0",
    author="Your Name",
    description="AI-powered trading agent for Zerodha",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/zerodha-algo-project",
    packages=find_packages(),
    classifiers=[
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Development Status :: 3 - Alpha",
        "Environment :: Web Environment",
        "Framework :: Flask",
        "Intended Audience :: Financial and Insurance Industry",
        "Topic :: Office/Business :: Financial :: Investment",
    ],
    python_requires=">=3.10",
    install_requires=[
        "kiteconnect>=4.2.0",
        "flask>=3.0.0",
        "pandas>=2.0.0",
        "numpy>=1.24.0",
        "sqlalchemy>=2.0.0",
        "pandas-ta>=0.3.14",
        "python-dotenv>=1.0.0",
        "requests>=2.31.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.4.0",
            "pytest-cov>=4.1.0",
            "black>=23.10.0",
            "flake8>=6.1.0",
            "pylint>=3.0.0",
        ],
        "prod": [
            "psycopg2-binary>=2.9.0",
            "gunicorn>=21.2.0",
            "redis>=5.0.0",
            "celery>=5.3.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "zerodha-agent=main:run_development_server",
        ],
    },
)
