// Zerodha Trading Agent Dashboard JavaScript

// Socket.IO configuration
// Force long-polling on Windows/Waitress deployments to avoid websocket upgrade errors.
const socket = io({
    reconnection: true,
    reconnectionDelay: 1000,
    reconnectionDelayMax: 5000,
    reconnectionAttempts: 5,
    transports: ['polling'],
    upgrade: false
});

class DashboardAPI {
    constructor() {
        this.baseUrl = '/dashboard/api';
        this.lastUpdate = null;
        this._cache = new Map();
    }

    async fetchJSON(url, ttlMs = 0) {
        const now = Date.now();
        const cached = this._cache.get(url);
        if (ttlMs > 0 && cached && (now - cached.ts) < ttlMs) {
            return cached.data;
        }
        const response = await fetch(url);
        const data = await response.json();
        if (ttlMs > 0) {
            this._cache.set(url, { ts: now, data });
        }
        return data;
    }

    async fetchPortfolioSummary() {
        return this.fetchJSON('/api/zerodha/portfolio-summary', 5000);
    }

    async fetchDashboardBatch() {
        return this.fetchJSON('/api/zerodha/dashboard-batch', 5000);
    }

    async fetchPortfolio() {
        const response = await fetch(`${this.baseUrl}/portfolio`);
        return response.json();
    }

    async fetchPortfolioSnapshot() {
        const response = await fetch(`${this.baseUrl}/portfolio/snapshot`);
        return response.json();
    }

    async triggerScan(limit = 100) {
        const response = await fetch(`${this.baseUrl}/scan`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ limit })
        });
        return response.json();
    }

    async getScanResults() {
        const response = await fetch(`${this.baseUrl}/scan/results`);
        return response.json();
    }

    async getRecommendations(type = 'all', confidence = 70) {
        const response = await fetch(`${this.baseUrl}/recommendations?type=${type}&confidence=${confidence}`);
        return response.json();
    }

    async analyzeStock(symbol) {
        const response = await fetch(`${this.baseUrl}/stock/${symbol}`);
        return response.json();
    }

    async getIndicators(symbol) {
        const response = await fetch(`${this.baseUrl}/indicators/${symbol}`);
        return response.json();
    }

    async getAuthStatus() {
        const response = await fetch(`${this.baseUrl}/auth/status`);
        return response.json();
    }

    async getSettings() {
        const response = await fetch(`${this.baseUrl}/settings`);
        return response.json();
    }

    async getAlerts() {
        const response = await fetch(`${this.baseUrl}/alerts`);
        return response.json();
    }

    async getHoldings() {
        const response = await fetch('/api/zerodha/holdings-detailed');
        return response.json();
    }

    async getPositions() {
        const response = await fetch('/api/zerodha/positions');
        return response.json();
    }

    async getOrders() {
        return this.fetchJSON('/api/zerodha/orders', 5000);
    }

    async getProfile() {
        const response = await fetch('/api/zerodha/profile');
        return response.json();
    }

    async getMargins() {
        const response = await fetch('/api/zerodha/margins');
        return response.json();
    }

    async getQuote(instruments) {
        const response = await fetch(`/api/zerodha/quote/${instruments}`);
        return response.json();
    }

    async getStockDetail(symbol) {
        const response = await fetch(`/api/zerodha/stock-detail/${symbol}`);
        return response.json();
    }

    async getWatchlists() {
        const response = await fetch('/api/watchlist');
        return response.json();
    }
}

class Dashboard {
    constructor() {
        this.api = new DashboardAPI();
        this.useWebSocket = true;
        this.updateInterval = 30000; // 30 seconds
        this.isAuthenticated = false;
        this.loginUrl = null;
        this._sectorChart = null;
        this._tvLoaded = false;
        this._stateSig = { summary: '', orders: '' };
        this._sessionKey = 'dashboard:last-payload:v1';
        this._tableData = {
            holdings: [],
            recommendations: [],
            positions: [],
            orders: [],
            'sector-analysis': [],
            'stock-suggestions': [],
        };
        this._sortState = {
            holdings: { key: null, dir: null },
            recommendations: { key: null, dir: null },
            positions: { key: null, dir: null },
            orders: { key: null, dir: null },
            'sector-analysis': { key: null, dir: null },
            'stock-suggestions': { key: null, dir: null },
        };
        this._largeSortThreshold = 300;
        this.init();
    }

    async init() {
        this.setupEventListeners();
        this.setupMetricCardLinks();
        this.setupSortableHeaders();
        this.setupWebSocket();
        
        // Check for auth callback
        const urlParams = new URLSearchParams(window.location.search);
        if (urlParams.get('auth') === 'success') {
            this.showToast('Login successful! Loading your portfolio...', 'success');
            // Clean URL
            window.history.replaceState({}, document.title, '/');
        }
        
        await this.updateAuthStatus();
        
        if (this.isAuthenticated) {
            this.hydrateFromSessionCache();
            await this.loadAllData();
            this.prefetchCriticalData();
            // Auto-refresh
            setInterval(() => this.loadAllData(), this.updateInterval);
        }
    }

    setupSortableHeaders() {
        const headers = document.querySelectorAll('th.sortable-th[data-sort-table][data-sort-key]');
        headers.forEach((th) => {
            if (th.dataset.sortPrepared !== '1') {
                const labelText = (th.textContent || '').trim();
                th.textContent = '';

                const wrap = document.createElement('span');
                wrap.className = 'sort-header';

                const label = document.createElement('span');
                label.className = 'sort-label';
                label.textContent = labelText;

                const icons = document.createElement('span');
                icons.className = 'sort-icons';

                const asc = document.createElement('span');
                asc.className = 'sort-icon sort-icon-asc';
                asc.textContent = '▲';
                asc.setAttribute('title', 'Sort ascending');

                const desc = document.createElement('span');
                desc.className = 'sort-icon sort-icon-desc';
                desc.textContent = '▼';
                desc.setAttribute('title', 'Sort descending');

                icons.appendChild(asc);
                icons.appendChild(desc);
                wrap.appendChild(label);
                wrap.appendChild(icons);
                th.appendChild(wrap);
                th.dataset.sortPrepared = '1';
            }

            if (th.dataset.sortBound === '1') return;
            th.dataset.sortBound = '1';

            const applySort = async (dir) => {
                const table = th.dataset.sortTable;
                const key = th.dataset.sortKey;
                if (!table || !key) return;
                this._sortState[table] = { key, dir };
                await this.reSortAndRender(table);
                this.updateSortHeaderIndicators();
            };

            const ascIcon = th.querySelector('.sort-icon-asc');
            const descIcon = th.querySelector('.sort-icon-desc');

            if (ascIcon) {
                ascIcon.addEventListener('click', async (e) => {
                    e.stopPropagation();
                    await applySort('asc');
                });
            }

            if (descIcon) {
                descIcon.addEventListener('click', async (e) => {
                    e.stopPropagation();
                    await applySort('desc');
                });
            }

            th.addEventListener('click', async () => {
                const table = th.dataset.sortTable;
                const key = th.dataset.sortKey;
                if (!table || !key) return;
                const cur = this._sortState[table] || { key: null, dir: null };
                const dir = (cur.key === key && cur.dir === 'asc') ? 'desc' : 'asc';
                await applySort(dir);
            });
        });
        this.updateSortHeaderIndicators();
    }

    updateSortHeaderIndicators() {
        const headers = document.querySelectorAll('th.sortable-th[data-sort-table][data-sort-key]');
        headers.forEach((th) => {
            const table = th.dataset.sortTable;
            const key = th.dataset.sortKey;
            const sort = this._sortState[table] || {};
            const ascIcon = th.querySelector('.sort-icon-asc');
            const descIcon = th.querySelector('.sort-icon-desc');
            if (!ascIcon || !descIcon) return;

            ascIcon.classList.toggle('active', sort.key === key && sort.dir === 'asc');
            descIcon.classList.toggle('active', sort.key === key && sort.dir === 'desc');
        });
    }

    normalizeSortValue(v) {
        if (v === null || v === undefined) return '';
        if (typeof v === 'number') return Number.isFinite(v) ? v : -Infinity;
        const s = String(v).trim();
        const n = Number(s.replace(/[,₹%]/g, ''));
        if (!Number.isNaN(n) && /[-+]?\d/.test(s)) return n;
        return s.toUpperCase();
    }

    _sectorFromSymbol(symbol = '') {
        const map = {
            HDFCBANK: 'Banking', SBIN: 'Banking', ICICIBANK: 'Banking', KOTAKBANK: 'Banking', AXISBANK: 'Banking',
            INFY: 'IT', TCS: 'IT', WIPRO: 'IT', HCLTECH: 'IT', TECHM: 'IT',
            ITC: 'FMCG', HINDUNILVR: 'FMCG', NESTLEIND: 'FMCG', TATACONSUM: 'FMCG', MARICO: 'FMCG',
            SUNPHARMA: 'Pharma', AUROPHARMA: 'Pharma', DRREDDY: 'Pharma', CIPLA: 'Pharma',
            HAL: 'Defence', BEL: 'Defence', BDL: 'Defence',
            TATASTEEL: 'Metals', HINDALCO: 'Metals', JSWSTEEL: 'Metals',
            NTPC: 'Utilities', TATAPOWER: 'Utilities', POWERGRID: 'Utilities',
            SBILIFE: 'Insurance', HDFCLIFE: 'Insurance', ICICIPRULI: 'Insurance',
            TITAN: 'Consumer Durables', ASIANPAINT: 'Consumer Durables',
        };
        return map[String(symbol || '').toUpperCase()] || 'Other';
    }

