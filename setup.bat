@echo off
REM Zerodha Trading Agent Setup Script for Windows

echo.
echo ========================================
echo Zerodha Algorithm Trading Agent Setup
echo ========================================
echo.

REM Check if Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.10+ from https://www.python.org/
    pause
    exit /b 1
)

echo [1/5] Creating virtual environment...
python -m venv venv
if errorlevel 1 (
    echo ERROR: Failed to create virtual environment
    pause
    exit /b 1
)

echo [2/5] Activating virtual environment...
call venv\Scripts\activate.bat

echo [3/5] Installing dependencies...
pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Failed to install dependencies
    pause
    exit /b 1
)

echo [4/5] Setting up environment configuration...
if not exist .env (
    copy .env.example .env
    echo Created .env file - Please update with your Zerodha API credentials
)

echo [5/5] Initializing database...
python -c "from src.utils.database import DatabaseManager; from config import config; db = DatabaseManager(config.SQLALCHEMY_DATABASE_URI); db.init_db(); print('Database initialized successfully')"
if errorlevel 1 (
    echo ERROR: Failed to initialize database
    pause
    exit /b 1
)

echo.
echo ========================================
echo Setup Complete!
echo ========================================
echo.
echo Next steps:
echo 1. Edit .env file with your Zerodha API credentials
echo 2. Run: python main.py
echo 3. Access dashboard at: http://localhost:5000
echo.
echo For more information, see README.md
echo.
pause
