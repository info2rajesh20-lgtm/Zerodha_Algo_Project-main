// Sector Analysis – color-coded charts & tables
(function () {
    'use strict';

    // ---- Sector-type color palette ----
    // Blue=defensive, Purple=growth, Grey=cyclical, Teal=strategic
    const TYPE_COLORS = {
        defensive: { bg: '#1565c0', bgAlpha: 'rgba(21,101,192,0.12)', label: 'Defensive' },
        growth:    { bg: '#7b1fa2', bgAlpha: 'rgba(123,31,162,0.12)', label: 'Growth' },
        cyclical:  { bg: '#455a64', bgAlpha: 'rgba(69,90,100,0.12)',  label: 'Cyclical' },
        strategic: { bg: '#00796b', bgAlpha: 'rgba(0,121,107,0.12)',  label: 'Strategic' },
    };

    // Risk-level colors: Green=low, Yellow=moderate, Red=high
    const RISK_COLORS = {
        low:      { bg: 'rgba(56,142,60,0.12)',   color: '#2e7d32', label: 'Low' },
        moderate: { bg: 'rgba(245,124,0,0.12)',    color: '#e65100', label: 'Moderate' },
        high:     { bg: 'rgba(211,47,47,0.12)',    color: '#c62828', label: 'High' },
    };

    // P&L colors
    const PNL_POS = '#2e7d32';   // dark green
    const PNL_NEG = '#c62828';   // dark red
    const PNL_NEU = '#e65100';   // dark orange

    // Per-sector chart colors (keyed by type with unique shades per sector)
    const SECTOR_SHADES = {
        defensive: ['#1565c0', '#1976d2', '#1e88e5', '#2196f3', '#0d47a1'],
        growth:    ['#7b1fa2', '#8e24aa', '#9c27b0', '#ab47bc', '#6a1b9a'],
        cyclical:  ['#455a64', '#546e7a', '#607d8b', '#37474f', '#78909c'],
        strategic: ['#00796b', '#00897b', '#009688', '#00695c', '#26a69a'],
    };
    // Counter per type to rotate shades
    const _shadeIdx = { defensive: 0, growth: 0, cyclical: 0, strategic: 0 };

    function getSectorColor(sectorType) {
        const t = sectorType || 'cyclical';
        const shades = SECTOR_SHADES[t] || SECTOR_SHADES.cyclical;
        const idx = (_shadeIdx[t] || 0) % shades.length;
        _shadeIdx[t] = idx + 1;
        return shades[idx];
    }

    function resetShadeCounters() {
        Object.keys(_shadeIdx).forEach(k => _shadeIdx[k] = 0);
    }

    let _data = null;
    let _allocChart = null;
    let _scenarioChart = null;
    let _activeScenario = 'conservative';
    const CACHE_KEY = 'sector-analysis:payload:v1';

    // ---- helpers ----
    const fmt = v => '₹' + Number(v).toLocaleString('en-IN', { maximumFractionDigits: 0 });
    const pct = v => (v >= 0 ? '+' : '') + v.toFixed(2) + '%';
    const codeOf = s => (s && (s.stock_code || s.symbol)) ? String(s.stock_code || s.symbol) : '';
    const nameOf = s => (s && (s.stock_name || s.name)) ? String(s.stock_name || s.name) : codeOf(s);

    function pnlColor(val) {
        if (Math.abs(val) < 0.5) return PNL_NEU;
        return val >= 0 ? PNL_POS : PNL_NEG;
    }

    function pnlClass(val) {
        if (Math.abs(val) < 0.5) return 'neutral';
        return val >= 0 ? 'positive' : 'negative';
    }

    function typeBadge(type) {
        const t = TYPE_COLORS[type] || TYPE_COLORS.cyclical;
        return `<span class="badge-type" style="background:${t.bgAlpha};color:${t.bg};">${t.label}</span>`;
    }

    function riskBadge(level) {
        const r = RISK_COLORS[level] || RISK_COLORS.moderate;
        return `<span class="badge-risk" style="background:${r.bg};color:${r.color};">${r.label}</span>`;
    }

    // ---- init ----
    document.addEventListener('DOMContentLoaded', load);

    function sortedSectors() {
        const rank = { overexposed: 0, balanced: 1, underexposed: 2 };
        return (_data?.sectors || []).slice().sort((a, b) => {
            const ra = rank[a.exposure] ?? 9;
            const rb = rank[b.exposure] ?? 9;
            if (ra !== rb) return ra - rb;
            return String(a.sector || '').localeCompare(String(b.sector || ''));
        });
    }

    async function load() {
        let hydrated = false;
        try {
            const raw = sessionStorage.getItem(CACHE_KEY);
            if (raw) {
                const cached = JSON.parse(raw);
                if (cached && cached.data) {
                    _data = cached.data;
                    renderKPIs();
                    renderSectorTable();
                    renderAllocChart();
                    renderRiskTable();
                    renderScenario(_activeScenario);
                    renderScenarioChart();
                    bindTabs();
                    hydrated = true;
                }
            }
        } catch (_) {}

        try {
            const res = await fetch('/api/zerodha/sector-analysis');
            const json = await res.json();
            if (json.status !== 'success') { showError(json.message); return; }
            _data = json.data;
            try {
                sessionStorage.setItem(CACHE_KEY, JSON.stringify({ ts: Date.now(), data: _data }));
            } catch (_) {}
            renderKPIs();
            renderSectorTable();
            renderAllocChart();
            renderRiskTable();
            renderScenario(_activeScenario);
            renderScenarioChart();
            bindTabs();
        } catch (e) {
            if (!hydrated) showError(e.message);
        }
    }

    function showError(msg) {
        document.getElementById('sector-tbody').innerHTML =
            '<tr><td colspan="8" style="text-align:center;color:#f44336;">Error: ' + msg + '</td></tr>';
    }

    // ---- KPIs ----
    function renderKPIs() {
        const d = _data;
        const inProfit = d.total_current >= d.total_invested;
        const investedEl = document.getElementById('kpi-invested');
        investedEl.textContent = fmt(d.total_invested);
        investedEl.style.color = inProfit ? PNL_POS : PNL_NEG;
        const currentEl = document.getElementById('kpi-current');
        currentEl.textContent = fmt(d.total_current);
        currentEl.style.color = inProfit ? PNL_POS : PNL_NEG;
        const pnlEl = document.getElementById('kpi-pnl');
        pnlEl.textContent = fmt(d.total_pnl);
        pnlEl.style.color = pnlColor(d.total_pnl);
        const pnlPctVal = d.total_invested ? (d.total_pnl / d.total_invested * 100) : 0;
        const pnlPctEl = document.getElementById('kpi-pnl-pct');
        pnlPctEl.textContent = pct(pnlPctVal);
        pnlPctEl.style.color = pnlColor(pnlPctVal);
        document.getElementById('kpi-sectors').textContent = d.sectors.length;
        document.getElementById('kpi-over').textContent = d.sectors.filter(s => s.exposure === 'overexposed').length;
        document.getElementById('kpi-under').textContent = d.sectors.filter(s => s.exposure === 'underexposed').length;

        // Type breakdown
        const typeCount = { defensive: 0, growth: 0, cyclical: 0, strategic: 0 };
        d.sectors.forEach(s => { typeCount[s.sector_type] = (typeCount[s.sector_type] || 0) + 1; });
        const typeSummaryEl = document.getElementById('kpi-types');
        if (typeSummaryEl) {
            typeSummaryEl.innerHTML = Object.entries(typeCount)
                .filter(([, c]) => c > 0)
                .map(([t, c]) => {
                    const tc = TYPE_COLORS[t];
                    return `<span style="color:${tc.bg};font-weight:600;">${c}</span> ${tc.label}`;
                }).join(' &nbsp;|&nbsp; ');
        }
    }

    // ---- Sector overview table (with Type + color P&L) ----
    function renderSectorTable() {
        const tbody = document.getElementById('sector-tbody');
        let html = '';
        sortedSectors().forEach(s => {
            const tc = TYPE_COLORS[s.sector_type] || TYPE_COLORS.cyclical;
            const expBadge = s.exposure === 'overexposed'
                ? '<span class="badge badge-over">Over</span>'
                : s.exposure === 'underexposed'
                    ? '<span class="badge badge-under">Under</span>'
                    : '<span class="badge badge-ok">OK</span>';
            const rowClass = s.exposure === 'overexposed' ? 'row-over' : s.exposure === 'underexposed' ? 'row-under' : '';

            // Stock chips with individual P&L coloring
            const chips = s.stocks.map(st => {
                const c = pnlColor(st.pnl);
                const stockCode = codeOf(st);
                const stockName = nameOf(st);
                return `<span class="stock-chip" style="border-left:3px solid ${c};" title="${stockCode} - ${stockName}: ${fmt(st.pnl)} (${pct(st.pnl_pct)})">${stockCode}</span>`;
            }).join('');

            html += `<tr class="${rowClass}">
                <td>
                    <div style="display:flex;align-items:center;gap:8px;">
                        <span class="sector-dot" style="background:${tc.bg};"></span>
                        <div>
                            <strong>${s.sector}</strong>
                            <div class="stock-chips">${chips}</div>
                        </div>
                    </div>
                </td>
                <td>${typeBadge(s.sector_type)}</td>
                <td><strong>${s.allocation_pct.toFixed(1)}%</strong></td>
                <td>${fmt(s.invested)}</td>
                <td>${fmt(s.current_value)}</td>
                <td style="color:${pnlColor(s.pnl)};font-weight:600;">${fmt(s.pnl)} <span style="font-weight:400;font-size:11px;">(${pct(s.pnl_pct)})</span></td>
                <td>${s.suggested_min}–${s.suggested_max}%</td>
                <td>${expBadge}</td>
            </tr>`;
        });
        tbody.innerHTML = html;
    }

    // ---- Allocation doughnut chart (colored by sector type) ----
    function renderAllocChart() {
        resetShadeCounters();
        const ctx = document.getElementById('alloc-chart').getContext('2d');
        const labels = _data.sectors.map(s => s.sector);
        const values = _data.sectors.map(s => s.allocation_pct);
        const bgColors = _data.sectors.map(s => getSectorColor(s.sector_type));

        if (_allocChart) _allocChart.destroy();
        _allocChart = new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels,
                datasets: [{
                    data: values,
                    backgroundColor: bgColors,
                    borderWidth: 2,
                    borderColor: '#ffffff',
                    hoverOffset: 10,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: true,
                cutout: '58%',
                plugins: {
                    legend: {
                        position: 'right',
                        labels: {
                            color: '#424242',
                            font: { size: 11 },
                            padding: 10,
                            boxWidth: 14,
                            generateLabels: chart => {
                                const data = chart.data;
                                return data.labels.map((label, i) => ({
                                    text: `${label} (${data.datasets[0].data[i].toFixed(1)}%)`,
                                    fillStyle: data.datasets[0].backgroundColor[i],
                                    strokeStyle: 'transparent',
                                    index: i,
                                }));
                            }
                        },
                    },
                    tooltip: {
                        callbacks: {
                            label: ctx => {
                                const s = _data.sectors[ctx.dataIndex];
                                return [
                                    `${ctx.label}: ${ctx.parsed.toFixed(1)}%`,
                                    `Type: ${TYPE_COLORS[s.sector_type]?.label || '-'}`,
                                    `P&L: ${fmt(s.pnl)} (${pct(s.pnl_pct)})`,
                                ];
                            },
                        },
                    },
                },
            },
        });
    }

    // ---- Growth Drivers & Risk table (with Type badge + Risk badge) ----
    function renderRiskTable() {
        const tbody = document.getElementById('risk-tbody');
        let html = '';
        sortedSectors().forEach(s => {
            const chips = s.stocks.map(st => {
                const c = pnlColor(st.pnl);
                const stockCode = codeOf(st);
                const stockName = nameOf(st);
                return `<span class="stock-chip" style="border-left:3px solid ${c};" title="${stockCode} - ${stockName}">${stockCode}</span>`;
            }).join('');

            html += `<tr>
                <td>
                    <div style="display:flex;align-items:center;gap:8px;">
                        <span class="sector-dot" style="background:${(TYPE_COLORS[s.sector_type] || TYPE_COLORS.cyclical).bg};"></span>
                        <strong>${s.sector}</strong>
                    </div>
                </td>
                <td>${typeBadge(s.sector_type)}</td>
                <td>${riskBadge(s.risk_level)}</td>
                <td><div class="stock-chips">${chips}</div></td>
                <td style="font-size:12px;line-height:1.5;max-width:260px;">${s.growth_drivers}</td>
                <td style="font-size:12px;line-height:1.5;max-width:260px;">${s.risks}</td>
            </tr>`;
        });
        tbody.innerHTML = html;
    }

    // ---- Scenario rebalancing table ----
    function renderScenario(profile) {
        _activeScenario = profile;
        const targets = _data.scenarios[profile] || {};
        const tbody = document.getElementById('scenario-tbody');
        let html = '';
        sortedSectors().forEach(s => {
            const tc = TYPE_COLORS[s.sector_type] || TYPE_COLORS.cyclical;
            const target = targets[s.sector] || 0;
            const diff = target - s.allocation_pct;
            let action;
            if (Math.abs(diff) < 0.5) {
                action = '<span style="color:#ff9800;">Hold</span>';
            } else if (diff > 0) {
                action = `<span style="color:${PNL_POS};">+${diff.toFixed(1)}% (Buy)</span>`;
            } else {
                action = `<span style="color:${PNL_NEG};">${diff.toFixed(1)}% (Reduce)</span>`;
            }
            const maxBar = 35;
            const curW = Math.min(s.allocation_pct, maxBar);
            const tgtW = Math.min(target, maxBar);
            html += `<tr>
                <td>
                    <div style="display:flex;align-items:center;gap:6px;">
                        <span class="sector-dot" style="background:${tc.bg};width:8px;height:8px;"></span>
                        <strong>${s.sector}</strong>
                    </div>
                </td>
                <td>${s.allocation_pct.toFixed(1)}%</td>
                <td>${target.toFixed(1)}%</td>
                <td>${action}</td>
                <td>
                    <div style="display:flex;flex-direction:column;gap:3px;">
                        <div style="display:flex;align-items:center;gap:6px;">
                            <span style="font-size:10px;width:32px;color:var(--text-secondary);">Now</span>
                            <span class="scn-bar scn-bar-cur" style="width:${curW * 3}px;"></span>
                        </div>
                        <div style="display:flex;align-items:center;gap:6px;">
                            <span style="font-size:10px;width:32px;color:var(--text-secondary);">Target</span>
                            <span class="scn-bar" style="width:${tgtW * 3}px;background:${tc.bg};"></span>
                        </div>
                    </div>
                </td>
            </tr>`;
        });
        tbody.innerHTML = html;
    }

    // ---- Scenario comparison bar chart ----
    function renderScenarioChart() {
        const ctx = document.getElementById('scenario-chart').getContext('2d');
        const sectors = sortedSectors();
        const labels = sectors.map(s => s.sector);
        const current = sectors.map(s => s.allocation_pct);
        if (_scenarioChart) _scenarioChart.destroy();
        _scenarioChart = new Chart(ctx, {
            type: 'bar',
            data: {
                labels,
                datasets: [
                    { label: 'Current', data: current, backgroundColor: 'rgba(0,0,0,0.20)', borderRadius: 3 },
                    { label: 'Conservative', data: labels.map(l => (_data.scenarios.conservative[l] || 0)), backgroundColor: 'rgba(46,125,50,0.65)', borderRadius: 3 },
                    { label: 'Moderate', data: labels.map(l => (_data.scenarios.moderate[l] || 0)), backgroundColor: 'rgba(21,101,192,0.65)', borderRadius: 3 },
                    { label: 'Aggressive', data: labels.map(l => (_data.scenarios.aggressive[l] || 0)), backgroundColor: 'rgba(198,40,40,0.65)', borderRadius: 3 },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                indexAxis: 'y',
                scales: {
                    x: { grid: { color: 'rgba(0,0,0,0.08)' }, title: { display: true, text: 'Allocation (%)' }, ticks: { color: '#424242', callback: v => v + '%' } },
                    y: { grid: { display: false }, ticks: { color: '#424242', font: { size: 11 } } },
                },
                plugins: {
                    legend: { position: 'top', labels: { color: '#424242', font: { size: 11 }, boxWidth: 14, padding: 12 } },
                    tooltip: { callbacks: { label: ctx => `${ctx.dataset.label}: ${ctx.parsed.x.toFixed(1)}%` } },
                },
            },
        });
    }

    // ---- Tab binding ----
    function bindTabs() {
        document.querySelectorAll('.sa-tab').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('.sa-tab').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                renderScenario(btn.dataset.scenario);
            });
        });
    }
})();