    updateOverallPerformance(data) {
        const holdings = data.holdings || [];
        const pnlPct = Number(data.total_pnl_pct || 0);

        const sectorTotals = {};
        let totalValue = 0;
        holdings.forEach((h) => {
            const val = Number(h.current_value || 0);
            if (!Number.isFinite(val) || val <= 0) return;
            totalValue += val;
            const sec = this._sectorFromSymbol(h.symbol || h.stock_code || h.stock_name || '');
            sectorTotals[sec] = (sectorTotals[sec] || 0) + val;
        });

        const sectorValues = Object.values(sectorTotals);
        const sectorCount = sectorValues.length;
        const maxWeight = totalValue > 0 && sectorValues.length ? Math.max(...sectorValues) / totalValue : 1;

        const pnlScore = Math.max(0, Math.min(100, (pnlPct + 10) * 5));
        const diversificationScore = Math.max(0, Math.min(100, (sectorCount * 10) + ((1 - maxWeight) * 40)));
        const overallScore = Math.max(0, Math.min(100, (0.7 * pnlScore) + (0.3 * diversificationScore)));

        let rating = 'Poor';
        let cls = 'poor';
        if (overallScore >= 75) {
            rating = 'Excellent';
            cls = 'excellent';
        } else if (overallScore >= 55) {
            rating = 'Good';
            cls = 'good';
        } else if (overallScore >= 35) {
            rating = 'Average';
            cls = 'average';
        }

        const card = document.querySelector('.performance-card');
        const label = document.getElementById('overall-performance-label');
        const score = document.getElementById('overall-performance-score');
        const bar = document.getElementById('overall-performance-bar');
        if (!card || !label || !score || !bar) return;

        card.classList.remove('excellent', 'good', 'average', 'poor');
        card.classList.add(cls);
        label.textContent = rating;
        score.textContent = `Score ${overallScore.toFixed(0)} • P&L ${pnlPct >= 0 ? '+' : ''}${pnlPct.toFixed(2)}%`;
        bar.style.width = `${overallScore.toFixed(0)}%`;
    }

    // ── Performance Deep Analysis ────────────────────────────────────
    _perfSectorChart = null;

    _SECTOR_MAP = {
        HDFCBANK: 'Banking', SBIN: 'Banking', ICICIBANK: 'Banking', KOTAKBANK: 'Banking', AXISBANK: 'Banking',
        BANDHANBNK: 'Banking', IDFCFIRSTB: 'Banking', PNB: 'Banking', CANARABANK: 'Banking', UNIONBANK: 'Banking',
        INFY: 'IT', TCS: 'IT', WIPRO: 'IT', HCLTECH: 'IT', TECHM: 'IT', LTIM: 'IT', MPHASIS: 'IT',
        PERSISTENT: 'IT', RAILTEL: 'IT', TATAELXSI: 'IT', COFORGE: 'IT', OFSS: 'IT',
        ITC: 'FMCG', HINDUNILVR: 'FMCG', NESTLEIND: 'FMCG', TATACONSUM: 'FMCG', MARICO: 'FMCG',
        DABUR: 'FMCG', BRITANNIA: 'FMCG', DMART: 'FMCG', COLPAL: 'FMCG', EMAMILTD: 'FMCG',
        SUNPHARMA: 'Pharma', AUROPHARMA: 'Pharma', DRREDDY: 'Pharma', CIPLA: 'Pharma',
        LUPIN: 'Pharma', DIVISLAB: 'Pharma', ALKEM: 'Pharma', TORNTPHARM: 'Pharma',
        HAL: 'Defence', BEL: 'Defence', BDL: 'Defence', COCHINSHIP: 'Defence', MIDHANI: 'Defence', GRSE: 'Defence',
        TATASTEEL: 'Metals', HINDALCO: 'Metals', JSWSTEEL: 'Metals', SAIL: 'Metals', NMDC: 'Metals', VEDL: 'Metals',
        NTPC: 'Energy', TATAPOWER: 'Energy', POWERGRID: 'Energy', ADANIPOWER: 'Energy', TORNTPOWER: 'Energy', SUZLON: 'Energy',
        LT: 'Infra', ADANIPORTS: 'Infra', IRFC: 'Infra', NBCC: 'Infra', RITES: 'Infra', RECLTD: 'Infra',
        SBILIFE: 'Insurance', HDFCLIFE: 'Insurance', ICICIPRULI: 'Insurance', LICI: 'Insurance',
        TITAN: 'Consumer', ASIANPAINT: 'Consumer', DIXON: 'Consumer', CROMPTON: 'Consumer',
        RELIANCE: 'Conglomerate', ADANIENT: 'Conglomerate', TATACHEM: 'Conglomerate',
        BAJFINANCE: 'Finance', BAJAJFINSV: 'Finance', CHOLAFIN: 'Finance', MUTHOOTFIN: 'Finance', M_MFIN: 'Finance',
        MARUTI: 'Auto', TATAMOTORS: 'Auto', EICHERMOT: 'Auto', HEROMOTOCO: 'Auto', BAJAJ_AUTO: 'Auto', ASHOKLEY: 'Auto',
        RANASUG: 'Agri', RNASUG: 'Agri', BALRAMCHIN: 'Agri',
    };

    _VOLATILE_SMALLCAPS = new Set([
        'SUZLON', 'RANASUG', 'RNASUG', 'RAILTEL', 'IRFC', 'JMFINANCIAL', 'PCBL', 'MANAPPURAM',
        'MFSL', 'PVRINOX', 'BALRAMCHIN', 'IFCI', 'RPOWER', 'YUKEN', 'TVTODAY',
    ]);

    _STRONG_ANCHORS = new Set([
        'RELIANCE', 'LT', 'TITAN', 'MARUTI', 'HDFCLIFE', 'DMART', 'BAJFINANCE', 'AXISBANK', 'ICICIBANK',
    ]);

    _DEFENSIVE = new Set([
        'ITC', 'NTPC', 'SUNPHARMA', 'HDFCBANK', 'HINDUNILVR', 'TCS', 'INFY', 'NESTLEIND', 'POWERGRID',
    ]);

    _cleanSym(raw) {
        return String(raw || '').toUpperCase().split(':').pop().replace(/[^A-Z0-9_]/g, '_').replace(/_+$/, '');
    }

    renderPerformanceSection(data) {
        const holdings = data.holdings || [];
        if (!holdings.length) return;

        const pnlPct = Number(data.total_pnl_pct || 0);

        // Build sector aggregates
        const sectorData = {};
        holdings.forEach((h) => {
            const sym = this._cleanSym(h.symbol || h.stock_code || h.stock_name || '');
            const sec = this._SECTOR_MAP[sym] || 'Other';
            const invested = Number(h.invested || 0);
            const current = Number(h.current_value || 0);
            const pnl = Number(h.pnl || 0);
            if (!sectorData[sec]) sectorData[sec] = { sector: sec, invested: 0, current: 0, pnl: 0 };
            sectorData[sec].invested += invested;
            sectorData[sec].current += current;
            sectorData[sec].pnl += pnl;
        });

        const totalCurrent = Object.values(sectorData).reduce((s, v) => s + v.current, 0) || 1;
        const sectorRows = Object.values(sectorData)
            .filter((s) => s.current > 0)
            .map((s) => ({
                ...s,
                pnl_pct: s.invested > 0 ? (s.pnl / s.invested) * 100 : 0,
                allocation: (s.current / totalCurrent) * 100,
            }));

        // Compute 4 scores
        const pnlScore = Math.max(0, Math.min(100, (pnlPct + 10) * 5));
        const sectorCount = sectorRows.length;
        const maxWeight = sectorRows.length ? Math.max(...sectorRows.map((s) => s.allocation)) : 100;
        const diversificationScore = Math.max(0, Math.min(100, sectorCount * 12 + (1 - maxWeight / 100) * 50));
        const sectorBalanceScore = Math.max(0, Math.min(100, 100 - maxWeight));

        let volatileValue = 0;
        let anchorValue = 0;
        let totalVal = 0;
        holdings.forEach((h) => {
            const sym = this._cleanSym(h.symbol || h.stock_code || '');
            const val = Number(h.current_value || 0);
            totalVal += val;
            if (this._VOLATILE_SMALLCAPS.has(sym)) volatileValue += val;
            if (this._STRONG_ANCHORS.has(sym) || this._DEFENSIVE.has(sym)) anchorValue += val;
        });
        const riskScore = Math.max(0, Math.min(100, 100 - (totalVal > 0 ? (volatileValue / totalVal) * 100 : 0)));

        // Render score bars
        this._setPerfScore('pnl', pnlScore);
        this._setPerfScore('diversification', diversificationScore);
        this._setPerfScore('sector', sectorBalanceScore);
        this._setPerfScore('risk', riskScore);

        // Sector table
        this._tableData['sector-analysis'] = sectorRows;
        this._renderSectorAnalysisTable(sectorRows);

        // Suggestions table
        const suggestionRows = holdings.map((h) => {
            const sym = this._cleanSym(h.symbol || h.stock_code || h.stock_name || '');
            const pct = Number(h.pnl_pct || 0);
            let category = 'Neutral';
            let action = 'Hold';
            if (this._VOLATILE_SMALLCAPS.has(sym)) {
                category = 'Volatile';
                action = pct < -5 ? 'Trim / Exit' : 'Review';
            } else if (this._STRONG_ANCHORS.has(sym)) {
                category = 'Core';
                action = 'Strengthen';
            } else if (this._DEFENSIVE.has(sym)) {
                category = 'Defensive';
                action = 'Reinforce';
            } else if (pct < -10) {
                category = 'Underperforming';
                action = 'Review / Cut';
            } else if (pct > 20) {
                category = 'Outperformer';
                action = 'Monitor / Book';
            }
            return {
                stock_name: h.stock_name || h.symbol || '',
                symbol: sym,
                sector: this._SECTOR_MAP[sym] || 'Other',
                category,
                pnl: Number(h.pnl || 0),
                pnl_pct: pct,
                current_value: Number(h.current_value || 0),
                action,
            };
        });
        this._tableData['stock-suggestions'] = suggestionRows;
        this._renderStockSuggestionsTable(suggestionRows);

        // Rebalancing panel
        this._renderRebalancePanel(holdings, sectorRows, { volatileValue, anchorValue, totalVal });

        // Chart
        this._renderPerfSectorChart(sectorRows);

        // Updated timestamp
        const ts = document.getElementById('perf-updated-at');
        if (ts) ts.textContent = 'Updated ' + new Date().toLocaleTimeString();
    }

