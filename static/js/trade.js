/**
 * Trade Execution Module
 * Handles order placement, position management, and trading UI
 */

class TradeManager {
    constructor() {
        this.apiBase = '/api/trading';
        this.socket = null;
        this.positions = [];
        this.orders = [];
        this._symbolSuggestions = [];
        this._symbolSuggestTimer = null;
        this._symbolDropdownVisible = false;
        this._symbolActiveIndex = -1;
        this.init();
    }

    init() {
        this.setupEventListeners();
        this.loadPositions();
        this.loadOrders();
        this.startAutoRefresh();
    }

    setupEventListeners() {
        // Modal open/close
        const modal = document.getElementById('trade-modal');
        const openBtn = document.getElementById('open-trade-modal');
        const closeBtn = modal?.querySelector('.modal-close');
        const form = document.getElementById('trade-form');

        if (openBtn) {
            openBtn.addEventListener('click', () => this.openTradeModal());
        }

        if (closeBtn) {
            closeBtn.addEventListener('click', () => this.closeTradeModal());
        }

        // Form submission
        if (form) {
            form.addEventListener('submit', (e) => this.handleOrderSubmit(e));
        }

        // Form input changes for real-time validation
        ['order-symbol', 'order-quantity', 'order-price', 'order-trigger-price', 'order-side', 'order-type'].forEach(id => {
            const elem = document.getElementById(id);
            if (elem) {
                elem.addEventListener('change', () => this.updateRiskAnalysis());
            }
        });

        const symbolInput = document.getElementById('order-symbol');
        if (symbolInput) {
            symbolInput.addEventListener('input', (e) => this.handleOrderSymbolInput(e));
            symbolInput.addEventListener('keydown', (e) => this.handleOrderSymbolKeydown(e));
            symbolInput.addEventListener('blur', () => {
                setTimeout(() => this.hideSymbolDropdown(), 140);
            });
            symbolInput.addEventListener('change', () => this.applyExactSuggestionIfAvailable());
        }

        const orderTypeElem = document.getElementById('order-type');
        if (orderTypeElem) {
            orderTypeElem.addEventListener('change', () => this.updateOrderTypeFields());
        }

        // Click outside modal to close
        modal?.addEventListener('click', (e) => {
            if (e.target === modal) {
                this.closeTradeModal();
            }
        });

        this.updateOrderTypeFields();
    }

    normalizeSymbolInput(raw) {
        return String(raw || '')
            .trim()
            .toUpperCase()
            .replace(/^(NSE|BSE)\s*:\s*/i, '');
    }

    normalizeNameQuery(raw) {
        const stopWords = new Set(['LTD', 'LIMITED', 'NAME', 'CO', 'COMPANY']);
        const normalized = String(raw || '')
            .trim()
            .toUpperCase()
            .replace(/^(NSE|BSE)\s*:\s*/i, '')
            .replace(/[^A-Z0-9\s]/g, ' ')
            .replace(/\s+/g, ' ')
            .trim();
        if (!normalized) return '';
        const filtered = normalized
            .split(' ')
            .filter(t => t && !stopWords.has(t));
        return filtered.join(' ').trim();
    }

