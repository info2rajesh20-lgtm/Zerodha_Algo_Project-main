#!/bin/bash
# Zerodha Trading Agent Setup Script for Linux/Mac

echo ""
echo "========================================"
echo "Zerodha Algorithm Trading Agent Setup"
echo "========================================"
echo ""

# Check if Python is available
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 is not installed"
    echo "Please install Python 3.10+ first"
    exit 1
fi

echo "[1/5] Creating virtual environment..."
python3 -m venv venv
if [ $? -ne 0 ]; then
    echo "ERROR: Failed to create virtual environment"
    exit 1
fi

echo "[2/5] Activating virtual environment..."
source venv/bin/activate

echo "[3/5] Installing dependencies..."
pip install --upgrade pip
pip install -r requirements.txt
if [ $? -ne 0 ]; then
    echo "ERROR: Failed to install dependencies"
    exit 1
fi

echo "[4/5] Setting up environment configuration..."
if [ ! -f .env ]; then
    cp .env.example .env
    echo "Created .env file - Please update with your Zerodha API credentials"
fi

echo "[5/5] Initializing database..."
python -c "from src.utils.database import DatabaseManager; from config import config; db = DatabaseManager(config.SQLALCHEMY_DATABASE_URI); db.init_db(); print('Database initialized successfully')"
if [ $? -ne 0 ]; then
    echo "ERROR: Failed to initialize database"
    exit 1
fi

echo ""
echo "========================================"
echo "Setup Complete!"
echo "========================================"
echo ""
echo "Next steps:"
echo "1. Edit .env file with your Zerodha API credentials"
echo "2. Run: python main.py"
echo "3. Access dashboard at: http://localhost:5000"
echo ""
echo "For more information, see README.md"
echo ""