    _setPerfScore(key, score) {
        const card = document.getElementById(`perf-score-${key}`);
        if (!card) return;
        const bar = card.querySelector('.perf-score-bar');
        const val = card.querySelector('.perf-score-value');
        const cls = score >= 75 ? 'excellent' : score >= 55 ? 'good' : score >= 35 ? 'average' : 'poor';
        card.className = `perf-score-card ${cls}`;
        if (bar) bar.style.width = `${score.toFixed(0)}%`;
        if (val) val.textContent = `${score.toFixed(0)} / 100`;
    }

    _renderSectorAnalysisTable(rows) {
        const tbody = document.getElementById('perf-sector-tbody');
        if (!tbody) return;
        const sorted = this.sortRows('sector-analysis', rows);
        if (!sorted.length) {
            tbody.innerHTML = '<tr><td colspan="6" class="placeholder">No holdings data</td></tr>';
            return;
        }
        tbody.innerHTML = sorted.map((s) => {
            const cls = s.pnl >= 0 ? 'positive' : 'negative';
            return `<tr>
                <td><strong>${s.sector}</strong></td>
                <td>${this.formatCurrency(s.invested)}</td>
                <td>${this.formatCurrency(s.current)}</td>
                <td class="${cls}">${this.formatCurrency(s.pnl)}</td>
                <td class="${cls}">${s.pnl_pct >= 0 ? '+' : ''}${s.pnl_pct.toFixed(2)}%</td>
                <td>${s.allocation.toFixed(1)}%</td>
            </tr>`;
        }).join('');
    }

    _renderStockSuggestionsTable(rows) {
        const tbody = document.getElementById('perf-suggestions-tbody');
        if (!tbody) return;
        const sorted = this.sortRows('stock-suggestions', rows);
        if (!sorted.length) {
            tbody.innerHTML = '<tr><td colspan="7" class="placeholder">No holdings data</td></tr>';
            return;
        }
        tbody.innerHTML = sorted.map((r) => {
            const pnlCls = r.pnl >= 0 ? 'positive' : 'negative';
            const actionCls = (r.action.includes('Trim') || r.action.includes('Exit') || r.action.includes('Cut'))
                ? 'negative' : (r.action === 'Strengthen' || r.action === 'Reinforce') ? 'positive' : '';
            const catMap = {
                Volatile: 'badge-volatile', Core: 'badge-core', Defensive: 'badge-defensive',
                Outperformer: 'badge-outperformer', Underperforming: 'badge-underperforming',
            };
            const catCls = catMap[r.category] || '';
            return `<tr>
                <td><strong>${r.stock_name}</strong></td>
                <td>${r.sector}</td>
                <td><span class="perf-badge ${catCls}">${r.category}</span></td>
                <td class="${pnlCls}">${this.formatCurrency(r.pnl)}</td>
                <td class="${pnlCls}">${r.pnl_pct >= 0 ? '+' : ''}${r.pnl_pct.toFixed(2)}%</td>
                <td>${this.formatCurrency(r.current_value)}</td>
                <td class="${actionCls}"><strong>${r.action}</strong></td>
            </tr>`;
        }).join('');
    }

    _renderRebalancePanel(holdings, sectorRows, { volatileValue, anchorValue, totalVal }) {
        const panel = document.getElementById('perf-rebalance-panel');
        const content = document.getElementById('perf-rebalance-content');
        if (!panel || !content) return;

        const volatilePct = totalVal > 0 ? (volatileValue / totalVal * 100).toFixed(1) : 0;
        const anchorPct = totalVal > 0 ? (anchorValue / totalVal * 100).toFixed(1) : 0;
        const maxSector = sectorRows.reduce((m, s) => (s.allocation > (m ? m.allocation : 0) ? s : m), null);
        const trimItems = holdings.filter((h) => {
            const sym = this._cleanSym(h.symbol || '');
            return this._VOLATILE_SMALLCAPS.has(sym) || Number(h.pnl_pct || 0) < -15;
        });

        const recs = [];
        if (Number(volatilePct) > 20) {
            recs.push({ cls: 'red', text: `⚠️ <strong>Reduce volatile exposure:</strong> ${volatilePct}% in small/volatile stocks. Trim positions gradually to below 15%.` });
        }
        if (maxSector && maxSector.allocation > 40) {
            recs.push({ cls: 'orange', text: `⚡ <strong>Sector concentration:</strong> ${maxSector.sector} at ${maxSector.allocation.toFixed(1)}%. Diversify into other sectors.` });
        }
        if (Number(anchorPct) < 30) {
            recs.push({ cls: 'blue', text: `🔵 <strong>Strengthen core anchors:</strong> Only ${anchorPct}% in quality anchors. Consider adding: Reliance, L&T, Titan, Maruti, HDFC Life, DMart.` });
        }
        recs.push({ cls: 'green', text: `🛡️ <strong>Defensive anchors:</strong> Maintain/build positions in ITC, NTPC, Sun Pharma, HDFC Bank for portfolio stability.` });
        if (trimItems.length) {
            const names = [...new Set(trimItems.map((h) => h.symbol || h.stock_name))].join(', ');
            recs.push({ cls: 'red', text: `✂️ <strong>Review these positions:</strong> ${names} — high volatility or significant drawdown (&gt;15%).` });
        }

        content.innerHTML = recs.map((r) => `<div class="rebal-item ${r.cls}">${r.text}</div>`).join('');
        panel.style.display = 'block';
    }

