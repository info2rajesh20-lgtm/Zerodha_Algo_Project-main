"""
Dashboard frontend HTML
"""

html_template = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Zerodha Trading Agent - Dashboard</title>
    <link rel="stylesheet" href="{{ url_for('static', filename='css/style.css') }}">
    <script src="https://cdn.jsdelivr.net/npm/chart.js@3.9.1/dist/chart.min.js"></script>
</head>
<body>
    <div class="container">
        <!-- Header -->
        <header class="header">
            <div class="header-brand">
                <h1>📈 Zerodha Trading Agent</h1>
                <p class="subtitle">AI-Powered Stock Analysis & Recommendations</p>
            </div>
            <div class="header-status">
                <div id="auth-status" class="status-badge">Checking...</div>
                <div id="last-update" class="last-update">Last update: --:--</div>
            </div>
        </header>

        <!-- Main Dashboard -->
        <main class="dashboard">
            
            <!-- Portfolio Section -->
            <section class="section portfolio-section">
                <div class="section-header">
                    <h2>📊 Portfolio Snapshot</h2>
                    <button id="refresh-portfolio" class="btn btn-secondary">Refresh</button>
                </div>
                
                <div class="portfolio-grid">
                    <div class="metric-card">
                        <div class="metric-label">Total Value</div>
                        <div class="metric-value" id="portfolio-value">₹--</div>
                        <div class="metric-change" id="portfolio-change">--</div>
                    </div>
                    
                    <div class="metric-card">
                        <div class="metric-label">P&L Today</div>
                        <div class="metric-value" id="pnl-today">₹--</div>
                        <div class="metric-change" id="pnl-change">--</div>
                    </div>
                    
                    <div class="metric-card">
                        <div class="metric-label">Holdings</div>
                        <div class="metric-value" id="holdings-count">--</div>
                        <div class="metric-subtext">stocks</div>
                    </div>
                    
                    <div class="metric-card">
                        <div class="metric-label">Portfolio Risk</div>
                        <div class="metric-value" id="portfolio-risk">--</div>
                        <div class="risk-indicator" id="risk-bar">
                            <div class="risk-fill" style="width: 0%"></div>
                        </div>
                    </div>
                </div>
            </section>

            <!-- Recommendations Section -->
            <section class="section recommendations-section">
                <div class="section-header">
                    <h2>🎯 Top Recommendations</h2>
                    <button id="scan-button" class="btn btn-primary">Start Scan</button>
                </div>
                
                <div class="recommendations-grid">
                    <!-- Buy Recommendations -->
                    <div class="recommendations-panel">
                        <h3 class="panel-title buy-title">🟢 BUY Signals</h3>
                        <div id="buy-list" class="recommendations-list">
                            <div class="placeholder">No buy signals yet. Click "Start Scan" to analyze.</div>
                        </div>
                    </div>
                    
                    <!-- Sell Recommendations -->
                    <div class="recommendations-panel">
                        <h3 class="panel-title sell-title">🔴 SELL Signals</h3>
                        <div id="sell-list" class="recommendations-list">
                            <div class="placeholder">No sell signals yet. Click "Start Scan" to analyze.</div>
                        </div>
                    </div>
                </div>
            </section>

            <!-- Stock Details Section -->
            <section class="section stock-details-section">
                <div class="section-header">
                    <h2>📈 Stock Analysis</h2>
                    <input type="text" id="stock-search" class="search-input" placeholder="Enter stock symbol (e.g., RELIANCE)">
                </div>
                
                <div id="stock-analysis" class="stock-analysis">
                    <div class="placeholder">Enter a stock symbol to view detailed analysis</div>
                </div>
            </section>

            <!-- Technical Indicators -->
            <section class="section indicators-section">
                <div class="section-header">
                    <h2>📊 Technical Indicators</h2>
                </div>
                
                <div class="indicators-grid">
                    <div class="indicator-card">
                        <div class="indicator-name">RSI (14)</div>
                        <div class="indicator-value" id="indicator-rsi">--</div>
                        <div class="indicator-level">
                            <svg viewBox="0 0 100 20" class="level-bar">
                                <rect x="0" y="2" width="100" height="16" fill="#e0e0e0"/>
                                <text x="10" y="14" fill="#999" font-size="8">30</text>
                                <text x="85" y="14" fill="#999" font-size="8">70</text>
                                <circle id="rsi-pointer" cx="50" cy="10" r="3" fill="#2196F3"/>
                            </svg>
                        </div>
                    </div>
                    
                    <div class="indicator-card">
                        <div class="indicator-name">MACD</div>
                        <div class="indicator-value" id="indicator-macd">--</div>
                        <div class="indicator-signal" id="macd-signal">Signal: --</div>
                    </div>
                    
                    <div class="indicator-card">
                        <div class="indicator-name">Bollinger Bands</div>
                        <div class="indicator-value" id="indicator-bb">--</div>
                        <div class="indicator-signal" id="bb-signal">Position: --</div>
                    </div>
                    
                    <div class="indicator-card">
                        <div class="indicator-name">Stochastic</div>
                        <div class="indicator-value" id="indicator-stoch">--</div>
                        <div class="indicator-signal" id="stoch-signal">Signal: --</div>
                    </div>
                </div>
            </section>

            <!-- Alerts Section -->
            <section class="section alerts-section">
                <div class="section-header">
                    <h2>🔔 Alerts & Notifications</h2>
                </div>
                
                <div id="alerts-list" class="alerts-list">
                    <div class="placeholder">No active alerts</div>
                </div>
            </section>
        </main>

        <!-- Footer -->
        <footer class="footer">
            <p>&copy; 2026 Zerodha Trading Agent | Phase 2 Complete | <a href="#" id="docs-link">Documentation</a></p>
        </footer>
    </div>

    <!-- Loading Spinner -->
    <div id="loading-spinner" class="spinner" style="display: none;">
        <div class="spinner-content">
            <div class="spinner-ring"></div>
            <p>Loading...</p>
        </div>
    </div>

    <!-- Toast Notifications -->
    <div id="toast-container" class="toast-container"></div>

    <script src="{{ url_for('static', filename='js/dashboard.js') }}"></script>
</body>
</html>
'''


def create_dashboard_template():
    """Create the dashboard HTML template"""
    with open('templates/dashboard.html', 'w') as f:
        f.write(html_template)


__all__ = ['html_template', 'create_dashboard_template']
