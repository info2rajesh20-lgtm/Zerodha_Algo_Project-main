# Zerodha Trading Bot - Deployment Guide

## 📋 Table of Contents
1. [Local Development Setup](#local-development)
2. [Docker Deployment](#docker-deployment)
3. [Cloud Platforms (Heroku, Render, Railway)](#cloud-platforms)
4. [VPS Deployment (Ubuntu/Debian with Nginx)](#vps-deployment)
5. [HTTPS & SSL Setup](#https--ssl-setup)
6. [Remote Tunneling (Ngrok, Cloudflare)](#remote-tunneling)
7. [Production Configuration](#production-configuration)
8. [Monitoring & Logging](#monitoring--logging)

---

## Local Development

### Prerequisites
- Python 3.11+
- pip or poetry
- Virtual environment (venv, conda, or pipenv)

### Quick Start
```bash
# Clone repository
git clone https://github.com/yourusername/zerodha-trading-bot.git
cd zerodha-trading-bot

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Setup environment variables
cp .env.example .env
# Edit .env with your Zerodha API credentials

# Run development server
python main.py
# Access at http://127.0.0.1:5000
```

---

## Docker Deployment

### Build and Run Locally

```bash
# Build Docker image
docker build -t zerodha-trading-bot:latest .

# Run container
docker run -d \
  --name zerodha-bot \
  -p 5000:5000 \
  --env-file .env \