    _renderPerfSectorChart(sectorRows) {
        const canvas = document.getElementById('perf-sector-chart');
        if (!canvas || !window.Chart) return;

        const COLORS = [
            '#1565c0', '#00897b', '#6d4c41', '#8e24aa', '#f4511e',
            '#546e7a', '#2e7d32', '#0277bd', '#ad1457', '#f57f17',
            '#4e342e', '#37474f', '#558b2f',
        ];
        const labels = sectorRows.map((s) => s.sector);
        const values = sectorRows.map((s) => s.current);

        if (this._perfSectorChart) { this._perfSectorChart.destroy(); this._perfSectorChart = null; }
        if (!labels.length) return;

        this._perfSectorChart = new Chart(canvas, {
            type: 'doughnut',
            data: {
                labels,
                datasets: [{ data: values, backgroundColor: COLORS.slice(0, labels.length), borderWidth: 2, borderColor: '#fff' }],
            },
            options: {
                responsive: true,
                plugins: {
                    legend: { position: 'bottom', labels: { font: { size: 11 }, padding: 8, boxWidth: 12 } },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => {
                                const total = ctx.dataset.data.reduce((a, b) => a + b, 0) || 1;
                                return ` ${ctx.label}: ${(ctx.raw / total * 100).toFixed(1)}%`;
                            },
                        },
                    },
                },
            },
        });
    }

    sortRows(table, rows) {
        const sort = this._sortState[table] || {};
        const key = sort.key;
        const dirMul = sort.dir === 'desc' ? -1 : 1;
        if (!key) return [...(rows || [])];
        return [...(rows || [])].sort((a, b) => {
            const av = this.normalizeSortValue(a?.[key]);
            const bv = this.normalizeSortValue(b?.[key]);
            if (av < bv) return -1 * dirMul;
            if (av > bv) return 1 * dirMul;
            return 0;
        });
    }

    async fetchServerSortedIfLarge(table) {
        const sort = this._sortState[table] || {};
        const rows = this._tableData[table] || [];
        if (!sort.key || rows.length <= this._largeSortThreshold) return null;

        try {
            if (table === 'orders') {
                const resp = await fetch(`/api/zerodha/orders?sort_by=${encodeURIComponent(sort.key)}&sort_dir=${encodeURIComponent(sort.dir)}`);
                const json = await resp.json();
                if (json.status === 'success' && Array.isArray(json.data)) return json.data;
            }
            if (table === 'holdings' || table === 'positions') {
                const q = table === 'holdings'
                    ? `holdings_sort_by=${encodeURIComponent(sort.key)}&holdings_sort_dir=${encodeURIComponent(sort.dir)}`
                    : `positions_sort_by=${encodeURIComponent(sort.key)}&positions_sort_dir=${encodeURIComponent(sort.dir)}`;
                const resp = await fetch(`/api/zerodha/portfolio-summary?${q}`);
                const json = await resp.json();
                if (json.status === 'success' && json.data) {
                    return table === 'holdings' ? (json.data.holdings || []) : (json.data.positions || []);
                }
            }
            if (table === 'recommendations' && this._scannerData) {
                const budget = Number(this._scannerData.budget || 0);
                if (budget > 0) {
                    const resp = await fetch(`/api/zerodha/budget-scanner?budget=${budget}&sort_by=${encodeURIComponent(sort.key)}&sort_dir=${encodeURIComponent(sort.dir)}`);
                    const json = await resp.json();
                    if (json.status === 'success') {
                        this._scannerData = json;
                        return json.results || [];
                    }
                }
            }
        } catch (_) {}
        return null;
    }

    async reSortAndRender(table) {
        if (table === 'holdings') this.renderHoldingsTable(this._tableData.holdings || []);
        if (table === 'positions') this.renderPositionsTable(this._tableData.positions || []);
        if (table === 'orders') this.renderOrdersTable(this._tableData.orders || []);
        if (table === 'recommendations' && this._scannerData) this.renderScannerTable(this._scannerData);
        if (table === 'sector-analysis') this._renderSectorAnalysisTable(this._tableData['sector-analysis'] || []);
        if (table === 'stock-suggestions') this._renderStockSuggestionsTable(this._tableData['stock-suggestions'] || []);
    }

    hydrateFromSessionCache() {
        try {
            const raw = sessionStorage.getItem(this._sessionKey);
            if (!raw) return;
            const parsed = JSON.parse(raw);
            if (!parsed || !parsed.summary) return;
            this.applySummaryData(parsed.summary);
            this.applyOrdersData(parsed.orders || []);
        } catch (_) {}
    }

    prefetchCriticalData() {
        fetch('/api/zerodha/sector-analysis').catch(() => {});
        fetch('/api/zerodha/stock-analysis').catch(() => {});
    }

    setupWebSocket() {
        socket.on('connect', () => {
            console.log('WebSocket connected');
            this.updateConnectionStatus(true);
            socket.emit('subscribe_portfolio');
        });

        socket.on('disconnect', () => {
            console.log('WebSocket disconnected');
            this.updateConnectionStatus(false);
            this.useWebSocket = false;
        });

        socket.on('portfolio_update', (data) => {
            if (data.data) {
                this.displayPortfolioUpdate(data.data);
            }
        });

        socket.on('price_update', (data) => {
            this.updatePriceDisplay(data);
        });

        socket.on('recommendation_update', (data) => {
            if (data.recommendations) {
                this.displayRecommendations('buy', data.recommendations.buy || []);
                this.displayRecommendations('sell', data.recommendations.sell || []);
            }
        });

        socket.on('scan_progress', (data) => {
            this.updateScanProgress(data);
        });

        socket.on('scan_complete', (data) => {
            this.handleScanComplete(data);
        });

        socket.on('alert', (data) => {
            this.handleAlert(data);
        });

        socket.on('error', (data) => {
            console.error('Socket.IO error:', data);
        });

        this.useWebSocket = true;
    }

    setupEventListeners() {

        const refreshBtn = document.getElementById('refresh-portfolio');
        if (refreshBtn) {
            refreshBtn.addEventListener('click', () => this.loadAllData());
        }
        // Scanner button and scan event listeners removed as per new UI requirements

        const openTradeBtn = document.getElementById('open-trade-modal');
        if (openTradeBtn) {
            openTradeBtn.addEventListener('click', () => {
                const modal = document.getElementById('trade-modal');
                if (modal) modal.style.display = 'flex';
            });
        }

        const searchInput = document.getElementById('stock-search');
        if (searchInput) {
            searchInput.addEventListener('keydown', (e) => {
                if (e.key === 'Enter' && e.target.value.trim()) {
                    this.analyzeStock(e.target.value.trim().toUpperCase());
                }
            });
            searchInput.addEventListener('change', (e) => {
                if (e.target.value.trim()) {
                    this.analyzeStock(e.target.value.trim().toUpperCase());
                }
            });
        }

        // Auto-login button
        const autoLoginBtn = document.getElementById('auto-login-btn');
        if (autoLoginBtn) {
            autoLoginBtn.addEventListener('click', () => this.performAutoLogin());
        }

        // TOTP submit
        const totpSubmitBtn = document.getElementById('totp-submit-btn');
        if (totpSubmitBtn) {
            totpSubmitBtn.addEventListener('click', () => this.submitTotp());
        }
        const totpInput = document.getElementById('totp-input');
        if (totpInput) {
            totpInput.addEventListener('keydown', (e) => {
                if (e.key === 'Enter') this.submitTotp();
            });
        }
    }

    setupMetricCardLinks() {
        const cards = document.querySelectorAll('.metric-link-card[data-scroll-target], .jump-link-btn[data-scroll-target]');
        cards.forEach((card) => {
            if (card.dataset.scrollBound === '1') return;
            card.dataset.scrollBound = '1';
            card.addEventListener('click', () => {
                const targetId = card.dataset.scrollTarget;
                this.scrollToSubsection(targetId);
            });
        });
    }

    scrollToSubsection(targetId) {
        if (!targetId) return;
        const target = document.getElementById(targetId);
        if (!target) return;
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    updateConnectionStatus(connected) {
        const el = document.getElementById('connection-status');
        if (el) {
            el.textContent = connected ? 'Live' : 'Offline';
            el.className = connected ? 'connection-status status-badge authenticated' : 'connection-status status-badge';
        }
    }

    async performAutoLogin(totp = '') {
        const statusEl = document.getElementById('login-status');
        const loginBtn = document.getElementById('auto-login-btn');

        statusEl.textContent = 'Logging in...';
        statusEl.style.color = '#fff';
        if (loginBtn) loginBtn.disabled = true;

        try {
            const body = totp ? { totp } : {};
            const resp = await fetch('/api/zerodha/auto-login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body)
            });
            const data = await resp.json();

            if (data.status === 'need_totp') {
                document.getElementById('login-step-1').style.display = 'none';
                document.getElementById('login-step-totp').style.display = 'block';
                statusEl.textContent = 'Credentials verified. Enter TOTP code.';
                statusEl.style.color = '#a5d6a7';
                const totpInput = document.getElementById('totp-input');
                if (totpInput) totpInput.focus();
                return;
            }

            if (data.status !== 'success') {
                statusEl.textContent = data.message || 'Login failed';
                statusEl.style.color = '#ef9a9a';
                this.showToast(data.message || 'Login failed', 'error');
                return;
            }

            statusEl.textContent = data.message;
            statusEl.style.color = '#a5d6a7';
            this.showToast('Login successful! Loading portfolio...', 'success');

            this.isAuthenticated = true;

            const authBanner = document.getElementById('auth-banner');
            if (authBanner) authBanner.style.display = 'none';

            const authStatusEl = document.getElementById('auth-status');
            if (authStatusEl) {
                authStatusEl.textContent = 'Connected: ' + data.user;
                authStatusEl.style.background = '#4caf50';
                authStatusEl.style.color = '#fff';
                authStatusEl.classList.add('authenticated');
            }

            const errorBanner = document.getElementById('portfolio-error-banner');
            if (errorBanner) {
                errorBanner.style.display = 'none';
                errorBanner.textContent = '';
            }

            await this.loadAllData();
        } catch (error) {
            statusEl.textContent = 'Error: ' + error.message;
            statusEl.style.color = '#ef9a9a';
            this.showToast('Login failed: ' + error.message, 'error');
        } finally {
            if (loginBtn) loginBtn.disabled = false;
        }
    }
    clearSessionCacheOnBrokerSwitch() {
        // Clear sessionStorage cache when switching broker
        sessionStorage.removeItem(this._sessionKey);
    }

    submitTotp() {
        const totpInput = document.getElementById('totp-input');
        const totp = totpInput ? totpInput.value.trim() : '';
        if (totp.length !== 6 || !/^\d+$/.test(totp)) {
            this.showToast('Enter a valid 6-digit TOTP code', 'warning');
            return;
        }
        this.performAutoLogin(totp);
    }

    async updateAuthStatus() {
        try {
            const data = await this.api.getAuthStatus();
            const statusEl = document.getElementById('auth-status');
            const authBanner = document.getElementById('auth-banner');
            const loginBtn = document.getElementById('zerodha-login-btn');
            const brokerBadge = document.getElementById('broker-badge');
            const brokerLabel = document.getElementById('broker-label');
            const brokerIcon = document.getElementById('broker-icon');
            let brokerName = (data && data.broker) ? String(data.broker).trim() : '';
            // Broker icon SVG (bull)
            const bullSVG = '<svg width="22" height="22" viewBox="0 0 22 22" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M3 17c0-2.5 2-4.5 4.5-4.5h2.5V10c0-2.5 2-4.5 4.5-4.5h2.5" stroke="#21ce99" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><circle cx="17" cy="5" r="2" fill="#21ce99"/></svg>';
            if (data.status === 'authenticated') {
                this.isAuthenticated = true;
                statusEl.textContent = 'Connected: ' + data.user;
                statusEl.classList.add('authenticated');
                statusEl.style.background = '#4caf50';
                statusEl.style.color = '#fff';
                if (authBanner) authBanner.style.display = 'none';
                if (brokerBadge && brokerName) {
                    brokerBadge.textContent = brokerName;
                    brokerBadge.style.display = 'inline-block';
                }
                // Update dashboard title
                if (brokerLabel) brokerLabel.textContent = brokerName + ' Trading Agent';
                if (brokerIcon) { brokerIcon.innerHTML = bullSVG; brokerIcon.style.display = 'inline-block'; }
            } else {
                this.isAuthenticated = false;
                statusEl.textContent = 'Not Connected';
                statusEl.style.background = '#f44336';
                statusEl.style.color = '#fff';
                if (brokerBadge) brokerBadge.style.display = 'none';
                // Show login banner with username
                if (authBanner) authBanner.style.display = 'block';
                const usernameEl = document.getElementById('login-username');
                if (usernameEl && data.username) usernameEl.textContent = data.username;
                // Set manual login URL
                const manualUrl = data.login_url;
                if (manualUrl && loginBtn) {
                    loginBtn.href = manualUrl;
                } else if (loginBtn) {
                    try {
                        const urlResp = await fetch('/api/zerodha/login-url');
                        const urlData = await urlResp.json();
                        if (urlData.login_url) loginBtn.href = urlData.login_url;
                    } catch (err) {
                        console.error('Could not fetch login URL:', err);
                    }
                }
                // Default dashboard title
                if (brokerLabel) brokerLabel.textContent = 'Trading Agent';
                if (brokerIcon) brokerIcon.style.display = 'none';
            }
            // Clear cache if broker changed (on switch)
            if (window.location.search.includes('broker_switched=1')) {
                this.clearSessionCacheOnBrokerSwitch();
                window.history.replaceState({}, document.title, window.location.pathname);
            }
        } catch (error) {
            console.error('Error checking authentication:', error);
        }
    }

    async loadAllData() {
        if (!this.isAuthenticated) return;
        
        try {
            this.showSpinner(false);
            const [batchResult] = await Promise.all([
                this.api.fetchDashboardBatch(),
                this.updateRecommendations(),
            ]);

            if (batchResult && batchResult.status === 'success' && batchResult.data) {
                if (batchResult.data.portfolio_summary) {
                    this.applySummaryData(batchResult.data.portfolio_summary);
                }
                this.applyOrdersData(batchResult.data.orders || []);
                try {
                    sessionStorage.setItem(this._sessionKey, JSON.stringify({
                        summary: batchResult.data.portfolio_summary || null,
                        orders: batchResult.data.orders || [],
                    }));
                } catch (_) {}
            } else {
                await this.loadPortfolioSummary();
            }
            
            const now = new Date();
            document.getElementById('last-update').textContent = 
                'Last update: ' + now.toLocaleTimeString();
        } catch (error) {
            console.error('Error loading data:', error);
            this.showToast('Error loading data: ' + error.message, 'error');
        } finally {
            this.showSpinner(false);
        }
    }

    async loadPortfolioSummary() {
        try {
            const result = await this.api.fetchPortfolioSummary();
            
            if (result.status !== 'success') {
                this.showToast(result.message || 'Failed to load portfolio', 'error');
                return;
            }
            
            const data = result.data;
            this.applySummaryData(data);
            
            // Update recent orders section
            await this.loadRecentOrders();
            
        } catch (error) {
            console.error('Error loading portfolio summary:', error);
            this.showToast('Error loading portfolio', 'error');
        }
    }

    applySummaryData(data) {
        const holdingsValue = (data.holdings || []).reduce((sum, h) => sum + Number(h.current_value || 0), 0);
        const positionsValue = (data.positions || []).reduce((sum, p) => {
            const current = Number(p.current_value ?? (Math.abs(Number(p.quantity || 0)) * Number(p.ltp || 0)));
            return sum + (Number.isFinite(current) ? current : 0);
        }, 0);
        const summarySig = JSON.stringify({
            p: data.portfolio_value,
            i: data.total_invested,
            pnl: data.total_pnl,
            hv: holdingsValue,
            pv: positionsValue,
            dp: data.day_pnl,
        });
        if (summarySig === this._stateSig.summary) {
            return;
        }
        this._stateSig.summary = summarySig;

        // Update metric cards
            const portfolioEl = document.getElementById('portfolio-value');
            portfolioEl.textContent = this.formatCurrency(data.portfolio_value);
            portfolioEl.className = 'metric-value ' + (data.portfolio_value >= data.total_invested ? 'positive' : 'negative');
            
            const pnlEl = document.getElementById('pnl-today');
            pnlEl.textContent = this.formatCurrency(data.total_pnl);
            pnlEl.className = 'metric-value ' + (data.total_pnl >= 0 ? 'positive' : 'negative');
            
            const pnlChange = document.getElementById('pnl-change');
            pnlChange.textContent = (data.total_pnl_pct >= 0 ? '+' : '') + data.total_pnl_pct.toFixed(2) + '%';
            pnlChange.className = 'metric-change ' + (data.total_pnl_pct >= 0 ? 'positive' : 'negative');
            
            this.setMetric('holdings-value', this.formatCurrency(holdingsValue));
            this.setMetric('available-cash', this.formatCurrency(data.available_cash));
            
            const dayPnlEl = document.getElementById('day-pnl');
            if (dayPnlEl) {
                dayPnlEl.textContent = this.formatCurrency(data.day_pnl);
                dayPnlEl.className = 'metric-value ' + (data.day_pnl >= 0 ? 'positive' : 'negative');
            }
            
            this.setMetric('positions-value', this.formatCurrency(positionsValue));
            this.updateOverallPerformance(data);
            this.renderPerformanceSection(data);
            
            // Update portfolio change (Invested value) — green if portfolio > invested, else red
            const portfolioChange = document.getElementById('portfolio-change');
            if (portfolioChange) {
                portfolioChange.textContent = 'Invested: ' + this.formatCurrency(data.total_invested);
                portfolioChange.className = 'metric-change ' + (data.portfolio_value >= data.total_invested ? 'positive' : 'negative');
            }
            
            // Update holdings table
            this.renderHoldingsTable(data.holdings || []);
            this.renderSectorDiversification(data.holdings || []);
            this.updateMainSnapshot(data);
            
            // Update positions table  
            this.renderPositionsTable(data.positions || []);

    }

    renderHoldingsTable(holdings) {
        const tbody = document.getElementById('holdings-tbody');
        if (!tbody) return;

        this._tableData.holdings = [...(holdings || [])].map(h => ({
            ...h,
            stock_name: h.stock_name || h.symbol || '',
        }));
        const sortedHoldings = this.sortRows('holdings', this._tableData.holdings);
        
        if (!sortedHoldings || sortedHoldings.length === 0) {
            tbody.innerHTML = '<tr><td colspan="9" class="placeholder">No holdings found</td></tr>';
            return;
        }
        
        const renderRow = (h) => {
            const pnlClass = h.pnl >= 0 ? 'positive' : 'negative';
            const dayClass = h.day_change_pct >= 0 ? 'positive' : 'negative';
            return `<tr>
                <td><strong>${h.stock_name || h.symbol}</strong></td>
                <td>${h.quantity}</td>
                <td>${this.formatCurrency(h.avg_price)}</td>
                <td>${this.formatCurrency(h.ltp)}</td>
                <td>${this.formatCurrency(h.invested)}</td>
                <td>${this.formatCurrency(h.current_value)}</td>
                <td class="${pnlClass}">${this.formatCurrency(h.pnl)}</td>
                <td class="${pnlClass}">${h.pnl_pct >= 0 ? '+' : ''}${h.pnl_pct.toFixed(2)}%</td>
                <td class="${dayClass}">${h.day_change_pct >= 0 ? '+' : ''}${h.day_change_pct.toFixed(2)}%</td>
            </tr>`;
        };

        this.renderVirtualRows(tbody, sortedHoldings, renderRow, 9);
    }

    renderVirtualRows(tbody, rows, renderRow, colSpan) {
        const wrapper = tbody.closest('.table-wrapper');
        if (!wrapper || !rows || rows.length <= 120) {
            tbody.innerHTML = (rows || []).map(renderRow).join('');
            return;
        }

        if (!wrapper.style.maxHeight) {
            wrapper.style.maxHeight = '520px';
            wrapper.style.overflowY = 'auto';
        }

        const rowH = 46;
        const overscan = 24;

        const paint = () => {
            const viewport = wrapper.clientHeight || 520;
            const visible = Math.ceil(viewport / rowH) + overscan;
            const start = Math.max(0, Math.floor(wrapper.scrollTop / rowH) - Math.floor(overscan / 2));
            const end = Math.min(rows.length, start + visible);

            const topSpacer = start * rowH;
            const bottomSpacer = Math.max(0, (rows.length - end) * rowH);
            const html = [];
            if (topSpacer > 0) html.push(`<tr><td colspan="${colSpan}" style="height:${topSpacer}px;padding:0;border:none;"></td></tr>`);
            for (let i = start; i < end; i++) html.push(renderRow(rows[i], i));
            if (bottomSpacer > 0) html.push(`<tr><td colspan="${colSpan}" style="height:${bottomSpacer}px;padding:0;border:none;"></td></tr>`);
            tbody.innerHTML = html.join('');
        };

        if (!wrapper._virtualBound) {
            wrapper.addEventListener('scroll', paint, { passive: true });
            wrapper._virtualBound = true;
        }
        paint();
    }

    renderPositionsTable(positions) {
        const tbody = document.getElementById('positions-tbody');
        if (!tbody) return;

        this._tableData.positions = [...(positions || [])].map(p => {
            const invested = Math.abs(p.quantity) * p.avg_price;
            const current = Math.abs(p.quantity) * p.ltp;
            const pnlPct = invested > 0 ? (p.pnl / invested) * 100 : 0;
            const status = Number(p.quantity || 0) > 0 ? 'LONG' : 'SHORT';
            return {
                ...p,
                instrument_name: p.stock_name || p.symbol || '',
                current_value: current,
                pnl_pct: pnlPct,
                status,
            };
        });
        const sortedPositions = this.sortRows('positions', this._tableData.positions);
        
        if (!sortedPositions || sortedPositions.length === 0) {
            tbody.innerHTML = '<tr><td colspan="8" class="placeholder">No open positions</td></tr>';
            this.renderOpenPositionsSummary([]);
            return;
        }
        
        const renderRow = (p) => {
            const pnlClass = p.pnl >= 0 ? 'positive' : 'negative';
            const invested = Math.abs(p.quantity) * p.avg_price;
            const current = Math.abs(p.quantity) * p.ltp;
            const pnlPct = invested > 0 ? (p.pnl / invested) * 100 : 0;
            const signal = p.pnl > 0 ? 'green' : (p.pnl < 0 ? 'red' : 'yellow');
            const statusLabel = Number(p.quantity || 0) > 0 ? 'LONG' : 'SHORT';
            return `<tr class="position-row position-${signal}" data-symbol="${p.symbol}" onclick="Dashboard._instance && Dashboard._instance.loadPositionInsights('${p.symbol}')">
                <td><strong>${p.instrument_name || p.symbol}</strong><div class="pos-subtext">${p.product || '-'}</div></td>
                <td>${p.quantity}</td>
                <td>${this.formatCurrency(p.avg_price)}</td>
                <td>${this.formatCurrency(p.ltp)}</td>
                <td>${this.formatCurrency(current)}</td>
                <td class="${pnlClass}">${this.formatCurrency(p.pnl)}</td>
                <td class="${pnlClass}">${pnlPct >= 0 ? '+' : ''}${pnlPct.toFixed(2)}%</td>
                <td><span class="position-signal ${signal}">${statusLabel}</span></td>
            </tr>`;
        };

        this.renderVirtualRows(tbody, sortedPositions, renderRow, 8);
        this.renderOpenPositionsSummary(sortedPositions);
        if (sortedPositions.length) this.loadPositionInsights(sortedPositions[0].symbol);
    }

    renderOpenPositionsSummary(positions) {
        const totals = positions.reduce((acc, p) => {
            const invested = Math.abs(p.quantity) * p.avg_price;
            const current = Math.abs(p.quantity) * p.ltp;
            const pnl = Number(p.pnl || 0);
            const day = Number(p.day_change || 0);
            acc.invested += invested;
            acc.current += current;
            acc.pnl += pnl;
            acc.day += day;
            return acc;
        }, { invested: 0, current: 0, pnl: 0, day: 0 });

        this.setMetric('op-total-invested', this.formatCurrency(totals.invested));
        this.setMetric('op-total-current', this.formatCurrency(totals.current));
        this.setMetric('op-net-pnl', this.formatCurrency(totals.pnl));
        this.setMetric('op-day-pnl', this.formatCurrency(totals.day));

        const pnlEl = document.getElementById('op-net-pnl');
        if (pnlEl) pnlEl.className = 'metric-value ' + (totals.pnl >= 0 ? 'positive' : 'negative');
        const dayEl = document.getElementById('op-day-pnl');
        if (dayEl) dayEl.className = 'metric-value ' + (totals.day >= 0 ? 'positive' : 'negative');
    }

    async loadRecentOrders() {
        try {
            const result = await this.api.getOrders();
            if (result.status !== 'success') {
                this.applyOrdersData([]);
                return;
            }
            this.applyOrdersData(result.data || []);
        } catch (error) {
            console.error('Error loading recent orders:', error);
            this.applyOrdersData([]);
        }
    }

    applyOrdersData(orders) {
        this._tableData.orders = [...(orders || [])].map(o => ({
            ...o,
            stock_name: o.stock_name || o.tradingsymbol || '',
            order_date: o.order_timestamp || '',
            transaction_type: (o.transaction_type || '').toUpperCase(),
            filled_quantity: Number(o.filled_quantity || 0),
            average_price: Number(o.average_price || 0),
            product: o.product || '-',
        }));

        const executedCount = (orders || []).filter((o) => {
            const st = String(o?.status || '').toUpperCase();
            return st === 'COMPLETE' || st === 'EXECUTED' || st === 'FILLED';
        }).length;
        this.setMetric('recent-orders-value', executedCount);

        const recent = [...(orders || [])]
            .sort((a, b) => new Date(b.order_timestamp || 0) - new Date(a.order_timestamp || 0))
            .slice(0, 10)
            .map(o => ({ id: o.order_id, st: o.status, ts: o.order_timestamp, fq: o.filled_quantity }));
        const sig = JSON.stringify(recent);
        if (sig === this._stateSig.orders) return;
        this._stateSig.orders = sig;
        this.renderOrdersTable(this._tableData.orders || []);
    }

    renderOrdersTable(orders) {
        const tbody = document.getElementById('orders-tbody');
        if (!tbody) return;

        if (!orders || orders.length === 0) {
            tbody.innerHTML = '<tr><td colspan="11" class="placeholder">No orders</td></tr>';
            this.setMetric('pending-orders-count', 0);
            this.setMetric('recent-orders-value', 0);
            return;
        }

        const sortedOrders = this.sortRows('orders', [...orders]).slice(0, 50);

        let pendingCount = 0;
        const renderRow = (o) => {
            const status = (o.status || '').toUpperCase();
            if (['OPEN', 'PENDING', 'TRIGGER PENDING'].includes(status)) pendingCount += 1;

            const ts = o.order_date ? new Date(o.order_date).toLocaleString() : '-';
            const px = Number(o.price || 0);
            const avgPx = Number(o.average_price || 0);
            const qty = Number(o.quantity || 0);
            const filledQty = Number(o.filled_quantity || 0);
            const side = (o.transaction_type || '-').toUpperCase();
            const sideClass = side === 'BUY' ? 'positive' : (side === 'SELL' ? 'negative' : '');

            return `<tr>
                <td><code>${o.order_id || '-'}</code></td>
                <td><strong>${o.stock_name || o.tradingsymbol || '-'}</strong></td>
                <td class="${sideClass}">${side}</td>
                <td>${o.order_type || '-'}</td>
                <td>${qty}</td>
                <td>${filledQty}</td>
                <td>${px > 0 ? this.formatCurrency(px) : '-'}</td>
                <td>${avgPx > 0 ? this.formatCurrency(avgPx) : '-'}</td>
                <td>${o.product || '-'}</td>
                <td>${ts}</td>
                <td>${status || '-'}</td>
            </tr>`;
        };

        this.renderVirtualRows(tbody, sortedOrders, renderRow, 11);
        this.setMetric('pending-orders-count', pendingCount);
    }

    updateMainSnapshot(data) {
        this.setMetric('main-total-value', this.formatCurrency(data.portfolio_value || 0));
        this.setMetric('main-invested', this.formatCurrency(data.total_invested || 0));
        this.setMetric('main-cash', this.formatCurrency(data.available_cash || 0));
        this.setMetric('main-total-pnl', this.formatCurrency(data.total_pnl || 0));
        const pnlEl = document.getElementById('main-total-pnl');
        if (pnlEl) pnlEl.className = (data.total_pnl || 0) >= 0 ? 'positive' : 'negative';
    }

    renderSectorDiversification(holdings) {
        const canvas = document.getElementById('wl-sector-chart');
        const legend = document.getElementById('wl-sector-legend');
        if (!canvas || !window.Chart) return;

        const sectorMap = {
            HDFCBANK: 'Banking', SBIN: 'Banking', ICICIBANK: 'Banking', KOTAKBANK: 'Banking', AXISBANK: 'Banking',
            INFY: 'IT', TCS: 'IT', WIPRO: 'IT', HCLTECH: 'IT', TECHM: 'IT',
            ITC: 'FMCG', HINDUNILVR: 'FMCG', NESTLEIND: 'FMCG', TATACONSUM: 'FMCG', MARICO: 'FMCG',
            SUNPHARMA: 'Pharma', AUROPHARMA: 'Pharma', DRREDDY: 'Pharma', CIPLA: 'Pharma',
            HAL: 'Defence', BEL: 'Defence', BDL: 'Defence',
            TATASTEEL: 'Metals', HINDALCO: 'Metals', JSWSTEEL: 'Metals',
            NTPC: 'Utilities', TATAPOWER: 'Utilities', POWERGRID: 'Utilities',
            SBILIFE: 'Insurance', HDFCLIFE: 'Insurance', ICICIPRULI: 'Insurance',
            TITAN: 'Consumer Durables', ASIANPAINT: 'Consumer Durables',
        };

        const sectors = {
            Banking: 0, IT: 0, FMCG: 0, Pharma: 0, Defence: 0,
            Metals: 0, Utilities: 0, Insurance: 0, 'Consumer Durables': 0,
        };

        (holdings || []).forEach(h => {
            const sec = sectorMap[h.symbol] || 'Utilities';
            sectors[sec] = (sectors[sec] || 0) + Number(h.current_value || 0);
        });

        const labels = Object.keys(sectors).filter(k => sectors[k] > 0);
        const values = labels.map(k => sectors[k]);
        const colors = ['#1565c0', '#00897b', '#6d4c41', '#8e24aa', '#f4511e', '#546e7a', '#2e7d32', '#0277bd', '#ad1457'];

        if (this._sectorChart) this._sectorChart.destroy();
        this._sectorChart = new Chart(canvas, {
            type: 'doughnut',
            data: { labels, datasets: [{ data: values, backgroundColor: colors.slice(0, labels.length), borderWidth: 1 }] },
            options: { responsive: true, plugins: { legend: { display: false } } }
        });

        if (legend) {
            const total = values.reduce((a, b) => a + b, 0) || 1;
            legend.innerHTML = labels.map((l, idx) => {
                const pct = ((values[idx] / total) * 100).toFixed(1);
                return `<div class="wl-sector-row"><span class="dot" style="background:${colors[idx]}"></span>${l}<strong>${pct}%</strong></div>`;
            }).join('');
        }
    }

    async loadPositionInsights(symbol) {
        const box = document.getElementById('tickertape-insights');
        const sel = document.getElementById('selected-chart-symbol');
        if (!box) return;
        if (sel) sel.textContent = `NSE:${symbol}`;
        box.innerHTML = 'Loading insights...';
        try {
            const data = await this.api.getStockDetail(symbol);
            if (data.status !== 'success' || !data.data) {
                box.textContent = 'Insights not available for this symbol.';
                return;
            }
            const s = data.data;
            const flags = (s.red_flags || []).length ? s.red_flags.map(f => `<li>${f}</li>`).join('') : '<li>No major red flags</li>';
            const strengths = (s.strengths || []).slice(0, 4).map(f => `<li>${f}</li>`).join('');
            box.innerHTML = `
                <div class="tt-row"><strong>Sentiment:</strong> <span class="tt-sent ${s.sentiment || 'neutral'}">${(s.sentiment || 'neutral').toUpperCase()}</span></div>
                <div class="tt-row"><strong>Analyst:</strong> ${s.analyst || '-'} | <strong>Target:</strong> ${s.target ? this.formatCurrency(s.target) : '-'}</div>
                <div class="tt-row"><strong>Cashflow:</strong> OCF ${s.op_cashflow || '-'} | FCF ${s.fcf_trend || '-'}</div>
                <div class="tt-row"><strong>Valuation:</strong> PE ${s.pe ?? '-'} | PB ${s.pb ?? '-'} | EV/EBITDA ${s.ev_ebitda ?? '-'}</div>
                <div class="tt-grid">
                    <div><h4>Red Flags</h4><ul>${flags}</ul></div>
                    <div><h4>Strengths</h4><ul>${strengths || '<li>-</li>'}</ul></div>
                </div>
            `;
        } catch (e) {
            box.textContent = 'Failed to fetch insights.';
        }
    }

    displayPortfolioUpdate(data) {
        const analysis = data.analysis;
        const metrics = data.metrics;
        if (!analysis) return;

        const totalValue = analysis.total_current_value || 0;
        const totalPnL = analysis.total_pnl || 0;
        const totalPnLPct = (analysis.total_pnl_percent || 0).toFixed(2);

        this.setMetric('portfolio-value', this.formatCurrency(totalValue));
        
        document.getElementById('pnl-today').textContent = this.formatCurrency(totalPnL);
        
        const pnlPercent = document.getElementById('pnl-change');
        pnlPercent.textContent = totalPnLPct + '%';
        pnlPercent.className = 'metric-change ' + (totalPnL >= 0 ? 'positive' : 'negative');

        this.setMetric('holdings-value', this.formatCurrency(totalValue));
        
        const now = new Date();
        document.getElementById('last-update').textContent = 
            'Last update: ' + now.toLocaleTimeString();
    }

    updatePriceDisplay(data) {
        const symbol = data.symbol;
        const price = data.price;
        const changePct = data.change_pct;

        const symbolEl = document.querySelector(`[data-symbol="${symbol}"]`);
        if (symbolEl) {
            const priceEl = symbolEl.querySelector('.stock-price');
            if (priceEl) priceEl.textContent = this.formatCurrency(price);
            const changeEl = symbolEl.querySelector('.stock-change');
            if (changeEl) {
                changeEl.textContent = `${changePct >= 0 ? '+' : ''}${changePct.toFixed(2)}%`;
                changeEl.className = 'stock-change ' + (changePct >= 0 ? 'positive' : 'negative');
            }
        }
    }

    async updateRecommendations() {
        // no-op on page load — user clicks "Scan My Budget" to trigger
    }

    displayRecommendations(type, recommendations) {
        // legacy stub kept for WebSocket compatibility
    }

    // ── Budget Scanner ──────────────────────────────────────────────
    _scannerData = null;
    _activeScenario = 'all';

    setupScannerTabs() {
        const tabs = document.querySelectorAll('.rec-tab');
        tabs.forEach(tab => {
            tab.addEventListener('click', () => {
                tabs.forEach(t => t.classList.remove('active'));
                tab.classList.add('active');
                this._activeScenario = tab.dataset.tab;
                if (this._scannerData) this.renderScannerTable(this._scannerData);
            });
        });
    }

    async performScan() {
        try {
            if (!this.isAuthenticated) {
                this.showToast('Please login first to run the budget scan', 'warning');
                return;
            }
            const btn = document.getElementById('scan-button');
            if (btn) { btn.disabled = true; btn.textContent = '⌛ Scanning…'; }
            this.showToast('Scanning stocks within your cash budget…', 'info');

            // Fetch live cash balance from Zerodha margins
            let budget = 1000;
            try {
                const mData = await this.api.getMargins();
                if (mData.status === 'success') {
                    const eq = mData.data.equity || mData.data;
                    // live_balance = net available after all debits (incl. intraday payin)
                    // net = same consolidated figure; available.cash = opening cash only (wrong)
                    const liveBal = parseFloat(eq.available?.live_balance ?? eq.net ?? 0);
                    budget = liveBal > 0 ? liveBal : parseFloat(eq.net || 1000);
                }
            } catch (_) {}

            const dispEl = document.getElementById('scan-budget-display');
            if (dispEl) dispEl.textContent = `Cash: ₹${budget.toLocaleString('en-IN', {maximumFractionDigits:2})}`;
            const budgetVal = document.getElementById('rec-budget-val');
            if (budgetVal) budgetVal.textContent = `₹${budget.toLocaleString('en-IN', {maximumFractionDigits:2})}`;

            const resp = await fetch(`/api/zerodha/budget-scanner?budget=${budget}`);
            const data = await resp.json();

            if (data.status !== 'success') {
                this.showToast(data.message || 'Scan failed', 'error');
                return;
            }

            this._scannerData = data;
            this._activeScenario = 'all';
            document.querySelectorAll('.rec-tab').forEach(t => t.classList.toggle('active', t.dataset.tab === 'all'));

            const eligEl = document.getElementById('rec-eligible-count');
            if (eligEl) eligEl.textContent = data.total_eligible;

            document.getElementById('rec-scenario-tabs').style.display = 'flex';
            document.getElementById('rec-legend').style.display = 'flex';
            document.getElementById('rec-empty-state').style.display = 'none';

            this.setupScannerTabs();
            this.renderScannerTable(data);
            this.renderScenarioPanels(data.scenarios);
            this.renderMainScannerList(data);

            this.showToast(`Found ${data.total_eligible} stocks within ₹${budget.toLocaleString('en-IN')}!`, 'success');
        } catch (err) {
            this.showToast('Scan error: ' + err.message, 'error');
        } finally {
            const btn = document.getElementById('scan-button');
            if (btn) { btn.disabled = false; btn.textContent = '🔍 Scan My Budget'; }
            this.showSpinner(false);
        }
    }

    renderScannerTable(data) {
        const table  = document.getElementById('rec-scanner-table');
        const tbody  = document.getElementById('rec-scanner-tbody');
        const descEl = document.getElementById('rec-scenario-desc');
        if (!table || !tbody) return;

        let rows = data.results || [];

        if (this._activeScenario !== 'all') {
            const sc = data.scenarios?.[this._activeScenario];
            const picks = (sc?.picks || []).map(p => p.symbol);
            rows = rows.filter(r => picks.includes(r.symbol));
            if (descEl) {
                descEl.style.display = 'block';
                descEl.innerHTML = `<strong>${sc?.label || ''}</strong><br><span style="color:#555">${sc?.strategy || ''}</span>`;
            }
        } else {
            if (descEl) descEl.style.display = 'none';
        }

        const riskLevel = (r) => {
            const grade = String(r.grade || '').toLowerCase();
            if (grade === 'red') return 'High';
            if (grade === 'yellow') return 'Medium';
            if (grade === 'green') return 'Low';
            const vol = String(r.volatility || '').toLowerCase();
            if (vol.includes('very high') || vol.includes('high')) return 'High';
            if (vol.includes('medium')) return 'Medium';
            return 'Low';
        };

        this._tableData.recommendations = rows.map(r => ({
            ...r,
            stock_name: r.stock_name || r.stock_code || r.symbol || '',
            target_price: Number(r.target_price || 0),
            risk_level: r.risk_level || riskLevel(r),
        }));
        rows = this.sortRows('recommendations', this._tableData.recommendations);

        if (!rows.length) {
            tbody.innerHTML = '<tr><td colspan="7" class="placeholder">No stocks match this scenario within your budget.</td></tr>';
            table.style.display = 'table';
            return;
        }

        let html = '';
        rows.forEach(r => {
            const stockCode = r.stock_code || r.symbol || '';
            const stockName = r.stock_name || stockCode;
            const ratingClass = {
                'STRONG BUY': 'strong-buy', 'BUY': 'buy', 'HOLD': 'hold', 'AVOID': 'avoid'
            }[r.analyst_rating?.toUpperCase()] || 'hold';

            const risk = String(r.risk_level || '').toUpperCase();
            const riskCls = risk === 'HIGH' ? 'rec-upside-neg' : (risk === 'MEDIUM' ? 'rec-badge neutral' : 'rec-upside-pos');
            const upside = r.upside_pct != null ? `${r.upside_pct >= 0 ? '+' : ''}${Number(r.upside_pct).toFixed(1)}%` : '—';

            html += `<tr class="grade-${r.grade}" data-symbol="${stockCode}">
                <td class="sym-cell">
                    <strong>${stockName}</strong>
                    <small>${stockName}</small>
                    <small>${stockCode}</small>
                </td>
                <td>${r.sector || '—'}</td>
                <td>${r.target_price ? this.formatCurrency(r.target_price) : '—'}</td>
                <td>${r.price ? this.formatCurrency(r.price) : '—'}</td>
                <td class="${Number(r.upside_pct || 0) >= 0 ? 'rec-upside-pos' : 'rec-upside-neg'}">${upside}</td>
                <td><span class="${riskCls}">${r.risk_level || 'Low'}</span></td>
                <td><span class="rec-badge ${ratingClass}">${r.analyst_rating || '—'}</span></td>
            </tr>`;
        });

        tbody.innerHTML = html;
        table.style.display = 'table';
    }

    renderScenarioPanels(scenarios) {
        // Scenario panels are rendered inline in the table — nothing extra needed
    }

    renderMainScannerList(data) {
        const box = document.getElementById('main-scanner-list');
        if (!box) return;
        const rows = (data.results || []).slice(0, 8);
        if (!rows.length) {
            box.textContent = 'No stocks found within budget.';
            return;
        }

        const sections = [
            { key: 'conservative', title: 'Conservative' },
            { key: 'moderate', title: 'Moderate' },
            { key: 'aggressive', title: 'Aggressive' },
        ];

        const secHtml = sections.map(s => {
            const picks = (data.scenarios?.[s.key]?.picks || []).slice(0, 4);
            return `<div class="scanner-scenario"><h4>${s.title}</h4>${picks.map(p => {
                const full = rows.find(r => r.symbol === p.symbol) || {};
                const stockCode = full.stock_code || p.stock_code || p.symbol;
                const stockName = full.stock_name || p.stock_name || stockCode;
                const qty = full.max_qty || 1;
                const price = full.price || 0;
                return `<div class="scanner-row"><span class="scanner-stock"><strong>${stockCode}</strong><small>${stockName}</small></span><button class="btn-trade-now" onclick="Dashboard._instance && Dashboard._instance.openTradeNow('${stockCode}', ${price}, ${qty})">Trade Now</button></div>`;
            }).join('') || '<div class="scanner-row">No picks</div>'}</div>`;
        }).join('');

        box.innerHTML = secHtml;
    }

    openTradeNow(symbol, price, qty) {
        const modal    = document.getElementById('trade-modal');
        const symInput = document.getElementById('order-symbol');
        const priceInp = document.getElementById('order-price');
        const qtyInp   = document.getElementById('order-quantity');
        const sideEl   = document.getElementById('order-side');
        const typeEl   = document.getElementById('order-type');
        if (!modal) return;

        if (symInput)  symInput.value = symbol;
        if (priceInp)  priceInp.value = price;
        if (qtyInp)    qtyInp.value   = qty;
        if (sideEl)    sideEl.value   = 'BUY';
        if (typeEl)    typeEl.value   = 'LIMIT';

        modal.style.display = 'flex';
    }

    updateScanProgress(data) {
        const progress = Math.round(data.progress);
        const progressBar = document.querySelector('.scan-progress-bar');
        if (progressBar) progressBar.style.width = progress + '%';
    }

    handleScanComplete(data) {
        this.showToast(
            `Scan complete! Found ${data.buy_count} buy and ${data.sell_count} sell signals`,
            'success'
        );
        this.showSpinner(false);
    }

    handleAlert(data) {
        const alertType = data.type.toLowerCase();
        const toastType = alertType === 'scan' ? 'info' : 
                         alertType === 'price' ? 'warning' :
                         alertType === 'risk' ? 'error' : 'info';
        this.showToast(`${data.title}: ${data.message}`, toastType);
    }

    async analyzeStock(symbol) {
        try {
            if (!this.isAuthenticated) {
                this.showToast('Please login first', 'warning');
                return;
            }
            this.showSpinner(true);

            // Fetch live quote
            const quoteResp = await this.api.getQuote(`NSE:${symbol}`);
            let quoteData = null;
            if (quoteResp.status === 'success') {
                const key = Object.keys(quoteResp.data)[0];
                quoteData = quoteResp.data[key];
            }

            // Try stock analysis from scanner
            let analysisData = null;
            let indicatorsData = null;
            try {
                analysisData = await this.api.analyzeStock(symbol);
                indicatorsData = await this.api.getIndicators(symbol);
            } catch (e) {
                console.warn('Analysis not available:', e);
            }

            // Build display
            let html = `<div class="stock-details" data-symbol="${symbol}">`;
            html += `<h3>${symbol}</h3>`;
            
            if (quoteData) {
                const changeClass = quoteData.change_pct >= 0 ? 'positive' : 'negative';
                html += `
                    <div class="stock-price" style="font-size: 28px; font-weight: bold;">${this.formatCurrency(quoteData.last_price)}</div>
                    <div class="stock-change ${changeClass}" style="font-size: 16px; margin-bottom: 15px;">
                        ${quoteData.change >= 0 ? '+' : ''}${quoteData.change.toFixed(2)} (${quoteData.change_pct >= 0 ? '+' : ''}${quoteData.change_pct.toFixed(2)}%)
                    </div>
                    <div style="display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; font-size: 13px; margin-bottom: 15px;">
                        <div><strong>Open:</strong> ${this.formatCurrency(quoteData.open)}</div>
                        <div><strong>High:</strong> ${this.formatCurrency(quoteData.high)}</div>
                        <div><strong>Low:</strong> ${this.formatCurrency(quoteData.low)}</div>
                        <div><strong>Prev Close:</strong> ${this.formatCurrency(quoteData.close)}</div>
                        <div><strong>Volume:</strong> ${quoteData.volume.toLocaleString()}</div>
                        <div><strong>Avg Price:</strong> ${this.formatCurrency(quoteData.average_price)}</div>
                        <div><strong>Buy Qty:</strong> ${quoteData.buy_quantity.toLocaleString()}</div>
                        <div><strong>Sell Qty:</strong> ${quoteData.sell_quantity.toLocaleString()}</div>
                        <div><strong>Last Trade:</strong> ${quoteData.last_trade_time || '--'}</div>
                    </div>
                `;
            }

            if (analysisData && analysisData.status === 'success') {
                const analysis = analysisData.data;
                html += `
                    <hr style="margin: 15px 0;">
                    <div class="stock-change ${analysis.recommendation === 'BUY' ? 'positive' : (analysis.recommendation === 'SELL' ? 'negative' : '')}">
                        Signal: <strong>${analysis.recommendation}</strong> - ${analysis.confidence.toFixed(0)}% Confidence
                    </div>
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 15px; margin-top: 10px;">
                        <div><strong>Entry:</strong> ${this.formatCurrency(analysis.entry_price || 0)}</div>
                        <div><strong>Target:</strong> ${this.formatCurrency(analysis.target_price || 0)}</div>
                        <div><strong>Stop Loss:</strong> ${this.formatCurrency(analysis.stop_loss || 0)}</div>
                    </div>
                `;
            }

            if (indicatorsData && indicatorsData.status === 'success') {
                const ind = indicatorsData.data;
                html += `
                    <hr style="margin: 15px 0;">
                    <h4>Technical Indicators:</h4>
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 10px; font-size: 13px;">
                        <div>RSI (14): <strong>${ind.RSI ? ind.RSI.toFixed(2) : '--'}</strong></div>
                        <div>MACD: <strong>${ind.MACD ? ind.MACD.toFixed(4) : '--'}</strong></div>
                        <div>SMA 20: <strong>${ind.SMA_20 ? this.formatCurrency(ind.SMA_20) : '--'}</strong></div>
                        <div>SMA 50: <strong>${ind.SMA_50 ? this.formatCurrency(ind.SMA_50) : '--'}</strong></div>
                        <div>BB Upper: <strong>${ind.BB_Upper ? this.formatCurrency(ind.BB_Upper) : '--'}</strong></div>
                        <div>BB Lower: <strong>${ind.BB_Lower ? this.formatCurrency(ind.BB_Lower) : '--'}</strong></div>
                    </div>
                `;
            }

            html += `
                <hr style="margin: 15px 0;">
                <button onclick="dashboard.subscribeToPrice('${symbol}')" class="btn btn-primary">Watch Price</button>
            </div>`;

            document.getElementById('stock-analysis').innerHTML = html;
            this.showToast(`Loaded data for ${symbol}`, 'success');

            await this.loadStockCharts(symbol);
        } catch (error) {
            this.showToast('Error: ' + error.message, 'error');
        } finally {
            this.showSpinner(false);
        }
    }

    async loadStockCharts(symbol) {
        try {
            const chartsContainer = document.getElementById('stock-charts');
            if (chartsContainer) {
                chartsContainer.style.display = 'block';
            }

            const priceChartResp = await fetch(`/dashboard/api/stock/${symbol}/chart?days=90`);
            const priceChartData = await priceChartResp.json();

            const candleResp = await fetch(`/dashboard/api/stock/${symbol}/candlestick?days=30`);
            const candleData = await candleResp.json();

            const volumeResp = await fetch(`/dashboard/api/stock/${symbol}/volume?days=90`);
            const volumeData = await volumeResp.json();

            const indicResp = await fetch(`/dashboard/api/indicators/${symbol}/chart?indicators=SMA_20,SMA_50,RSI,MACD`);
            const indicData = await indicResp.json();

            if (typeof chartManager !== 'undefined') {
                if (priceChartData.status === 'success') {
                    const canvas = document.getElementById('stock-price-chart');
                    if (canvas) chartManager.createLineChart(canvas, priceChartData.data);
                }
                if (candleData.status === 'success') {
                    const canvas = document.getElementById('stock-candlestick-chart');
                    if (canvas) chartManager.createLineChart(canvas, {
                        labels: candleData.data.map(c => c.time),
                        data: candleData.data.map(c => c.close)
                    });
                }
                if (volumeData.status === 'success') {
                    const canvas = document.getElementById('stock-volume-chart');
                    if (canvas) chartManager.createVolumeChart(canvas, volumeData.data);
                }
                if (indicData.status === 'success') {
                    const canvas = document.getElementById('indicators-chart');
                    if (canvas) chartManager.createIndicatorChart(canvas, indicData.data);
                }
            }
        } catch (error) {
            console.error('Error loading stock charts:', error);
        }
    }

    subscribeToPrice(symbol) {
        socket.emit('subscribe_price', { symbol: symbol });
        this.showToast(`Watching ${symbol}`, 'info');
    }

    // --- Utility Methods ---
    
    formatCurrency(value) {
        if (value === null || value === undefined || isNaN(value)) return '--';
        return '\u20B9' + Number(value).toLocaleString('en-IN', { 
            minimumFractionDigits: 2, 
            maximumFractionDigits: 2 
        });
    }

    setMetric(id, value) {
        const el = document.getElementById(id);
        if (el) el.textContent = value;
    }

    showSpinner(show) {
        const spinner = document.getElementById('loading-spinner');
        if (spinner) spinner.style.display = show ? 'flex' : 'none';
    }

    showToast(message, type = 'info') {
        const container = document.getElementById('toast-container');
        if (!container) return;
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        toast.textContent = message;
        container.appendChild(toast);
        setTimeout(() => toast.remove(), 4000);
    }
}