    canonicalAlnum(raw) {
        return String(raw || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
    }

    getNamePreferredSymbol(normalizedNameQuery) {
        const q = this.canonicalAlnum(normalizedNameQuery);
        const byName = {
            INFOEDGEINDIA: 'NAUKRI',
            ADANITOTALGAS: 'ATGL',
            FINOLEXINDUSTRIES: 'FINOLEXIND',
            MTARTECHNOLOGIES: 'MTARTECH',
            SUNDARAMFINANCE: 'SUNDARMNHLD',
            UTIASSETMANAGEMENT: 'UTIAMCLTD'
        };
        return byName[q] || '';
    }

    prioritizeSuggestionsByName(items, normalizedNameQuery) {
        const preferred = this.getNamePreferredSymbol(normalizedNameQuery);
        if (!preferred || !Array.isArray(items) || !items.length) return items;
        const idx = items.findIndex(s => String(s.symbol || '').toUpperCase() === preferred);
        if (idx <= 0) return items;
        const reordered = items.slice();
        const [pick] = reordered.splice(idx, 1);
        reordered.unshift(pick);
        return reordered;
    }

    ensureOrderSymbolDropdown() {
        let box = document.getElementById('order-symbol-dropdown');
        if (!box) {
            const symbolInput = document.getElementById('order-symbol');
            const parent = symbolInput?.closest('.form-group');
            if (!parent) return null;
            parent.style.position = 'relative';
            box = document.createElement('div');
            box.id = 'order-symbol-dropdown';
            box.className = 'order-symbol-dropdown';
            parent.appendChild(box);
        }
        return box;
    }

    hideSymbolDropdown() {
        const box = this.ensureOrderSymbolDropdown();
        if (!box) return;
        box.style.display = 'none';
        box.innerHTML = '';
        this._symbolDropdownVisible = false;
        this._symbolActiveIndex = -1;
    }

    showSymbolDropdown(items) {
        const box = this.ensureOrderSymbolDropdown();
        if (!box) return;
        if (!items || !items.length) {
            this.hideSymbolDropdown();
            return;
        }
        box.innerHTML = items.map((s, idx) => {
            const sym = String(s.symbol || '').toUpperCase();
            const ex = String(s.exchange || 'NSE').toUpperCase();
            const nm = String(s.name || '').trim();
            return `<div class="order-symbol-option${idx === this._symbolActiveIndex ? ' active' : ''}" data-idx="${idx}" data-sym="${sym}" data-ex="${ex}"><strong>${sym}</strong><span>${nm || sym} (${ex})</span></div>`;
        }).join('');

        box.querySelectorAll('.order-symbol-option').forEach(opt => {
            opt.addEventListener('mousedown', (e) => {
                e.preventDefault();
                const idx = Number(opt.dataset.idx || '-1');
                const pick = this._symbolSuggestions[idx];
                if (pick) this.selectSymbolSuggestion(pick);
            });
        });

        box.style.display = 'block';
        this._symbolDropdownVisible = true;
    }

    selectSymbolSuggestion(pick) {
        const symbolInput = document.getElementById('order-symbol');
        const exchangeInput = document.getElementById('order-exchange');
        if (symbolInput) symbolInput.value = String(pick.symbol || '').toUpperCase();
        if (exchangeInput && pick.exchange) exchangeInput.value = String(pick.exchange).toUpperCase();
        this.hideSymbolDropdown();
    }

    async handleOrderSymbolInput(e) {
        const raw = e?.target?.value || '';
        const query = this.normalizeNameQuery(raw);

        if (this._symbolSuggestTimer) {
            clearTimeout(this._symbolSuggestTimer);
            this._symbolSuggestTimer = null;
        }

        if (query.length < 2) {
            this._symbolSuggestions = [];
            this.hideSymbolDropdown();
            return;
        }

        this._symbolSuggestTimer = setTimeout(async () => {
            try {
                const res = await fetch('/api/zerodha/stock-search?q=' + encodeURIComponent(query));
                const json = await res.json();
                const rawItems = Array.isArray(json.data) ? json.data.slice(0, 20) : [];
                this._symbolSuggestions = this.prioritizeSuggestionsByName(rawItems, query);
                this._symbolActiveIndex = this._symbolSuggestions.length ? 0 : -1;
                this.showSymbolDropdown(this._symbolSuggestions);
            } catch (_) {
                this._symbolSuggestions = [];
                this.hideSymbolDropdown();
            }
        }, 180);
    }

    handleOrderSymbolKeydown(e) {
        if (!this._symbolDropdownVisible || !this._symbolSuggestions.length) return;
        if (e.key === 'ArrowDown') {
            e.preventDefault();
            this._symbolActiveIndex = Math.min(this._symbolSuggestions.length - 1, this._symbolActiveIndex + 1);
            this.showSymbolDropdown(this._symbolSuggestions);
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            this._symbolActiveIndex = Math.max(0, this._symbolActiveIndex - 1);
            this.showSymbolDropdown(this._symbolSuggestions);
        } else if (e.key === 'Enter') {
            if (this._symbolActiveIndex >= 0 && this._symbolSuggestions[this._symbolActiveIndex]) {
                e.preventDefault();
                this.selectSymbolSuggestion(this._symbolSuggestions[this._symbolActiveIndex]);
            }
        } else if (e.key === 'Escape') {
            this.hideSymbolDropdown();
        }
    }

    applyExactSuggestionIfAvailable() {
        const symbolInput = document.getElementById('order-symbol');
        const exchangeInput = document.getElementById('order-exchange');
        if (!symbolInput) return;

        const raw = symbolInput.value;
        const normalized = this.normalizeSymbolInput(raw);
        if (!normalized || !this._symbolSuggestions.length) return;

        const exactBySymbol = this._symbolSuggestions.find(s => String(s.symbol || '').toUpperCase() === normalized);
        const exactByName = this._symbolSuggestions.find(s => String(s.name || '').toUpperCase() === normalized);
        const pick = exactBySymbol || exactByName || null;
        if (!pick) return;

        symbolInput.value = String(pick.symbol || normalized).toUpperCase();
        if (exchangeInput && pick.exchange) {
            exchangeInput.value = String(pick.exchange).toUpperCase();
        }
    }

    async resolveOrderSymbolAndExchange(rawSymbol, currentExchange) {
        const normalized = this.normalizeNameQuery(rawSymbol);
        let exchange = String(currentExchange || 'NSE').toUpperCase();
        if (!normalized) {
            return { symbol: '', exchange, resolved: false };
        }

        if (this._symbolSuggestions && this._symbolSuggestions.length) {
            const exactBySymbol = this._symbolSuggestions.find(s => String(s.symbol || '').toUpperCase() === normalized);
            const exactByName = this._symbolSuggestions.find(s => String(s.name || '').toUpperCase() === normalized);
            const fromLocal = exactBySymbol || exactByName;
            if (fromLocal) {
                return {
                    symbol: String(fromLocal.symbol || normalized).toUpperCase(),
                    exchange: String(fromLocal.exchange || exchange).toUpperCase(),
                    resolved: true
                };
            }
        }

        const parts = normalized.split(' ').filter(Boolean);
        const firstToken = parts[0] || normalized;
        const reduced = parts.slice(0, 2).join(' ') || normalized;
        const candidates = Array.from(new Set([normalized, reduced, firstToken].filter(q => q && q.length >= 2)));

        if (!candidates.length) {
            return { symbol: normalized, exchange, resolved: false };
        }

        try {
            for (const q of candidates) {
                const res = await fetch('/api/zerodha/stock-search?q=' + encodeURIComponent(q));
                const json = await res.json();
                const rawItems = Array.isArray(json.data) ? json.data : [];
                const items = this.prioritizeSuggestionsByName(rawItems, normalized);
                if (!items.length) continue;

                const exactBySymbol = items.find(s => String(s.symbol || '').toUpperCase() === normalized);
                const exactByName = items.find(s => String(s.name || '').toUpperCase() === normalized);
                const startsWithName = items.find(s => String(s.name || '').toUpperCase().startsWith(normalized));
                const prefix = items.find(s => String(s.symbol || '').toUpperCase().startsWith(firstToken));
                const pick = exactBySymbol || exactByName || startsWithName || prefix || items[0];

                return {
                    symbol: String(pick.symbol || normalized).toUpperCase(),
                    exchange: String(pick.exchange || exchange).toUpperCase(),
                    resolved: true
                };
            }
            return { symbol: normalized, exchange, resolved: false };
        } catch (_) {
            return { symbol: normalized, exchange, resolved: false };
        }
    }

    updateOrderTypeFields() {
        const orderTypeElem = document.getElementById('order-type');
        const priceElem = document.getElementById('order-price');
        const triggerElem = document.getElementById('order-trigger-price');
        if (!orderTypeElem || !priceElem || !triggerElem) return;

        const orderType = orderTypeElem.value;
        const isMarketLike = orderType === 'MARKET' || orderType === 'STOP_LOSS_MARKET';
        const isStopLoss = orderType === 'STOP_LOSS' || orderType === 'STOP_LOSS_MARKET';

        priceElem.required = !isMarketLike;
        priceElem.disabled = isMarketLike;
        if (isMarketLike) {
            priceElem.value = '';
            priceElem.placeholder = 'Not required for market orders';
        } else {
            priceElem.placeholder = 'Order price';
        }

        triggerElem.required = isStopLoss;
    }

    openTradeModal() {
        const modal = document.getElementById('trade-modal');
        if (modal) {
            modal.style.display = 'flex';
        }
    }

    closeTradeModal() {
        const modal = document.getElementById('trade-modal');
        if (modal) {
            modal.style.display = 'none';
        }
        // Reset form
        document.getElementById('trade-form')?.reset();
        document.getElementById('risk-analysis-box').style.display = 'none';
    }

    async handleOrderSubmit(e) {
        e.preventDefault();

        const symbolInputEl = document.getElementById('order-symbol');
        const exchangeInputEl = document.getElementById('order-exchange');
        const rawSymbol = symbolInputEl?.value || '';
        let exchange = (exchangeInputEl?.value || 'NSE').toUpperCase();
        const resolved = await this.resolveOrderSymbolAndExchange(rawSymbol, exchange);
        let symbol = resolved.symbol;
        exchange = resolved.exchange;
        if (symbolInputEl && symbol) symbolInputEl.value = symbol;
        if (exchangeInputEl && exchange) exchangeInputEl.value = exchange;

        const side = document.getElementById('order-side').value;
        const orderType = document.getElementById('order-type').value;
        const quantity = parseInt(document.getElementById('order-quantity').value);
        const priceInput = document.getElementById('order-price').value;
        const price = priceInput ? parseFloat(priceInput) : 0;
        const triggerPrice = document.getElementById('order-trigger-price').value ? 
            parseFloat(document.getElementById('order-trigger-price').value) : null;
        const comments = document.getElementById('order-comments').value;

        // Validate
        const isMarketLike = orderType === 'MARKET' || orderType === 'STOP_LOSS_MARKET';
        const needsTrigger = orderType === 'STOP_LOSS' || orderType === 'STOP_LOSS_MARKET';

        if (!symbol || !side || !orderType || !quantity) {
            this.showToast('Please fill all required fields', 'error');
            return;
        }

        if (!isMarketLike && (!price || price <= 0)) {
            this.showToast('Please enter a valid price for this order type', 'error');
            return;
        }

        if (needsTrigger && (!triggerPrice || triggerPrice <= 0)) {
            this.showToast('Please enter a valid trigger price for stop loss order', 'error');
            return;
        }

        const submitBtn = document.getElementById('submit-order-btn');
        submitBtn.disabled = true;
        submitBtn.textContent = 'Placing Order...';

        try {
            const response = await fetch(`${this.apiBase}/orders/place`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    symbol,
                    exchange,
                    side,
                    order_type: orderType,
                    quantity,
                    price,
                    trigger_price: triggerPrice,
                    comments
                })
            });

