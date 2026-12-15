/**
 * Watchlist Sidebar Manager
 * Manages up to 7 custom watchlists with named groups and color-coded live prices.
 * All data is stored on the server in data/watchlists.json via CRUD API.
 */
(function () {
    'use strict';

    // ---------------------------------------------------------------
    // State
    // ---------------------------------------------------------------
    let _watchlists = [];        // [{id, name, groups:[{id, name, stocks:[]}]}]
    let _activeIdx  = 0;         // which watchlist tab is selected
    let _prices     = {};        // {SYMBOL: {ltp, change_pct}}
    let _openGroups = {};        // {gid: bool}  expanded state
    let _names      = {};        // {SYM: 'Company Name'} from autocomplete/cache
    let _filter     = 'all';     // 'all' | 'gainers' | 'losers' | 'neutral'
    let _collapsed  = false;     // sidebar expanded by default for dual-panel layout
    let _priceTimer = null;
    let _acTimer    = null;      // autocomplete debounce handle

    const BASE = '/api/watchlist';

    // ---------------------------------------------------------------
    // DOM helpers
    // ---------------------------------------------------------------
    const $ = (id) => document.getElementById(id);

    function esc(s) {
        return String(s)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    // ---------------------------------------------------------------
    // API helpers
    // ---------------------------------------------------------------
    function api(path, method, body) {
        const opts = { method: method || 'GET', headers: {} };
        if (body !== undefined) {
            opts.headers['Content-Type'] = 'application/json';
            opts.body = JSON.stringify(body);
        }
        return fetch(BASE + path, opts).then(r => r.json());
    }

    // ---------------------------------------------------------------
    // Collect all unique symbols across all groups in active watchlist
    // ---------------------------------------------------------------
    function _allSymbols() {
        const wl = _watchlists[_activeIdx];
        if (!wl) return [];
        const set = new Set();
        (wl.groups || []).forEach(g => (g.stocks || []).forEach(s => set.add(s)));
        return Array.from(set);
    }

    // ---------------------------------------------------------------
    // Load watchlists from server
    // ---------------------------------------------------------------
    function load() {
        api('').then(d => {
            _watchlists = Array.isArray(d.data) ? d.data : [];
            if (_activeIdx >= _watchlists.length) _activeIdx = Math.max(0, _watchlists.length - 1);
            // Seed name cache from stored stockNames
            _watchlists.forEach(wl => Object.assign(_names, wl.stockNames || {}));
            render();
            if (_watchlists.length) refreshPrices();
        }).catch(() => {
            _renderBody('<div class="wl-empty"><div class="wl-empty-icon">⚠️</div><div>Failed to load watchlists</div></div>');
        });
    }

    // ---------------------------------------------------------------
    // Refresh live prices for the active watchlist symbols
    // ---------------------------------------------------------------
    function refreshPrices() {
        const syms = _allSymbols();
        if (!syms.length) return;
        fetch('/api/watchlist/prices?symbols=' + syms.join(','))
            .then(r => r.json())
            .then(d => {
                if (d.status === 'success') {
                    Object.assign(_prices, d.data || {});
                    _renderGroupsArea();
                }
            })
            .catch(() => { /* silently ignore */ });
    }

    // ---------------------------------------------------------------
    // Start / restart auto-refresh timer (every 30 s)
    // ---------------------------------------------------------------
    function _startTimer() {
        if (_priceTimer) clearInterval(_priceTimer);
        _priceTimer = setInterval(refreshPrices, 30000);
    }

    // ---------------------------------------------------------------
    // Render everything
    // ---------------------------------------------------------------
    function render() {
        _renderTabs();
        _renderGroupsArea();
        _startTimer();
    }

    function _renderTabs() {
        const bar = $('wl-tab-bar');
        if (!bar) return;
        if (!_watchlists.length) {
            bar.innerHTML = '';
            return;
        }
        bar.innerHTML = _watchlists.map((wl, i) =>
            `<button class="wl-tab-btn${i === _activeIdx ? ' active' : ''}"
                onclick="WL.switchTab(${i})"
                ondblclick="WL.renameWatchlist(${i})"
                oncontextmenu="event.preventDefault();WL.deleteWatchlistByIdx(${i})"
                title="Double-click to rename · Right-click to delete">${esc(wl.name)}</button>`
        ).join('');
    }

    function _renderBody(html) {
        const body = $('wl-sidebar-body');
        if (body) body.innerHTML = html;
    }

    // Quick-filter tab bar HTML
    function _filterBarHtml() {
        return '<div class="wl-filter-bar">' + [
            ['all',     'All',    'Show all stocks'],
            ['gainers', '🟢 Up',  'Gainers only'],
            ['losers',  '🔴 Down','Losers only'],
            ['neutral', '🟡 Flat','Flat stocks'],
        ].map(([k, l, t]) =>
            `<button class="wl-filter-btn${_filter === k ? ' active' : ''}" onclick="WL.setFilter('${k}')" title="${t}">${l}</button>`
        ).join('') + '</div>';
    }

    // Map sector/group name to a brand colour
    function _sectorColor(name) {
        const n = (name || '').toLowerCase();
        if (/bank|fin|nbfc|credit/.test(n))  return '#1565c0';
        if (/it|tech|software|info/.test(n))  return '#00838f';
        if (/pharma|health|medic/.test(n))    return '#558b2f';
        if (/fmcg|consumer|food|bev/.test(n)) return '#f57f17';
        if (/auto|motor|vehicle/.test(n))     return '#6a1b9a';
        if (/defence|defenc|aero/.test(n))    return '#c62828';
        if (/infra|construct|cement/.test(n)) return '#4e342e';
        if (/energy|power|oil|gas/.test(n))   return '#e65100';
        if (/metal|steel|mining/.test(n))     return '#37474f';
        return '#546e7a';
    }

    function _renderGroupsArea() {
        const body = $('wl-sidebar-body');
        if (!body) return;

        const wl = _watchlists[_activeIdx];
        if (!wl) {
            body.innerHTML = '<div class="wl-empty"><div class="wl-empty-icon">📋</div><div>No watchlists yet.<br>Click <strong>+ Watchlist</strong> below.</div></div>';
            return;
        }

        const groups = wl.groups || [];
        if (!groups.length) {
            body.innerHTML = _filterBarHtml() + '<div class="wl-empty"><div class="wl-empty-icon">📁</div><div>No groups yet.<br>Click <strong>+ Group</strong> below.</div></div>';
            return;
        }

        body.innerHTML = _filterBarHtml() + groups.map(g => _renderGroup(wl.id, g)).join('');
    }

    function _renderGroup(wlId, g) {
        const open   = _openGroups[g.id] !== false;
        const stocks = g.stocks || [];
        const sColor = _sectorColor(g.name);

        // Apply quick filter
        let visible = stocks;
        if (_filter !== 'all') {
            visible = stocks.filter(sym => {
                const p = _prices[sym];
                if (!p) return _filter === 'neutral';
                if (_filter === 'gainers') return p.change_pct > 0.05;
                if (_filter === 'losers')  return p.change_pct < -0.05;
                return Math.abs(p.change_pct) <= 0.05;
            });
        }

        const scenario  = _computeScenario(stocks);
        const stockRows = visible.map(sym => _renderStockRow(wlId, g.id, sym)).join('');
        const emptyMsg  = visible.length === 0 && stocks.length > 0
            ? '<div class="wl-filter-empty">No stocks match this filter</div>' : '';

        return `<div class="wl-group" id="wg-${esc(g.id)}">
  <div class="wl-group-header" onclick="WL.toggleGroup('${esc(g.id)}')">
    <span class="wl-group-arrow${open ? ' open' : ''}">&#x25B6;</span>
    <span class="wl-sector-dot" style="background:${sColor}" title="${esc(g.name)} sector"></span>
    <span class="wl-group-name" title="${esc(g.name)}">${esc(g.name)}</span>
    <span class="wl-group-count">${stocks.length}</span>
    <span class="wl-group-actions" onclick="event.stopPropagation()">
      <button class="wl-group-action-btn" title="Rename" onclick="WL.renameGroup('${esc(wlId)}','${esc(g.id)}')">✏️</button>
      <button class="wl-group-action-btn" title="Delete" onclick="WL.deleteGroup('${esc(wlId)}','${esc(g.id)}')">🗑️</button>
    </span>
  </div>
  <div class="wl-group-body${open ? ' open' : ''}" id="wgb-${esc(g.id)}">
    ${scenario ? `<div class="wl-scenario ${scenario.cls}"><div class="wl-scenario-title">${esc(scenario.label)}</div><div class="wl-scenario-body">${esc(scenario.text)}</div></div>` : ''}
    ${stockRows}${emptyMsg}
    <div class="wl-add-stock-row">
      <div class="wl-ac-wrapper">
        <input class="wl-add-stock-input" id="wl-add-inp-${esc(g.id)}"
               placeholder="Search symbol…" maxlength="30" autocomplete="off"
               oninput="WL._acInput('${esc(wlId)}','${esc(g.id)}',this)"
               onkeydown="WL._acKeydown(event,'${esc(wlId)}','${esc(g.id)}',this)">
        <div class="wl-ac-dropdown" id="wl-ac-dd-${esc(g.id)}" style="display:none;"></div>
      </div>
      <button class="wl-add-stock-btn" onclick="WL._commitInput('${esc(wlId)}','${esc(g.id)}')">+</button>
    </div>
  </div>
</div>`;
    }

    function _renderStockRow(wlId, gid, sym) {
        const p   = _prices[sym];
        const nm  = _names[sym] || '';
        const ltp = p ? '₹' + p.ltp.toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2}) : '---';
        let signal = 'neutral', chgPct = '±0.00%', chgAbs = '';
        if (p) {
            const chg = p.change_pct || 0;
            signal = chg > 0.05 ? 'positive' : chg < -0.05 ? 'negative' : 'neutral';
            chgPct = (chg >= 0 ? '+' : '') + chg.toFixed(2) + '%';
            if (p.change_abs !== undefined)
                chgAbs = (p.change_abs >= 0 ? '+' : '') + '₹' + Math.abs(p.change_abs).toFixed(2);
        }
        return `<div class="wl-stock-row" title="${esc(sym)}${nm ? ' · ' + nm : ''}" onclick="WL.goToStock('${esc(sym)}')">
  <span class="wl-signal-dot ${signal}"></span>
  <div class="wl-stock-info">
    <div class="wl-stock-symbol">${esc(sym)}</div>
    ${nm ? `<div class="wl-stock-name">${esc(nm)}</div>` : ''}
  </div>
  <div class="wl-stock-price">
    <div class="wl-stock-ltp">${ltp}</div>
    <div class="wl-stock-chg ${signal}">${chgPct}${chgAbs ? ` <span class="wl-chg-abs">${esc(chgAbs)}</span>` : ''}</div>
  </div>
  <button class="wl-stock-del" title="Remove"
    onclick="event.stopPropagation();WL.removeStock('${esc(wlId)}','${esc(gid)}','${esc(sym)}')">✕</button>
</div>`;
    }

    // ---------------------------------------------------------------
    // Scenario insight computation
    // ---------------------------------------------------------------
    function _computeScenario(stocks) {
        if (!stocks.length) return null;
        let pos = 0, neg = 0;
        let topGSym = null, topGChg = -Infinity, topLSym = null, topLChg = Infinity;
        stocks.forEach(sym => {
            const p = _prices[sym];
            if (!p) return;
            if (p.change_pct > 0.05) {
                pos++;
                if (p.change_pct > topGChg) { topGChg = p.change_pct; topGSym = sym; }
            } else if (p.change_pct < -0.05) {
                neg++;
                if (p.change_pct < topLChg) { topLChg = p.change_pct; topLSym = sym; }
            }
        });
        const flat = stocks.length - pos - neg, total = stocks.length;
        if (pos / total >= 0.6) {
            let text = `${pos}↑ ${neg}↓ ${flat}→ of ${total}.`;
            if (topGSym) text += ` Leader: ${topGSym} +${topGChg.toFixed(2)}%.`;
            text += ' Strong momentum — consider adding on dips.';
            return { cls: 'aggressive', label: '🚀 Aggressive', text };
        } else if (neg / total >= 0.6) {
            let text = `${neg}↓ ${pos}↑ ${flat}→ of ${total}.`;
            if (topLSym) text += ` Worst: ${topLSym} ${topLChg.toFixed(2)}%.`;
            text += ' Reduce exposure or set stop-losses.';
            return { cls: 'conservative', label: '🛡️ Conservative', text };
        } else {
            return {
                cls: 'moderate', label: '⚖️ Moderate',
                text: `${pos}↑ ${neg}↓ ${flat}→ of ${total}. Mixed signals — hold and await clarity.`
            };
        }
    }

    // ---------------------------------------------------------------
    // Autocomplete search
    // ---------------------------------------------------------------

    function _acInput(wlId, gid, inputEl) {
        clearTimeout(_acTimer);
        const q = inputEl.value.trim();
        if (q.length < 1) { _hideAcDropdown(gid); return; }
        _acTimer = setTimeout(() => _doSearch(wlId, gid, inputEl, q), 280);
    }

    function _doSearch(wlId, gid, inputEl, q) {
        fetch('/api/zerodha/stock-search?q=' + encodeURIComponent(q))
            .then(r => r.json())
            .then(d => _showAcDropdown(wlId, gid, inputEl, (d.data || []).slice(0, 8)))
            .catch(() => _hideAcDropdown(gid));
    }

    function _showAcDropdown(wlId, gid, inputEl, results) {
        const dd = $('wl-ac-dd-' + gid);
        if (!dd) return;
        if (!results.length) { dd.style.display = 'none'; return; }
        dd.style.display = 'block';
        dd.innerHTML = results.map(r =>
            `<div class="wl-ac-item"
                  data-sym="${esc(r.symbol)}" data-name="${esc(r.name || '')}"
                  onmousedown="event.preventDefault();WL._selectAc('${esc(wlId)}','${esc(gid)}',this.dataset.sym,this.dataset.name)">
               <span class="wl-ac-sym">${esc(r.symbol)}</span>
               <span class="wl-ac-name">${esc(r.name || '')}</span>
               <span class="wl-ac-exch">${esc(r.exchange || 'NSE')}</span>
             </div>`
        ).join('');
        inputEl.onblur = () => setTimeout(() => _hideAcDropdown(gid), 200);
    }

    function _hideAcDropdown(gid) {
        const dd = $('wl-ac-dd-' + gid);
        if (dd) dd.style.display = 'none';
    }

    function _acKeydown(e, wlId, gid, inputEl) {
        if (e.key === 'Enter') { _hideAcDropdown(gid); _commitInput(wlId, gid); }
        else if (e.key === 'Escape') { _hideAcDropdown(gid); inputEl.value = ''; }
    }

    function _selectAc(wlId, gid, sym, name) {
        _names[sym] = name;
        const inp = $('wl-add-inp-' + gid);
        if (inp) inp.value = sym;
        _commitAddStock(wlId, gid, sym, name);
    }

    function _commitInput(wlId, gid) {
        const inp = $('wl-add-inp-' + gid);
        const sym = inp ? inp.value.trim().toUpperCase() : '';
        if (!sym) return;
        _commitAddStock(wlId, gid, sym, _names[sym] || '');
    }

    function _commitAddStock(wlId, gid, sym, name) {
        api('/' + wlId + '/group/' + gid + '/stock', 'POST', { symbol: sym, name: name || '' })
            .then(d => {
                if (d.status === 'success') {
                    const wl = _watchlists.find(w => w.id === wlId);
                    const g  = wl && (wl.groups || []).find(x => x.id === gid);
                    if (g && !(g.stocks || []).includes(sym)) { g.stocks = g.stocks || []; g.stocks.push(sym); }
                    if (wl && name) { wl.stockNames = wl.stockNames || {}; wl.stockNames[sym] = name; _names[sym] = name; }
                    const inp = $('wl-add-inp-' + gid);
                    if (inp) inp.value = '';
                    _hideAcDropdown(gid);
                    _renderGroupsArea();
                    refreshPrices();
                } else {
                    const inp = $('wl-add-inp-' + gid);
                    if (inp) { inp.style.borderColor = '#e53935'; setTimeout(() => { inp.style.borderColor = ''; }, 1500); }
                }
            });
    }

    function setFilter(f) { _filter = f; _renderGroupsArea(); }

    // ---------------------------------------------------------------
    // Public API — exposed on window.WL
    // ---------------------------------------------------------------

    function switchTab(idx) {
        _activeIdx = idx;
        _filter = 'all';
        _renderTabs();
        _renderGroupsArea();
        refreshPrices();
    }

    function toggleGroup(gid) {
        _openGroups[gid] = !(_openGroups[gid] !== false);
        // Toggle arrow + body without full re-render
        const header = document.querySelector(`#wg-${gid} .wl-group-arrow`);
        const body   = $(`wgb-${gid}`);
        if (header) header.classList.toggle('open', _openGroups[gid]);
        if (body)   body.classList.toggle('open', _openGroups[gid]);
    }

    function addWatchlist() {
        const name = prompt('Watchlist name (max 30 chars):', 'My Watchlist');
        if (!name || !name.trim()) return;
        api('', 'POST', { name: name.trim().slice(0, 30) }).then(d => {
            if (d.status === 'success') {
                _watchlists.push(d.data);
                _activeIdx = _watchlists.length - 1;
                render();
            } else {
                alert(d.message || 'Error creating watchlist');
            }
        });
    }

    function renameWatchlist(idx) {
        const wl = _watchlists[idx];
        if (!wl) return;
        const name = prompt('New name:', wl.name);
        if (!name || !name.trim()) return;
        api('/' + wl.id, 'PUT', { name: name.trim().slice(0, 30) }).then(d => {
            if (d.status === 'success') {
                wl.name = d.data.name;
                _renderTabs();
            } else {
                alert(d.message || 'Error renaming watchlist');
            }
        });
    }

    function deleteWatchlist() {
        deleteWatchlistByIdx(_activeIdx);
    }

    function deleteWatchlistByIdx(idx) {
        const wl = _watchlists[idx];
        if (!wl || !confirm(`Delete watchlist "${wl.name}"?`)) return;
        api('/' + wl.id, 'DELETE').then(d => {
            if (d.status === 'success') {
                _watchlists.splice(idx, 1);
                _activeIdx = Math.max(0, _activeIdx >= _watchlists.length ? _watchlists.length - 1 : _activeIdx);
                render();
            } else {
                alert(d.message || 'Error');
            }
        });
    }

    function addGroup() {
        const wl = _watchlists[_activeIdx];
        if (!wl) { alert('Create a watchlist first.'); return; }
        const PRESETS = 'Banking · IT · FMCG · Defence · Pharma · Auto · Energy · Infra · Metals';
        const name = prompt('Group / Sector name:\nSuggestions: ' + PRESETS, 'Banking');
        if (!name || !name.trim()) return;
        api('/' + wl.id + '/group', 'POST', { name: name.trim().slice(0, 30) }).then(d => {
            if (d.status === 'success') {
                wl.groups = wl.groups || [];
                wl.groups.push(d.data);
                _openGroups[d.data.id] = true;
                _renderGroupsArea();
            } else {
                alert(d.message || 'Error');
            }
        });
    }

    function renameGroup(wlId, gid) {
        const wl = _watchlists.find(w => w.id === wlId);
        const g  = wl && (wl.groups || []).find(x => x.id === gid);
        if (!g) return;
        const name = prompt('New group name:', g.name);
        if (!name || !name.trim()) return;
        api('/' + wlId + '/group/' + gid, 'PUT', { name: name.trim().slice(0, 30) }).then(d => {
            if (d.status === 'success') {
                g.name = d.data.name;
                _renderGroupsArea();
            } else {
                alert(d.message || 'Error renaming group');
            }
        });
    }

    function deleteGroup(wlId, gid) {
        const wl = _watchlists.find(w => w.id === wlId);
        const g  = wl && (wl.groups || []).find(x => x.id === gid);
        if (!g || !confirm(`Delete group "${g.name}"?`)) return;
        api('/' + wlId + '/group/' + gid, 'DELETE').then(d => {
            if (d.status === 'success') {
                wl.groups = wl.groups.filter(x => x.id !== gid);
                _renderGroupsArea();
            } else {
                alert(d.message || 'Error deleting group');
            }
        });
    }

    function removeStock(wlId, gid, sym) {
        if (!confirm(`Remove ${sym}?`)) return;
        api('/' + wlId + '/group/' + gid + '/stock/' + sym, 'DELETE').then(d => {
            if (d.status === 'success') {
                const wl = _watchlists.find(w => w.id === wlId);
                const g  = wl && (wl.groups || []).find(x => x.id === gid);
                if (g) g.stocks = (g.stocks || []).filter(s => s !== sym);
                _renderGroupsArea();
            } else {
                alert(d.message || 'Error removing stock');
            }
        });
    }

    function goToStock(sym) {
        window.location.href = '/stock-analysis?symbol=' + encodeURIComponent(sym);
    }

    function toggleSidebar() {
        _collapsed = !_collapsed;
        const sidebar = $('wl-sidebar');
        const btn     = $('wl-toggle-btn');
        if (!sidebar) return;
        sidebar.classList.toggle('collapsed', _collapsed);
        if (btn) btn.innerHTML = _collapsed ? '&#x276F;' : '&#x276E;';
    }

    // ---------------------------------------------------------------
    // Init — wire up footer buttons & load data
    // ---------------------------------------------------------------
    function init() {
        const addWlBtn  = $('wl-add-wl-btn');
        const addGrpBtn = $('wl-add-grp-btn');
        const refreshBtn = $('wl-refresh-btn');
        const toggleBtn  = $('wl-toggle-btn');

        if (addWlBtn)   addWlBtn.addEventListener('click', addWatchlist);
        if (addGrpBtn)  addGrpBtn.addEventListener('click', addGroup);
        if (refreshBtn) refreshBtn.addEventListener('click', function() { refreshPrices(); });
        if (toggleBtn)  toggleBtn.addEventListener('click', toggleSidebar);

        load();
    }

    // Expose public interface
    window.WL = {
        load,
        render,
        setFilter,
        switchTab,
        toggleGroup,
        addWatchlist,
        renameWatchlist,
        deleteWatchlist,
        deleteWatchlistByIdx,
        addGroup,
        renameGroup,
        deleteGroup,
        removeStock,
        goToStock,
        toggleSidebar,
        refreshPrices,
        _acInput,
        _acKeydown,
        _selectAc,
        _commitInput,
    };

    // Auto-init once DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
