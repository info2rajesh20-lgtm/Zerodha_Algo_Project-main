# Moving Average Crossover Visualization
# Run this script after installing pandas, yfinance, matplotlib

import pandas as pd
import yfinance as yf
import matplotlib.pyplot as plt

# Step 1: Fetch historical data
symbol = "AAPL"   # Example: Apple stock
data = yf.download(symbol, period="1y", interval="1d")

# Step 2: Calculate indicators
data["SMA20"] = data["Close"].rolling(window=20).mean()
data["SMA50"] = data["Close"].rolling(window=50).mean()

# Step 3: Generate signals
data["Signal"] = 0
data.loc[data["SMA20"] > data["SMA50"], "Signal"] = 1   # Buy
data.loc[data["SMA20"] < data["SMA50"], "Signal"] = -1  # Sell

# Step 4: Plot visualization
plt.figure(figsize=(12,6))
plt.plot(data["Close"], label="Close Price", alpha=0.7)
plt.plot(data["SMA20"], label="SMA20", alpha=0.9)
plt.plot(data["SMA50"], label="SMA50", alpha=0.9)

# Highlight buy/sell signals
plt.scatter(data.index, data["Close"], 
            c=data["Signal"].map({1:"green",-1:"red",0:"gray"}), 
            label="Signals", alpha=0.6)

plt.title(f"{symbol} Algo Trading Visualization")
plt.xlabel("Date")
plt.ylabel("Price")
plt.legend()
plt.show()
