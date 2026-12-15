/* ============== Stock Analysis JS ============== */
(function () {
    'use strict';

    const TYPE_COLORS = { defensive: '#1565c0', growth: '#7b1fa2', cyclical: '#455a64', strategic: '#00796b' };
    const SIG_CLS = { buy: 'sig-buy', sell: 'sig-sell', hold: 'sig-hold' };
    const MCAP_CLS = { 'Large Cap': 'mcap-large', 'Mid Cap': 'mcap-mid', 'Small Cap': 'mcap-small', 'Micro Cap': 'mcap-micro', 'ETF': 'mcap-etf' };
    const VOL_CLS = { 'Low': 'vol-low', 'Medium': 'vol-medium', 'High': 'vol-high', 'Very High': 'vol-veryhigh' };
    const fmt = v => v == null ? '-' : '₹' + Number(v).toLocaleString('en-IN', { maximumFractionDigits: 0 });
    const fmtD = v => v == null ? '-' : Number(v).toFixed(1);
    const fmtP = v => v == null ? '-' : Number(v).toFixed(2) + '%';
    const codeOf = s => (s && (s.stock_code || s.symbol)) ? String(s.stock_code || s.symbol) : '';
    const nameOf = s => (s && (s.stock_name || s.name)) ? String(s.stock_name || s.name) : codeOf(s);

    const SECTOR_COLORS = [
        '#1565c0', '#7b1fa2', '#455a64', '#00796b', '#c62828', '#e65100',
        '#2e7d32', '#ad1457', '#4527a0', '#283593', '#00838f', '#558b2f',
        '#6d4c41', '#37474f', '#1b5e20', '#880e4f', '#311b92'
    ];

    const CACHE_KEY = 'stock-analysis:payload:v1';
    let _renderSig = '';

    async function init() {
        let hydrated = false;
        try {
            const raw = sessionStorage.getItem(CACHE_KEY);
            if (raw) {
                const cached = JSON.parse(raw);
                if (cached && cached.data) {
                    render(cached.data, true);
                    hydrated = true;
                }
            }
        } catch (_) {}

        try {
            const res = await fetch('/api/zerodha/stock-analysis');
            const json = await res.json();
            if (json.status !== 'success') throw new Error(json.message || 'Failed');
            try {
                sessionStorage.setItem(CACHE_KEY, JSON.stringify({ ts: Date.now(), data: json.data }));
            } catch (_) {}
            render(json.data, false);
        } catch (e) {
            if (!hydrated) {
                document.getElementById('sa-loading').textContent = 'Error: ' + e.message;
            }
        }
    }

    function runIdle(fn) {
        if (window.requestIdleCallback) {
            requestIdleCallback(fn, { timeout: 700 });
        } else {
            setTimeout(fn, 0);
        }
    }

    function render(d, fromCache) {
        const sig = JSON.stringify({
            c: d.holdings_count,
            p: d.total_pnl,
            i: d.total_invested,
            s: (d.stocks || []).length
        });
        if (!fromCache && sig === _renderSig) return;
        _renderSig = sig;

        document.getElementById('sa-loading').style.display = 'none';
        document.getElementById('sa-content').style.display = '';

        allStocks = d.stocks || [];

        renderKPIs(d);
        renderStockTable(d.stocks);
        runIdle(() => renderSignalChart(d));
        runIdle(() => renderSectorChart(d.sector_weights));
        runIdle(() => renderInsights(d.stocks));
        runIdle(() => renderScenarios(d.scenarios));
        runIdle(() => renderUpsideChart(d.stocks));
        initSearch();
    }

    /* ---------- KPIs ---------- */
    function renderKPIs(d) {
        const pnlCls = d.total_pnl >= 0 ? 'positive' : 'negative';
        const portCls = d.total_current >= d.total_invested ? 'positive' : 'negative';
        const row = document.getElementById('kpi-row');
        row.innerHTML = `
            <div class="sa-kpi"><div class="label">Portfolio Value</div><div class="value ${portCls}">${fmt(d.total_current)}</div></div>
            <div class="sa-kpi"><div class="label">Invested</div><div class="value ${portCls}">${fmt(d.total_invested)}</div></div>
            <div class="sa-kpi"><div class="label">Total P&L</div><div class="value ${pnlCls}">${fmt(d.total_pnl)}</div><div class="sub ${pnlCls}">${fmtP(d.total_pnl_pct)}</div></div>
            <div class="sa-kpi"><div class="label">Holdings</div><div class="value">${d.holdings_count}</div></div>
            <div class="sa-kpi"><div class="label">&#x1f7e2; Buy</div><div class="value" style="color:#2e7d32">${d.buy_count}</div></div>
            <div class="sa-kpi"><div class="label">&#x1f7e1; Hold</div><div class="value" style="color:#e65100">${d.hold_count}</div></div>
            <div class="sa-kpi"><div class="label">&#x1f534; Sell</div><div class="value" style="color:#c62828">${d.sell_count}</div></div>
        `;
    }

    /* ---------- Stock Table ---------- */
    function _stockRowHtml(s, i) {
        const stockCode = codeOf(s);
        const stockName = nameOf(s);
        const pnlCls = s.pnl >= 0 ? 'positive' : 'negative';
        const sigCls = SIG_CLS[s.signal] || 'sig-hold';
        const typeCls = 'type-' + (s.sector_type || 'cyclical');
        const mcapCls = MCAP_CLS[s.mcap] || 'mcap-mid';
        const volCls = VOL_CLS[s.volatility] || 'vol-medium';
        const upsideCls = s.upside_pct > 0 ? 'positive' : (s.upside_pct < 0 ? 'negative' : '');
        return `<tr style="cursor:pointer;" onclick="window.__searchStock && window.__searchStock('${esc(stockCode)}')">
            <td>${i + 1}</td>
            <td><strong>${esc(stockCode)}</strong><br><small style="color:#6b7280;font-weight:500;">${esc(stockName)}</small> <span class="badge-type ${typeCls}">${esc(s.sector_type)}</span></td>
            <td>${esc(s.sector)}</td>
            <td><span class="${sigCls}">${s.signal.toUpperCase()}</span></td>
            <td>${s.quantity}</td>
            <td>${fmtD(s.avg_price)}</td>
            <td>${fmtD(s.ltp)}</td>
            <td class="${pnlCls}">${fmt(s.pnl)}</td>
            <td class="${pnlCls}">${fmtP(s.pnl_pct)}</td>
            <td>${fmtD(s.allocation_pct)}%</td>
            <td>${s.pe != null ? fmtD(s.pe) : '-'}</td>
            <td>${s.pb != null ? fmtD(s.pb) : '-'}</td>
            <td>${s.roe != null ? fmtD(s.roe) : '-'}</td>
            <td>${s.debt_equity != null ? fmtD(s.debt_equity) : '-'}</td>
            <td>${s.div_yield != null ? fmtD(s.div_yield) : '-'}</td>
            <td>${esc(s.analyst_rating)}</td>
            <td>${s.target_price != null ? fmt(s.target_price) : '-'}</td>
            <td class="${upsideCls}">${s.upside_pct != null ? fmtP(s.upside_pct) : '-'}</td>
            <td><span class="mcap-badge ${mcapCls}">${esc(s.mcap)}</span></td>
            <td><span class="${volCls}">${esc(s.volatility)}</span></td>
        </tr>`;
    }

    function renderStockTable(stocks) {
        const tbody = document.getElementById('stock-tbody');
        const rows = (stocks || []).slice();
        const wrapper = tbody.closest('.table-scroll');
        if (!wrapper || rows.length <= 120) {
            tbody.innerHTML = rows.map((s, i) => _stockRowHtml(s, i)).join('');
            return;
        }

        if (!wrapper.style.maxHeight) {
            wrapper.style.maxHeight = '540px';
            wrapper.style.overflowY = 'auto';
        }

        const rowH = 44;
        const overscan = 24;

        const paint = () => {
            const viewport = wrapper.clientHeight || 540;
            const visible = Math.ceil(viewport / rowH) + overscan;
            const start = Math.max(0, Math.floor(wrapper.scrollTop / rowH) - Math.floor(overscan / 2));
            const end = Math.min(rows.length, start + visible);
            const topSpacer = start * rowH;
            const bottomSpacer = Math.max(0, (rows.length - end) * rowH);

            const html = [];
            if (topSpacer > 0) html.push(`<tr><td colspan="20" style="height:${topSpacer}px;padding:0;border:none;"></td></tr>`);
            for (let i = start; i < end; i++) html.push(_stockRowHtml(rows[i], i));
            if (bottomSpacer > 0) html.push(`<tr><td colspan="20" style="height:${bottomSpacer}px;padding:0;border:none;"></td></tr>`);
            tbody.innerHTML = html.join('');
        };

        if (!wrapper._virtualBound) {
            wrapper.addEventListener('scroll', paint, { passive: true });
            wrapper._virtualBound = true;
        }
        paint();
    }

    /* ---------- Signal Summary Chart ---------- */
    function renderSignalChart(d) {
        const el = document.getElementById('signal-summary');
        el.innerHTML = `
            <div style="display:flex;gap:12px;flex-wrap:wrap;">
                <div style="flex:1;text-align:center;padding:10px;background:#e8f5e9;border-radius:8px;">
                    <div style="font-size:28px;font-weight:800;color:#2e7d32;">${d.buy_count}</div>
                    <div style="font-size:12px;color:#2e7d32;font-weight:600;">BUY</div>
                </div>
                <div style="flex:1;text-align:center;padding:10px;background:#fff8e1;border-radius:8px;">
                    <div style="font-size:28px;font-weight:800;color:#e65100;">${d.hold_count}</div>
                    <div style="font-size:12px;color:#e65100;font-weight:600;">HOLD</div>
                </div>
                <div style="flex:1;text-align:center;padding:10px;background:#ffebee;border-radius:8px;">
                    <div style="font-size:28px;font-weight:800;color:#c62828;">${d.sell_count}</div>
                    <div style="font-size:12px;color:#c62828;font-weight:600;">SELL</div>
                </div>
            </div>
        `;
        const ctx = document.getElementById('signal-chart').getContext('2d');
        const previous = Chart.getChart(ctx.canvas);
        if (previous) previous.destroy();
        new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: ['Buy', 'Hold', 'Sell'],
                datasets: [{
                    data: [d.buy_count, d.hold_count, d.sell_count],
                    backgroundColor: ['#2e7d32', '#e65100', '#c62828'],
                    borderWidth: 2,
                    borderColor: '#fff',
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: true,
                plugins: {
                    legend: { position: 'bottom', labels: { color: '#424242', font: { size: 12 }, padding: 14 } },
                    tooltip: { callbacks: { label: item => {
                        const total = item.dataset.data.reduce((sum, value) => sum + Number(value), 0);
                        return `${item.label}: ${item.parsed} stocks (${total ? (item.parsed / total * 100).toFixed(1) : '0.0'}%)`;
                    } } }
                }
            }
        });
    }

    /* ---------- Sector Allocation Doughnut ---------- */
    function renderSectorChart(sw) {
        const ctx = document.getElementById('sector-chart').getContext('2d');
        const previous = Chart.getChart(ctx.canvas);
        if (previous) previous.destroy();
        new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: sw.map(s => s.sector),
                datasets: [{
                    data: sw.map(s => s.weight),
                    backgroundColor: sw.map((_, i) => SECTOR_COLORS[i % SECTOR_COLORS.length]),
                    borderWidth: 2,
                    borderColor: '#fff',
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: true,
                plugins: {
                    legend: { position: 'bottom', labels: { color: '#424242', font: { size: 11 } } },
                    tooltip: { callbacks: { label: ctx => `${ctx.label}: ${ctx.parsed}%` } }
                }
            }
        });
    }

    /* ---------- Key Insights Panel ---------- */
    function renderInsights(stocks) {
        const panel = document.getElementById('insights-panel');

        const topGainers = [...stocks].sort((a, b) => b.pnl_pct - a.pnl_pct).slice(0, 5);
        const topLosers = [...stocks].sort((a, b) => a.pnl_pct - b.pnl_pct).slice(0, 5);
        const highPE = stocks.filter(s => s.pe && s.pe > 50).sort((a, b) => b.pe - a.pe);
        const highDiv = stocks.filter(s => s.div_yield && s.div_yield >= 1.5).sort((a, b) => b.div_yield - a.div_yield);
        const highDebt = stocks.filter(s => s.debt_equity && s.debt_equity > 1.5);

        let html = '';

        html += `<div style="margin-bottom:14px;">
            <h4 style="font-size:13px;color:#2e7d32;margin:0 0 6px;">&#x1f4c8; Top Gainers</h4>
            ${topGainers.map(s => `<div style="display:flex;justify-content:space-between;font-size:12px;padding:3px 0;"><span style="font-weight:600;">${esc(codeOf(s))}<small style="display:block;color:#6b7280;font-weight:500;">${esc(nameOf(s))}</small></span><span class="positive">${fmtP(s.pnl_pct)}</span></div>`).join('')}
        </div>`;

        html += `<div style="margin-bottom:14px;">
            <h4 style="font-size:13px;color:#c62828;margin:0 0 6px;">&#x1f4c9; Top Losers</h4>
            ${topLosers.filter(s => s.pnl_pct < 0).map(s => `<div style="display:flex;justify-content:space-between;font-size:12px;padding:3px 0;"><span style="font-weight:600;">${esc(codeOf(s))}<small style="display:block;color:#6b7280;font-weight:500;">${esc(nameOf(s))}</small></span><span class="negative">${fmtP(s.pnl_pct)}</span></div>`).join('') || '<div style="font-size:12px;color:#888;">None</div>'}
        </div>`;

        if (highPE.length) {
            html += `<div style="margin-bottom:14px;">
                <h4 style="font-size:13px;color:#e65100;margin:0 0 6px;">&#x26a0;&#xfe0f; Expensive (PE &gt; 50)</h4>
                ${highPE.map(s => `<div style="display:flex;justify-content:space-between;font-size:12px;padding:3px 0;"><span style="font-weight:600;">${esc(codeOf(s))}<small style="display:block;color:#6b7280;font-weight:500;">${esc(nameOf(s))}</small></span><span>PE ${fmtD(s.pe)}</span></div>`).join('')}
            </div>`;
        }

        if (highDiv.length) {
            html += `<div style="margin-bottom:14px;">
                <h4 style="font-size:13px;color:#1565c0;margin:0 0 6px;">&#x1f4b0; Dividend Payers (≥1.5%)</h4>
                ${highDiv.map(s => `<div style="display:flex;justify-content:space-between;font-size:12px;padding:3px 0;"><span style="font-weight:600;">${esc(codeOf(s))}<small style="display:block;color:#6b7280;font-weight:500;">${esc(nameOf(s))}</small></span><span>${fmtD(s.div_yield)}%</span></div>`).join('')}
            </div>`;
        }

        if (highDebt.length) {
            html += `<div style="margin-bottom:14px;">
                <h4 style="font-size:13px;color:#c62828;margin:0 0 6px;">&#x1f6a8; High Debt (D/E &gt; 1.5)</h4>
                ${highDebt.map(s => `<div style="display:flex;justify-content:space-between;font-size:12px;padding:3px 0;"><span style="font-weight:600;">${esc(codeOf(s))}<small style="display:block;color:#6b7280;font-weight:500;">${esc(nameOf(s))}</small></span><span>D/E ${fmtD(s.debt_equity)}</span></div>`).join('')}
            </div>`;
        }

        panel.innerHTML = html;
    }

    /* ---------- Scenario Suggestions ---------- */
    function renderScenarios(scenarios) {
        const tabsEl = document.getElementById('scenario-tabs');
        const contentEl = document.getElementById('scenario-content');
        const order = ['conservative', 'moderate', 'aggressive'];
        const keys = order.filter(k => scenarios && scenarios[k]);

        tabsEl.innerHTML = keys.map((k, i) => {
            const labels = { conservative: '🛡️ Conservative', moderate: '⚖️ Moderate', aggressive: '🚀 Aggressive' };
            return `<button class="sa-tab${i === 0 ? ' active' : ''}" data-key="${k}">${labels[k] || k}</button>`;
        }).join('');

        function showScenario(key) {
            const sc = scenarios[key];
            let html = `<div style="font-weight:700;font-size:14px;color:#1565c0;margin-bottom:10px;">${esc(sc.label)}</div>`;
            if (sc.picks && sc.picks.length) {
                html += '<div style="border:1px solid #eee;border-radius:8px;overflow:hidden;">';
                sc.picks.forEach(p => {
                    const stockCode = p.stock_code || p.symbol;
                    const stockName = p.stock_name || stockCode;
                    html += `<div class="scn-pick"><span class="sym">${esc(stockCode)}<small style="display:block;color:#6b7280;font-weight:500;">${esc(stockName)}</small></span><span class="rsn">${esc(p.reason)}</span></div>`;
                });
                html += '</div>';
            } else {
                html += '<div style="font-size:13px;color:#888;padding:12px;">No specific picks for this scenario.</div>';
            }
            html += `<div class="scn-strategy">${esc(sc.strategy)}</div>`;
            contentEl.innerHTML = html;
        }

        tabsEl.querySelectorAll('.sa-tab').forEach(btn => {
            btn.addEventListener('click', () => {
                tabsEl.querySelectorAll('.sa-tab').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                showScenario(btn.dataset.key);
            });
        });

        if (keys.length) showScenario(keys[0]);
    }

    /* ---------- Upside Chart ---------- */
    function renderUpsideChart(stocks) {
        const filtered = stocks.filter(s => s.target_price && s.upside_pct != null);
        if (!filtered.length) return;

        const sorted = [...filtered].sort((a, b) => b.upside_pct - a.upside_pct);
        const ctx = document.getElementById('upside-chart').getContext('2d');
        const previous = Chart.getChart(ctx.canvas);
        if (previous) previous.destroy();
        new Chart(ctx, {
            type: 'bar',
            data: {
                labels: sorted.map(s => s.symbol),
                datasets: [{
                    label: 'Upside %',
                    data: sorted.map(s => s.upside_pct),
                    backgroundColor: sorted.map(s => s.upside_pct >= 0 ? 'rgba(46,125,50,0.75)' : 'rgba(198,40,40,0.75)'),
                    borderColor: sorted.map(s => s.upside_pct >= 0 ? '#2e7d32' : '#c62828'),
                    borderWidth: 1,
                    borderRadius: 4,
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                indexAxis: 'y',
                plugins: {
                    legend: { display: false },
                    tooltip: { callbacks: { label: ctx => `${ctx.parsed.x > 0 ? '+' : ''}${ctx.parsed.x.toFixed(1)}% upside` } }
                },
                scales: {
                    x: {
                        grid: { color: '#e0e0e0' },
                        title: { display: true, text: 'Upside (%)' },
                        ticks: { color: '#424242', callback: v => v + '%' },
                    },
                    y: {
                        grid: { display: false },
                        ticks: { color: '#424242', font: { size: 11, weight: '600' } },
                    }
                }
            }
        });
    }

    /* ---------- Util ---------- */
    function esc(s) {
        if (s == null) return '';
        const d = document.createElement('div');
        d.appendChild(document.createTextNode(String(s)));
        return d.innerHTML;
    }

    /* ============================================================
       SEARCH + STOCK DETAIL with TradingView + Tickertape Insights
       ============================================================ */
    let allStocks = [];
    let currentTVWidget = null;

    function initSearch() {
        const input = document.getElementById('stock-search');
        const btn = document.getElementById('search-btn');
        const sugEl = document.getElementById('search-suggestions');
        const dropdown = document.getElementById('search-dropdown');

        // Expose for table row clicks and wishlist panel
        window.__searchStock = searchStock;
        window.analyseStock = searchStock;

        // Populate suggestion chips from portfolio
        if (allStocks.length) {
            sugEl.innerHTML = allStocks.map(s =>
                `<span class="search-chip" data-sym="${esc(codeOf(s))}" title="${esc(nameOf(s))}">${esc(codeOf(s))}</span>`
            ).join('');
            sugEl.querySelectorAll('.search-chip').forEach(chip => {
                chip.addEventListener('click', () => {
                    input.value = chip.dataset.sym;
                    dropdown.classList.remove('visible');
                    searchStock(chip.dataset.sym);
                });
            });
        }

        // Autocomplete dropdown on keyup - triggers after 2 characters
        input.addEventListener('keyup', debounce(async e => {
            const query = input.value.trim().toUpperCase();
            if (query.length < 2) {
                dropdown.classList.remove('visible');
                return;
            }
            try {
                const res = await fetch('/api/zerodha/stock-search?q=' + encodeURIComponent(query));
                const json = await res.json();
                if (json.status !== 'success' || !json.data || json.data.length === 0) {
                    dropdown.innerHTML = '<div style="padding:10px 16px;color:#999;text-align:center;">No results found</div>';
                } else {
                    dropdown.innerHTML = json.data.map(stock =>
                        `<div class="dropdown-item" data-sym="${esc(stock.symbol)}">
                            <span class="dropdown-item-symbol">${esc(stock.symbol)}</span>
                            <span class="dropdown-item-name">${esc(stock.name || '')}</span>
                        </div>`
                    ).join('');
                    dropdown.querySelectorAll('.dropdown-item').forEach(item => {
                        item.addEventListener('click', () => {
                            const sym = item.dataset.sym;
                            input.value = sym;
                            dropdown.classList.remove('visible');
                            searchStock(sym);
                        });
                    });
                }
                dropdown.classList.add('visible');
            } catch (err) {
                console.error('Search error:', err);
                dropdown.classList.remove('visible');
            }
        }, 300));

        // Close dropdown on blur
        input.addEventListener('blur', () => {
            setTimeout(() => dropdown.classList.remove('visible'), 150);
        });

        btn.addEventListener('click', () => {
            const val = input.value.trim().toUpperCase();
            if (val) {
                dropdown.classList.remove('visible');
                searchStock(val);
            }
        });
        input.addEventListener('keydown', e => {
            if (e.key === 'Enter') {
                const val = input.value.trim().toUpperCase();
                if (val) {
                    dropdown.classList.remove('visible');
                    searchStock(val);
                }
            }
        });
    }

    // Simple debounce helper
    function debounce(fn, delay) {
        let timeout;
        return function (...args) {
            clearTimeout(timeout);
            timeout = setTimeout(() => fn.apply(this, args), delay);
        };
    }

    function normalizeSymbolInput(raw) {
        return String(raw || '')
            .trim()
            .toUpperCase()
            .replace(/^(NSE|BSE)\s*:\s*/i, '');
    }

    async function resolveSymbolFromInput(rawInput) {
        const normalized = normalizeSymbolInput(rawInput);
        if (!normalized) return '';

        try {
            const res = await fetch('/api/zerodha/stock-search?q=' + encodeURIComponent(normalized));
            const json = await res.json();
            const items = Array.isArray(json.data) ? json.data : [];

            if (!items.length) return normalized;

            const bySymbolExact = items.find(x => String(x.symbol || '').toUpperCase() === normalized);
            if (bySymbolExact) return String(bySymbolExact.symbol || normalized).toUpperCase();

            const byNameExact = items.find(x => String(x.name || '').toUpperCase() === normalized);
            if (byNameExact) return String(byNameExact.symbol || normalized).toUpperCase();

            const byPrefix = items.find(x => String(x.symbol || '').toUpperCase().startsWith(normalized));
            if (byPrefix) return String(byPrefix.symbol || normalized).toUpperCase();

            return String(items[0].symbol || normalized).toUpperCase();
        } catch (_) {
            return normalized;
        }
    }

    async function searchStock(symbol) {
        const resolvedSymbol = await resolveSymbolFromInput(symbol);
        if (!resolvedSymbol) return;

        const inputEl = document.getElementById('stock-search');
        if (inputEl) inputEl.value = resolvedSymbol;

        const panel = document.getElementById('stock-detail');
        panel.className = 'detail-overlay active';
        panel.innerHTML = '<div style="text-align:center;padding:40px;color:#888;">Loading analysis for <strong>' + esc(resolvedSymbol) + '</strong>...</div>';
        panel.scrollIntoView({ behavior: 'smooth', block: 'start' });

        try {
            const res = await fetch('/api/zerodha/stock-detail/' + encodeURIComponent(resolvedSymbol));
            const json = await res.json();
            if (json.status !== 'success') throw new Error(json.message || 'Not found');
            renderStockDetail(json.data);
        } catch (e) {
            panel.innerHTML = `<div class="sa-card" style="text-align:center;padding:30px;">
                <div style="font-size:40px;margin-bottom:10px;">&#x26a0;&#xfe0f;</div>
                <div style="font-size:16px;font-weight:700;color:#c62828;">${esc(e.message)}</div>
                <div style="font-size:13px;color:#888;margin-top:6px;">Try searching for a stock in your portfolio.</div>
            </div>`;
        }
    }

    function renderStockDetail(d) {
        const panel = document.getElementById('stock-detail');
        const sigCls = d.signal === 'buy' ? 'sig-buy' : (d.signal === 'sell' ? 'sig-sell' : 'sig-hold');
        const sentCls = d.sentiment === 'bullish' ? 'insight-green' : (d.sentiment === 'bearish' ? 'insight-red' : 'insight-yellow');
        const typeCls = 'type-' + (d.sector_type || 'cyclical');

        let html = '';

        // Header
        html += `<div class="sa-card" style="margin-bottom:0; border-bottom-left-radius:0; border-bottom-right-radius:0;">
            <div class="detail-header">
                <h2>${esc(d.symbol)} <span class="badge-type ${typeCls}" style="font-size:12px;">${esc(d.sector_type)}</span> <span class="${sigCls}" style="font-size:13px;">${d.signal.toUpperCase()}</span></h2>
                <button class="detail-close" id="detail-close">✕ Close</button>
            </div>
            <div style="display:flex;gap:16px;flex-wrap:wrap;font-size:13px;color:#555;">
                <span><strong>Sector:</strong> ${esc(d.sector)}</span>
                <span><strong>Market Cap:</strong> ${esc(d.mcap)}</span>
                <span><strong>Volatility:</strong> ${esc(d.volatility)}</span>
                <span><strong>Sentiment:</strong> <span class="insight-val ${sentCls}">${esc(d.sentiment.toUpperCase())}</span></span>
            </div>
        </div>`;

        // Holding info if in portfolio
        if (d.holding && d.holdings.quantity > 0) {
            const h = d.holdings;
            const pnlCls = h.profit_loss >= 0 ? 'positive' : 'negative';
            html += `<div class="sa-card" style="border-radius:0; border-top:none;">
                <div class="hold-grid">
                    <div class="hold-item"><div class="hl">Qty</div><div class="hv">${h.quantity}</div></div>
                    <div class="hold-item"><div class="hl">Avg Price</div><div class="hv">₹${h.avg_price}</div></div>
                    <div class="hold-item"><div class="hl">Current Price</div><div class="hv">₹${h.current_price}</div></div>
                    <div class="hold-item"><div class="hl">Invested</div><div class="hv">${fmt(h.invested)}</div></div>
                    <div class="hold-item"><div class="hl">Current Value</div><div class="hv ${h.current_value >= h.invested ? 'positive' : 'negative'}">${fmt(h.current_value)}</div></div>
                    <div class="hold-item"><div class="hl">P&L</div><div class="hv ${pnlCls}">${fmt(h.profit_loss)}</div></div>
                    <div class="hold-item"><div class="hl">P&L %</div><div class="hv ${pnlCls}">${h.profit_loss_pct}%</div></div>
                </div>
            </div>`;
        }

        // Tab Navigation
        html += `<div class="sa-card" style="border-radius:0; border-top:none; padding:12px 24px;">
            <div style="display:flex;gap:8px;flex-wrap:wrap;border-bottom:2px solid #e0e0e0;padding-bottom:12px;">
                <button class="tab-btn active" data-tab="overview" style="padding:8px 16px;border:none;background:none;cursor:pointer;font-weight:600;color:#1565c0;border-bottom:3px solid #1565c0;margin-bottom:-14px;">📊 Overview</button>
                <button class="tab-btn" data-tab="sentiment" style="padding:8px 16px;border:none;background:none;cursor:pointer;font-weight:600;color:#888;margin-bottom:-14px;">💡 Sentiment</button>
                <button class="tab-btn" data-tab="forecast" style="padding:8px 16px;border:none;background:none;cursor:pointer;font-weight:600;color:#888;margin-bottom:-14px;">📈 Forecast</button>
                <button class="tab-btn" data-tab="financials" style="padding:8px 16px;border:none;background:none;cursor:pointer;font-weight:600;color:#888;margin-bottom:-14px;">💰 Financials</button>
                <button class="tab-btn" data-tab="peers" style="padding:8px 16px;border:none;background:none;cursor:pointer;font-weight:600;color:#888;margin-bottom:-14px;">🏢 Peers</button>
                <button class="tab-btn" data-tab="holdings" style="padding:8px 16px;border:none;background:none;cursor:pointer;font-weight:600;color:#888;margin-bottom:-14px;">📋 Holdings</button>
                <button class="tab-btn" data-tab="events" style="padding:8px 16px;border:none;background:none;cursor:pointer;font-weight:600;color:#888;margin-bottom:-14px;">📅 Events</button>
                <button class="tab-btn" data-tab="news" style="padding:8px 16px;border:none;background:none;cursor:pointer;font-weight:600;color:#888;margin-bottom:-14px;">📰 News</button>
            </div>
        </div>`;

        // Tab Content Container
        html += `<div class="sa-card" style="border-radius:0; border-top:none; min-height:400px;" id="tab-content"></div>`;

        // Chart Section
        html += `<div style="display:grid;grid-template-columns:1fr;gap:24px;margin-top:24px;">
            <div class="sa-card">
                <h3>&#x1f4c8; Live Chart — ${esc(d.symbol)}</h3>
                <div class="tv-chart-wrap" id="tv-chart-container"></div>
            </div>
        </div>`;

        // Scenario suggestions
        if (d.scenarios) {
            html += `<div class="sa-card" style="margin-top:24px;">
                <h3>&#x1f3af; Scenario Suggestions for ${esc(d.symbol)}</h3>
                <div class="scn-cards">
                    <div class="scn-card scn-conservative"><h4>&#x1f6e1;&#xfe0f; Conservative</h4>${esc(d.scenarios.conservative)}</div>
                    <div class="scn-card scn-moderate"><h4>&#x2696;&#xfe0f; Moderate</h4>${esc(d.scenarios.moderate)}</div>
                    <div class="scn-card scn-aggressive"><h4>&#x1f680; Aggressive</h4>${esc(d.scenarios.aggressive)}</div>
                </div>
            </div>`;
        }

        panel.innerHTML = html;

        // Close button
        document.getElementById('detail-close').addEventListener('click', () => {
            panel.className = 'detail-overlay';
            panel.innerHTML = '';
        });

        // Tab switching
        const tabContainer = panel.querySelector('#tab-content');
        const tabBtns = panel.querySelectorAll('.tab-btn');
        
        tabBtns.forEach(btn => {
            btn.addEventListener('click', () => {
                tabBtns.forEach(b => {
                    b.style.color = '#888';
                    b.style.borderBottom = 'none';
                    b.style.marginBottom = '-14px';
                });
                btn.style.color = '#1565c0';
                btn.style.borderBottom = '3px solid #1565c0';
                btn.style.marginBottom = '-14px';
                renderTabContent(btn.dataset.tab, d, tabContainer);
            });
        });

        // Load overview tab by default
        renderTabContent('overview', d, tabContainer);

        // Load TradingView widget
        setTimeout(() => loadTradingViewChart(d.symbol), 100);
    }

    function renderTabContent(tab, d, container) {
        let content = '';

        if (tab === 'overview') {
            content = renderOverviewTab(d);
        } else if (tab === 'sentiment') {
            content = renderSentimentTab(d);
        } else if (tab === 'forecast') {
            content = renderForecastTab(d);
        } else if (tab === 'financials') {
            content = renderFinancialsTab(d);
        } else if (tab === 'peers') {
            content = renderPeersTab(d);
        } else if (tab === 'holdings') {
            content = renderHoldingsTab(d);
        } else if (tab === 'events') {
            content = renderEventsTab(d);
        } else if (tab === 'news') {
            content = renderNewsTab(d);
        }

        container.innerHTML = content;
    }

    function renderOverviewTab(d) {
        const ov = d.overview;
        return `
            <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:16px;">
                <div style="padding:16px;background:#f5f5f5;border-radius:8px;border-left:4px solid #1565c0;">
                    <div style="font-size:11px;color:#666;font-weight:600;text-transform:uppercase;">Current Price</div>
                    <div style="font-size:22px;font-weight:700;color:#1565c0;margin-top:4px;">₹${ov.price}</div>
                </div>
                <div style="padding:16px;background:#f5f5f5;border-radius:8px;border-left:4px solid #e65100;">
                    <div style="font-size:11px;color:#666;font-weight:600;text-transform:uppercase;">Target Price</div>
                    <div style="font-size:22px;font-weight:700;color:#e65100;margin-top:4px;">₹${ov.target_price}</div>
                </div>
                <div style="padding:16px;background:#f5f5f5;border-radius:8px;border-left:4px solid #2e7d32;">
                    <div style="font-size:11px;color:#666;font-weight:600;text-transform:uppercase;">Upside Potential</div>
                    <div style="font-size:22px;font-weight:700;color:#2e7d32;margin-top:4px;">${ov.upside}%</div>
                </div>
                <div style="padding:16px;background:#f5f5f5;border-radius:8px;border-left:4px solid #7b1fa2;">
                    <div style="font-size:11px;color:#666;font-weight:600;text-transform:uppercase;">Market Cap</div>
                    <div style="font-size:16px;font-weight:700;color:#7b1fa2;margin-top:4px;">${ov.market_cap}</div>
                </div>
            </div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:16px;">
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:12px;color:#666;margin-bottom:8px;"><strong>Sector</strong></div>
                    <div style="font-size:14px;color:#212121;">${ov.sector}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:12px;color:#666;margin-bottom:8px;"><strong>Volatility</strong></div>
                    <div style="font-size:14px;color:#212121;">${ov.volatility}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:12px;color:#666;margin-bottom:8px;"><strong>Rating</strong></div>
                    <div style="font-size:14px;color:#212121;font-weight:600;">${ov.analyst_rating}</div>
                </div>
            </div>
        `;
    }

    function renderSentimentTab(d) {
        const s = d.sentiment_data;
        return `
            <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:16px;">
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:11px;color:#888;font-weight:600;text-transform:uppercase;margin-bottom:8px;">Market Sentiment</div>
                    <div style="font-size:18px;font-weight:700;color:#${s.market_sentiment === 'BULLISH' ? '2e7d32' : (s.market_sentiment === 'BEARISH' ? 'c62828' : 'e65100')};">${s.market_sentiment}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:11px;color:#888;font-weight:600;text-transform:uppercase;margin-bottom:8px;">Analyst Rating</div>
                    <div style="font-size:16px;font-weight:700;color:#1565c0;">${s.analyst_rating}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:11px;color:#888;font-weight:600;text-transform:uppercase;margin-bottom:8px;">Price Trend</div>
                    <div style="font-size:16px;font-weight:700;color:#e65100;">${s.price_trend}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:11px;color:#888;font-weight:600;text-transform:uppercase;margin-bottom:8px;">Technical Signal</div>
                    <div style="font-size:16px;font-weight:700;color:#7b1fa2;">${s.technical_signal}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;grid-column:1/-1;">
                    <div style="font-size:11px;color:#888;font-weight:600;text-transform:uppercase;margin-bottom:8px;">Recommendation</div>
                    <div style="font-size:16px;font-weight:700;color:#1565c0;">${s.recommendation}</div>
                </div>
            </div>
        `;
    }

    function renderForecastTab(d) {
        const f = d.forecasts;
        return `
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-bottom:16px;">
                <div style="padding:16px;background:#e8f5e9;border-radius:8px;border-left:4px solid #2e7d32;">
                    <div style="font-size:11px;color:#2e7d32;font-weight:600;text-transform:uppercase;">3M Revenue Forecast</div>
                    <div style="font-size:18px;font-weight:700;color:#2e7d32;margin-top:4px;">${f.revenue_forecast}</div>
                </div>
                <div style="padding:16px;background:#fff3e0;border-radius:8px;border-left:4px solid #e65100;">
                    <div style="font-size:11px;color:#e65100;font-weight:600;text-transform:uppercase;">6M EPS Forecast</div>
                    <div style="font-size:18px;font-weight:700;color:#e65100;margin-top:4px;">${f.eps_forecast}</div>
                </div>
                <div style="padding:16px;background:#f3e5f5;border-radius:8px;border-left:4px solid #7b1fa2;">
                    <div style="font-size:11px;color:#7b1fa2;font-weight:600;text-transform:uppercase;">Target Price</div>
                    <div style="font-size:18px;font-weight:700;color:#7b1fa2;margin-top:4px;">${f.target_price}</div>
                </div>
            </div>
            <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:16px;">
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:12px;color:#888;margin-bottom:8px;"><strong>Earnings Growth</strong></div>
                    <div style="font-size:16px;font-weight:700;color:#1565c0;">${f.earnings_growth}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:12px;color:#888;margin-bottom:8px;"><strong>Revenue Growth</strong></div>
                    <div style="font-size:16px;font-weight:700;color:#1565c0;">${f.revenue_growth}</div>
                </div>
            </div>
        `;
    }

    function renderFinancialsTab(d) {
        const f = d.financial_data;
        return `
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:16px;">
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:11px;color:#888;font-weight:600;text-transform:uppercase;margin-bottom:8px;">P/E Ratio</div>
                    <div style="font-size:20px;font-weight:700;color:#1565c0;">${f.pe_ratio}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:11px;color:#888;font-weight:600;text-transform:uppercase;margin-bottom:8px;">P/B Ratio</div>
                    <div style="font-size:20px;font-weight:700;color:#7b1fa2;">${f.pb_ratio}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:11px;color:#888;font-weight:600;text-transform:uppercase;margin-bottom:8px;">ROE</div>
                    <div style="font-size:20px;font-weight:700;color:#2e7d32;">${f.roe}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:11px;color:#888;font-weight:600;text-transform:uppercase;margin-bottom:8px;">D/E Ratio</div>
                    <div style="font-size:20px;font-weight:700;color:#e65100;">${f.debt_to_equity}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:11px;color:#888;font-weight:600;text-transform:uppercase;margin-bottom:8px;">Dividend Yield</div>
                    <div style="font-size:20px;font-weight:700;color:#1565c0;">${f.dividend_yield}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:11px;color:#888;font-weight:600;text-transform:uppercase;margin-bottom:8px;">EV/EBITDA</div>
                    <div style="font-size:20px;font-weight:700;color:#7b1fa2;">${f.ev_ebitda}</div>
                </div>
            </div>
        `;
    }

    function renderPeersTab(d) {
        const peers = d.peers || [];
        if (peers.length === 0) {
            return `<div style="text-align:center;padding:40px;color:#888;">No peers data available</div>`;
        }
        return `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;">
            ${peers.map(p => `<div style="padding:12px;border:1px solid #e0e0e0;border-radius:8px;text-align:center;cursor:pointer;transition:all 0.2s;" onmouseover="this.style.background='#f5f5f5';this.style.borderColor='#1565c0'" onmouseout="this.style.background='white';this.style.borderColor='#e0e0e0';" onclick="window.__searchStock && window.__searchStock('${esc(p)}')">
                <div style="font-weight:700;color:#1565c0;font-size:16px;">${esc(p)}</div>
                <div style="font-size:12px;color:#888;margin-top:4px;">Click to analyze</div>
            </div>`).join('')}
        </div>`;
    }

    function renderHoldingsTab(d) {
        const h = d.holdings;
        if (h.quantity === 0) {
            return `<div style="text-align:center;padding:40px;color:#888;">Not in your portfolio</div>`;
        }
        const pnlCls = h.profit_loss >= 0 ? 'positive' : 'negative';
        return `
            <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:16px;">
                <div style="padding:16px;background:#f5f5f5;border-radius:8px;">
                    <div style="font-size:11px;color:#666;font-weight:600;text-transform:uppercase;">Quantity</div>
                    <div style="font-size:22px;font-weight:700;color:#1565c0;margin-top:4px;">${h.quantity}</div>
                </div>
                <div style="padding:16px;background:#f5f5f5;border-radius:8px;">
                    <div style="font-size:11px;color:#666;font-weight:600;text-transform:uppercase;">Avg Price</div>
                    <div style="font-size:22px;font-weight:700;color:#1565c0;margin-top:4px;">₹${h.avg_price}</div>
                </div>
                <div style="padding:16px;background:#f5f5f5;border-radius:8px;">
                    <div style="font-size:11px;color:#666;font-weight:600;text-transform:uppercase;">Current Price</div>
                    <div style="font-size:22px;font-weight:700;color:#1565c0;margin-top:4px;">₹${h.current_price}</div>
                </div>
                <div style="padding:16px;background:#f5f5f5;border-radius:8px;">
                    <div style="font-size:11px;color:#666;font-weight:600;text-transform:uppercase;">P&L %</div>
                    <div style="font-size:22px;font-weight:700;color:#${pnlCls === 'positive' ? '2e7d32' : 'c62828'};margin-top:4px;">${h.profit_loss_pct}%</div>
                </div>
            </div>
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:16px;">
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:12px;color:#888;margin-bottom:8px;"><strong>Invested</strong></div>
                    <div style="font-size:18px;font-weight:700;color:#1565c0;">₹${fmt(h.invested)}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:12px;color:#888;margin-bottom:8px;"><strong>Current Value</strong></div>
                    <div style="font-size:18px;font-weight:700;color:#1565c0;">₹${fmt(h.current_value)}</div>
                </div>
                <div style="padding:16px;border:1px solid #e0e0e0;border-radius:8px;">
                    <div style="font-size:12px;color:#888;margin-bottom:8px;"><strong>P&L</strong></div>
                    <div style="font-size:18px;font-weight:700;color:#${pnlCls === 'positive' ? '2e7d32' : 'c62828'};margin-top:4px;">₹${fmt(h.profit_loss)}</div>
                </div>
            </div>
        `;
    }

    function renderEventsTab(d) {
        const events = d.events || [];
        return `<div style="display:flex;flex-direction:column;gap:12px;">
            ${events.map(e => `<div style="padding:14px;border-left:4px solid #1565c0;background:#f9f9f9;border-radius:6px;">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
                    <strong style="color:#1565c0;">${esc(e.event)}</strong>
                    <span style="font-size:12px;color:#888;background:#e0e0e0;padding:2px 8px;border-radius:4px;">${esc(e.date)}</span>
                </div>
                <div style="font-size:12px;color:#666;">Impact: <span style="color:#${e.impact === 'positive' ? '2e7d32' : (e.impact === 'negative' ? 'c62828' : 'e65100')};">${esc(e.impact)}</span></div>
            </div>`).join('')}
        </div>`;
    }

    function renderNewsTab(d) {
        const news = d.news || [];
        return `<div style="display:flex;flex-direction:column;gap:12px;">
            ${news.map(n => `<div style="padding:14px;border:1px solid #e0e0e0;border-radius:6px;background:#f9f9f9;">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:6px;">
                    <strong style="color:#1565c0;font-size:14px;">${esc(n.headline)}</strong>
                    <span style="font-size:11px;color:#999;white-space:nowrap;">${esc(n.date)}</span>
                </div>
                <div style="font-size:12px;color:#666;display:flex;justify-content:space-between;">
                    <span>📰 ${esc(n.source)}</span>
                </div>
            </div>`).join('')}
        </div>`;
    }

    function loadTradingViewChart(symbol) {
        const container = document.getElementById('tv-chart-container');
        if (!container) return;

        // Normalize symbol and map common variants for TradingView
        const baseSymbol = String(symbol || '')
            .toUpperCase()
            .replace(/^(NSE|BSE)\s*:\s*/i, '')
            .replace(/\s+/g, '')
            .replace(/[^A-Z0-9&-]/g, '');

        const tvSymbol = 'NSE:' + baseSymbol.replace(/[-&]/g, '_');

        // Use iframe embed — always loads the correct symbol, no JS state issues
        container.innerHTML =
            '<iframe ' +
            '  id="tv-iframe" ' +
            '  src="https://www.tradingview.com/widgetembed/?frameElementId=tv-iframe' +
            '&symbol=' + encodeURIComponent(tvSymbol) +
            '&interval=D' +
            '&hidesidetoolbar=0' +
            '&hidetoptoolbar=0' +
            '&symboledit=1' +
            '&saveimage=1' +
            '&toolbarbg=f1f3f6' +
            '&studies=RSI%40tv-basicstudies%1EMASimple%40tv-basicstudies' +
            '&theme=light' +
            '&style=1' +
            '&timezone=Asia%2FKolkata' +
            '&withdateranges=1' +
            '&showpopupbutton=1" ' +
            '  style="width:100%;height:420px;border:none;border-radius:8px;" ' +
            '  allowtransparency="true" scrolling="no" allowfullscreen>' +
            '</iframe>';
    }

    document.addEventListener('DOMContentLoaded', init);
})();