// Multibagger Penny Stocks logic
function renderMultibaggerTable(results) {
    const box = document.getElementById('multibagger-results');
    if (!box) return;
    if (!results || !results.length) {
        box.innerHTML = '<div class="placeholder">No stocks found matching all criteria.</div>';
        return;
    }
    let html = `<table class="data-table" style="min-width:900px;">
        <thead><tr>
            <th>Stock</th><th>CMP</th><th>Sector</th><th>PEG</th><th>ROE</th><th>Promoter%</th><th>FII/DII↑</th><th>Rev YoY%</th><th>Profit YoY%</th><th>News</th>
        </tr></thead><tbody>`;
    for (const s of results) {
        html += `<tr>
            <td><strong>${s.stock}</strong></td>
            <td>₹${Number(s.cmp).toFixed(2)}</td>
            <td>${s.sector}</td>
            <td>${Number(s.peg).toFixed(2)}</td>
            <td>${Number(s.roe).toFixed(2)}%</td>
            <td>${Number(s.promoter_holding).toFixed(1)}%</td>
            <td>${s.fii_dii_increasing ? '✅' : '—'}</td>
            <td>${Number(s.revenue_growth_yoy).toFixed(1)}%</td>
            <td>${Number(s.profit_growth_yoy).toFixed(1)}%</td>
            <td>${s.positive_news ? '✅' : '—'}</td>
        </tr>`;
    }
    html += '</tbody></table>';
    box.innerHTML = html;
}

document.addEventListener('DOMContentLoaded', () => {
    const db = new Dashboard();
    window.dashboard = db;
    Dashboard._instance = db;

    // Multibagger button event
    const mbBtn = document.getElementById('multibagger-btn');
    if (mbBtn) {
        mbBtn.addEventListener('click', async () => {
            mbBtn.disabled = true;
            mbBtn.textContent = 'Scanning…';
            const box = document.getElementById('multibagger-results');
            if (box) box.innerHTML = '<div class="placeholder">Scanning for multibagger penny stocks…</div>';
            try {
                const resp = await fetch('/dashboard/api/multibagger-stocks');
                const data = await resp.json();
                if (data.status === 'success') {
                    renderMultibaggerTable(data.results);
                } else {
                    box.innerHTML = `<div class="placeholder">${data.message || 'Scan failed.'}</div>`;
                }
            } catch (e) {
                if (box) box.innerHTML = `<div class="placeholder">Error: ${e.message}</div>`;
            } finally {
                mbBtn.disabled = false;
                mbBtn.textContent = 'Find Multibaggers';
            }
        });
    }
});