            const data = await response.json();

            if (response.ok) {
                this.showToast(`Order placed successfully: ${data.order.order_id}`, 'success');
                this.closeTradeModal();
                this.loadOrders();
                this.loadPositions();
            } else {
                this.showToast(data.message || 'Failed to place order', 'error');
            }
        } catch (error) {
            console.error('Error placing order:', error);
            this.showToast('Error placing order: ' + error.message, 'error');
        } finally {
            submitBtn.disabled = false;
            submitBtn.textContent = 'Place Order';
        }
    }

    async updateRiskAnalysis() {
        const symbol = document.getElementById('order-symbol').value.toUpperCase();
        const quantity = parseInt(document.getElementById('order-quantity').value) || 0;
        const entryPrice = parseFloat(document.getElementById('order-price').value) || 0;
        const stopLoss = parseFloat(document.getElementById('order-trigger-price').value) || 0;
        const side = document.getElementById('order-side').value;

        if (!entryPrice || !quantity || quantity <= 0) {
            document.getElementById('risk-analysis-box').style.display = 'none';
            return;
        }

        // Simple risk calculation
        if (stopLoss > 0 && side) {
            const riskAmount = Math.abs(entryPrice - stopLoss) * quantity;
            const targetPrice = side === 'BUY' ? entryPrice * 1.03 : entryPrice * 0.97;
            const rewardAmount = Math.abs(targetPrice - entryPrice) * quantity;
            const riskReward = rewardAmount > 0 ? (rewardAmount / riskAmount).toFixed(2) : 0;

            const box = document.getElementById('risk-analysis-box');
            const content = document.getElementById('risk-analysis-content');

            content.innerHTML = `
                <div>
                    <span class="risk-metric-label">Order Value:</span>
                    <span class="risk-metric-value">₹${(entryPrice * quantity).toFixed(0)}</span>
                </div>
                <div>
                    <span class="risk-metric-label">Risk Amount:</span>
                    <span class="risk-metric-value">₹${riskAmount.toFixed(0)}</span>
                </div>
                <div>
                    <span class="risk-metric-label">Potential Reward:</span>
                    <span class="risk-metric-value">₹${rewardAmount.toFixed(0)}</span>
                </div>
                <div>
                    <span class="risk-metric-label">Risk/Reward Ratio:</span>
                    <span class="risk-metric-value">1:${riskReward}</span>
                </div>
            `;

            box.className = riskReward >= 1 ? 'risk-analysis-box' : 'risk-analysis-box warning';
            box.style.display = 'block';
        }
    }

    async loadPositions() {
        try {
            // Use Zerodha positions for dashboard display consistency
            const response = await fetch('/api/zerodha/positions');
            const data = await response.json();

            if (response.ok && data.status === 'success') {
                const net = (data.data && data.data.net) ? data.data.net : [];
                this.positions = net.filter(p => Number(p.quantity || 0) !== 0).map(p => {
                    const qty = Number(p.quantity || 0);
                    const avg = Number(p.average_price || 0);
                    const ltp = Number(p.last_price || 0);
                    const pnl = Number((p.pnl ?? p.unrealised ?? 0) || 0);
                    const day = Number((p.m2m ?? 0) || 0);
                    const invested = Math.abs(qty) * avg;
                    const current = Math.abs(qty) * ltp;
                    const pnlPct = invested > 0 ? (pnl / invested) * 100 : 0;
                    const dayPct = invested > 0 ? (day / invested) * 100 : 0;
                    return {
                        symbol: p.tradingsymbol || '-',
                        quantity: qty,
                        average_price: avg,
                        current_price: ltp,
                        buy_value: invested,
                        current_value: current,
                        profit_loss: pnl,
                        profit_loss_percent: pnlPct,
                        day_change: day,
                        day_change_percent: dayPct,
                    };
                });
                this.updatePositionsTable();
                this.updateTradingSummary();
            }
        } catch (error) {
            console.error('Error loading positions:', error);
        }
    }

    async loadOrders() {
        try {
            // Use Zerodha orderbook for dashboard Recent Orders section
            const response = await fetch('/api/zerodha/orders');
            const data = await response.json();

            if (response.ok && data.status === 'success') {
                this.orders = (data.data || []).map(o => ({
                    order_id: o.order_id,
                    symbol: o.tradingsymbol || '-',
                    side: o.transaction_type || '-',
                    order_type: o.order_type || '-',
                    quantity: Number(o.quantity || 0),
                    price: Number(o.price || 0),
                    filled_quantity: Number(o.filled_quantity || 0),
                    average_price: Number(o.average_price || 0),
                    status: (o.status || '').toUpperCase(),
                    created_at: o.order_timestamp || o.exchange_timestamp || null,
                }));
                this.updateOrdersTable();
                this.updateTradingSummary();
            }
        } catch (error) {
            console.error('Error loading orders:', error);
        }
    }

    updatePositionsTable() {
        const tbody = document.getElementById('positions-tbody');
        if (!tbody) return;

        if (this.positions.length === 0) {
            tbody.innerHTML = '<tr><td colspan="8" class="placeholder">No open positions</td></tr>';
            return;
        }

        tbody.innerHTML = this.positions.map(pos => {
            const pnlClass = pos.profit_loss >= 0 ? 'table-pnl-positive' : 'table-pnl-negative';
            const pnlSign = pos.profit_loss >= 0 ? '+' : '';
            const daySign = pos.day_change >= 0 ? '+' : '';
            const dayClass = pos.day_change >= 0 ? 'table-pnl-positive' : 'table-pnl-negative';
            const signal = pos.profit_loss > 0 ? 'green' : (pos.profit_loss < 0 ? 'red' : 'yellow');
            const signalLabel = signal === 'green' ? '🟢 Gain' : (signal === 'red' ? '🔴 Loss' : '🟡 Neutral');

            return `
                <tr class="${pos.profit_loss >= 0 ? 'buy-row' : 'sell-row'}">
                    <td><strong>${pos.symbol}</strong></td>
                    <td>${pos.quantity}</td>
                    <td>₹${pos.buy_value.toFixed(0)}</td>
                    <td>₹${pos.current_value.toFixed(0)}</td>
                    <td class="${pnlClass}">${pnlSign}₹${pos.profit_loss.toFixed(0)}<div class="pos-subtext ${pnlClass}">${pnlSign}${pos.profit_loss_percent.toFixed(2)}%</div></td>
                    <td class="${dayClass}">${daySign}₹${pos.day_change.toFixed(0)}<div class="pos-subtext ${dayClass}">${daySign}${pos.day_change_percent.toFixed(2)}%</div></td>
                    <td><span class="position-signal ${signal}">${signalLabel}</span></td>
                    <td>
                        <button class="table-action-btn btn-sm" onclick="tradeManager.showSquareOffDialog('${pos.symbol}')">Square Off</button>
                    </td>
                </tr>
            `;
        }).join('');
    }

    updateOrdersTable() {
        const tbody = document.getElementById('orders-tbody');
        if (!tbody) return;

        if (this.orders.length === 0) {
            tbody.innerHTML = '<tr><td colspan="11" class="placeholder">No orders</td></tr>';
            return;
        }

        tbody.innerHTML = this.orders.slice(0, 10).map(order => {
            const date = new Date(order.created_at).toLocaleString();
            const statusClass = `table-status ${order.status.toLowerCase()}`;

            return `
                <tr>
                    <td><code>${order.order_id}</code></td>
                    <td><strong>${order.symbol}</strong></td>
                    <td>${order.side === 'BUY' ? '🟢' : '🔴'} ${order.side}</td>
                    <td>${order.order_type}</td>
                    <td>${order.quantity}</td>
                    <td>₹${order.price.toFixed(2)}</td>
                    <td>${order.filled_quantity}/${order.quantity}</td>
                    <td>${order.average_price > 0 ? '₹' + order.average_price.toFixed(2) : '-'}</td>
                    <td><span class="${statusClass}">${order.status}</span></td>
                    <td>${date}</td>
                    <td>
                        ${['PENDING', 'OPEN'].includes(order.status) ? 
                            `<button class="table-action-btn cancel btn-sm" onclick="tradeManager.cancelOrder('${order.order_id}')">Cancel</button>` 
                            : '-'}
                    </td>
                </tr>
            `;
        }).join('');
    }

    updateTradingSummary() {
        const totals = this.positions.reduce((acc, p) => {
            acc.invested += Number(p.buy_value || 0);
            acc.current += Number(p.current_value || 0);
            acc.pnl += Number(p.profit_loss || 0);
            acc.day += Number(p.day_change || 0);
            return acc;
        }, { invested: 0, current: 0, pnl: 0, day: 0 });

        const setText = (id, text, cls) => {
            const el = document.getElementById(id);
            if (!el) return;
            el.textContent = text;
            if (cls) el.className = cls;
        };

        setText('op-total-invested', `₹${totals.invested.toFixed(0)}`);
        setText('op-total-current', `₹${totals.current.toFixed(0)}`);
        setText('op-net-pnl', `${totals.pnl >= 0 ? '+' : ''}₹${totals.pnl.toFixed(0)}`, `metric-value ${totals.pnl >= 0 ? 'positive' : 'negative'}`);
        setText('op-day-pnl', `${totals.day >= 0 ? '+' : ''}₹${totals.day.toFixed(0)}`, `metric-value ${totals.day >= 0 ? 'positive' : 'negative'}`);

        const pendingEl = document.getElementById('pending-orders-count');
        if (pendingEl) pendingEl.textContent = this.orders.filter(o => ['PENDING', 'OPEN', 'TRIGGER PENDING'].includes(o.status)).length;
    }

    async cancelOrder(orderId) {
        if (!confirm('Are you sure you want to cancel this order?')) {
            return;
        }

        try {
            const response = await fetch(`${this.apiBase}/orders/${orderId}/cancel`, {
                method: 'POST'
            });

            const data = await response.json();

            if (response.ok) {
                this.showToast('Order cancelled successfully', 'success');
                this.loadOrders();
            } else {
                this.showToast(data.message || 'Failed to cancel order', 'error');
            }
        } catch (error) {
            console.error('Error cancelling order:', error);
            this.showToast('Error cancelling order', 'error');
        }
    }

    async showSquareOffDialog(symbol) {
        const message = `Are you sure you want to square off ${symbol}? This will close your entire position.`;
        if (!confirm(message)) {
            return;
        }

        // Find position
        const position = this.positions.find(p => p.symbol === symbol);
        if (!position) {
            this.showToast('Position not found', 'error');
            return;
        }

        // Place SELL order
        try {
            const response = await fetch(`${this.apiBase}/orders/place`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    symbol: symbol,
                    side: 'SELL',
                    order_type: 'MARKET',
                    quantity: position.quantity,
                    price: position.current_price,
                    comments: `Square off - Auto ${new Date().toLocaleString()}`
                })
            });

            const data = await response.json();

            if (response.ok) {
                this.showToast(`${symbol} squared off successfully`, 'success');
                this.loadOrders();
                this.loadPositions();
            } else {
                this.showToast(data.message || 'Failed to square off position', 'error');
            }
        } catch (error) {
            console.error('Error squaring off position:', error);
            this.showToast('Error squaring off position', 'error');
        }
    }

    startAutoRefresh() {
        // Refresh every 5 seconds
        setInterval(() => {
            this.loadPositions();
            this.loadOrders();
        }, 5000);
    }

    showToast(message, type = 'info') {
        const container = document.getElementById('toast-container');
        if (!container) return;

        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        toast.innerHTML = `
            <span>${message}</span>
        `;

        container.appendChild(toast);

        // Remove after 4 seconds
        setTimeout(() => {
            toast.remove();
        }, 4000);
    }
}

// Initialize trade manager when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    window.tradeManager = new TradeManager();
});

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
    module.exports = TradeManager;
}
