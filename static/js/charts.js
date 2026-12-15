// Charts Module for Dashboard Visualization
// Uses Chart.js for rendering various chart types

class ChartManager {
    constructor() {
        this.charts = {};
        this.chartConfigs = {
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
                legend: {
                    display: true,
                    position: 'top',
                    labels: { color: '#303030', boxWidth: 14, padding: 14 }
                }
            },
            interaction: { mode: 'index', intersect: false },
            scales: {
                y: {
                    beginAtZero: false,
                    grid: {
                        color: 'rgba(0, 0, 0, 0.05)'
                    }
                },
                x: {
                    grid: {
                        display: false
                    }
                }
            }
        };
    }

    /**
     * Create candlestick chart for stock price action
     */
    createCandlestickChart(canvases, data) {
        try {
            if (!Array.isArray(canvases)) {
                canvases = [canvases];
            }

            const canvas = canvases[0];
            if (!canvas) return;
            const previous = Chart.getChart(canvas);
            if (previous) previous.destroy();

            const ctx = canvas.getContext('2d');
            const chart = new Chart(ctx, {
                type: 'candlestick',
                data: {
                    datasets: [{
                        label: 'Price',
                        data: data,
                        color: {
                            up: '#4CAF50',      // Green for up
                            down: '#F44336',    // Red for down
                            unchanged: '#2196F3' // Blue for unchanged
                        }
                    }]
                },
                options: {
                    ...this.chartConfigs,
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: {
                            title: {
                                display: true,
                                text: 'Price'
                            }
                        },
                        x: {
                            type: 'time'
                        }
                    }
                }
            });

            this.charts.candlestick = chart;
            return chart;
        } catch (error) {
            console.error('Error creating candlestick chart:', error);
            // Fallback to line chart
            return this.createLineChart(canvases, data);
        }
    }

    /**
     * Create line chart for price trend
     */
    createLineChart(canvases, data) {
        try {
            if (!Array.isArray(canvases)) {
                canvases = [canvases];
            }

            const canvas = canvases[0];
            if (!canvas) return;
            const previous = Chart.getChart(canvas);
            if (previous) previous.destroy();

            const ctx = canvas.getContext('2d');
            
            const chart = new Chart(ctx, {
                type: 'line',
                data: {
                    labels: data.labels || [],
                    datasets: [{
                        label: 'Close Price',
                        data: data.data || [],
                        borderColor: '#2196F3',
                        backgroundColor: 'rgba(33, 150, 243, 0.1)',
                        borderWidth: 2,
                        tension: 0,
                        fill: true,
                        pointRadius: 0,
                        pointHoverRadius: 8,
                        pointHoverBackgroundColor: '#2196F3'
                    }]
                },
                options: {
                    ...this.chartConfigs,
                    responsive: true,
                    maintainAspectRatio: false,
                    interaction: {
                        mode: 'index',
                        intersect: false
                    }
                }
            });

            this.charts.price = chart;
            return chart;
        } catch (error) {
            console.error('Error creating line chart:', error);
        }
    }

    /**
     * Create multi-line chart for technical indicators
     */
    createIndicatorChart(canvases, data) {
        try {
            if (!Array.isArray(canvases)) {
                canvases = [canvases];
            }

            const canvas = canvases[0];
            if (!canvas) return;
            const previous = Chart.getChart(canvas);
            if (previous) previous.destroy();

            const ctx = canvas.getContext('2d');
            
            const chart = new Chart(ctx, {
                type: 'line',
                data: {
                    labels: data.labels || [],
                    datasets: (data.datasets || []).map(dataset => ({
                        ...dataset,
                        tension: 0,
                        yAxisID: dataset.label === 'RSI' ? 'rsi' :
                            dataset.label === 'MACD' ? 'macd' : 'y'
                    }))
                },
                options: {
                    ...this.chartConfigs,
                    responsive: true,
                    maintainAspectRatio: false,
                    interaction: {
                        mode: 'index',
                        intersect: false
                    },
                    scales: {
                        y: {
                            type: 'linear',
                            display: (data.datasets || []).some(dataset => dataset.label !== 'RSI' && dataset.label !== 'MACD'),
                            position: 'left',
                            title: {
                                display: true,
                                text: 'Price indicators'
                            }
                        },
                        rsi: {
                            display: (data.datasets || []).some(dataset => dataset.label === 'RSI'),
                            position: 'right', min: 0, max: 100,
                            title: { display: true, text: 'RSI' },
                            grid: { drawOnChartArea: false }
                        },
                        macd: {
                            display: (data.datasets || []).some(dataset => dataset.label === 'MACD'),
                            position: 'right',
                            title: { display: true, text: 'MACD' },
                            grid: { drawOnChartArea: false }
                        },
                    }
                }
            });

            this.charts.indicators = chart;
            return chart;
        } catch (error) {
            console.error('Error creating indicator chart:', error);
        }
    }

    /**
     * Create bar chart for volume
     */
    createVolumeChart(canvases, data) {
        try {
            if (!Array.isArray(canvases)) {
                canvases = [canvases];
            }

            const canvas = canvases[0];
            if (!canvas) return;
            const previous = Chart.getChart(canvas);
            if (previous) previous.destroy();

            const ctx = canvas.getContext('2d');
            
            const chart = new Chart(ctx, {
                type: 'bar',
                data: {
                    labels: data.labels || [],
                    datasets: [{
                        label: 'Volume',
                        data: data.data || [],
                        backgroundColor: data.colors || '#2196F3',
                        borderColor: 'transparent',
                        borderRadius: 4
                    }]
                },
                options: {
                    ...this.chartConfigs,
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: {
                            title: {
                                display: true,
                                text: 'Volume'
                            }
                        }
                    }
                }
            });

            this.charts.volume = chart;
            return chart;
        } catch (error) {
            console.error('Error creating volume chart:', error);
        }
    }

    /**
     * Create pie chart for portfolio allocation
     */
    createPieChart(canvases, labels, data) {
        try {
            if (!Array.isArray(canvases)) {
                canvases = [canvases];
            }

            const canvas = canvases[0];
            if (!canvas) return;

            const ctx = canvas.getContext('2d');
            
            const colors = [
                '#FF6B6B', '#4ECDC4', '#45B7D1', '#FFA07A', '#98D8C8',
                '#F7DC6F', '#BB8FCE', '#85C1E2', '#F8B88B', '#96CEB4'
            ];

            const chart = new Chart(ctx, {
                type: 'doughnut',
                data: {
                    labels: labels,
                    datasets: [{
                        data: data,
                        backgroundColor: colors.slice(0, data.length),
                        borderColor: '#ffffff',
                        borderWidth: 2
                    }]
                },
                options: {
                    ...this.chartConfigs,
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: 'right'
                        }
                    }
                }
            });

            this.charts.portfolio = chart;
            return chart;
        } catch (error) {
            console.error('Error creating pie chart:', error);
        }
    }

    /**
     * Create area chart for drawdown/performance
     */
    createAreaChart(canvases, data, label = 'Value') {
        try {
            if (!Array.isArray(canvases)) {
                canvases = [canvases];
            }

            const canvas = canvases[0];
            if (!canvas) return;

            const ctx = canvas.getContext('2d');
            
            const chart = new Chart(ctx, {
                type: 'line',
                data: {
                    labels: data.labels || [],
                    datasets: [{
                        label: label,
                        data: data.data || [],
                        borderColor: '#FF6B6B',
                        backgroundColor: 'rgba(255, 107, 107, 0.1)',
                        borderWidth: 2,
                        tension: 0,
                        fill: true,
                        pointRadius: 0,
                        pointHoverRadius: 8
                    }]
                },
                options: {
                    ...this.chartConfigs,
                    responsive: true,
                    maintainAspectRatio: false
                }
            });

            this.charts.area = chart;
            return chart;
        } catch (error) {
            console.error('Error creating area chart:', error);
        }
    }

    /**
     * Create scatter plot for risk vs return
     */
    createScatterChart(canvases, data) {
        try {
            if (!Array.isArray(canvases)) {
                canvases = [canvases];
            }

            const canvas = canvases[0];
            if (!canvas) return;

            const ctx = canvas.getContext('2d');
            
            const scatterData = data.map(point => ({
                x: point.x,
                y: point.y,
                r: Math.sqrt(point.size) * 5
            }));

            const chart = new Chart(ctx, {
                type: 'bubble',
                data: {
                    datasets: [{
                        label: 'Risk vs Return',
                        data: scatterData,
                        backgroundColor: 'rgba(33, 150, 243, 0.6)',
                        borderColor: '#2196F3',
                        borderWidth: 2
                    }]
                },
                options: {
                    ...this.chartConfigs,
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        x: {
                            title: {
                                display: true,
                                text: 'Volatility (Risk)'
                            }
                        },
                        y: {
                            title: {
                                display: true,
                                text: 'Return (%)'
                            }
                        }
                    }
                }
            });

            this.charts.scatter = chart;
            return chart;
        } catch (error) {
            console.error('Error creating scatter chart:', error);
        }
    }

    /**
     * Create bar chart for performance comparison
     */
    createBarChart(canvases, labels, data, title = 'Performance') {
        try {
            if (!Array.isArray(canvases)) {
                canvases = [canvases];
            }

            const canvas = canvases[0];
            if (!canvas) return;

            const ctx = canvas.getContext('2d');
            
            const colors = data.map(val => val >= 0 ? '#4CAF50' : '#F44336');

            const chart = new Chart(ctx, {
                type: 'bar',
                data: {
                    labels: labels,
                    datasets: [{
                        label: title,
                        data: data,
                        backgroundColor: colors,
                        borderColor: 'transparent',
                        borderRadius: 6
                    }]
                },
                options: {
                    ...this.chartConfigs,
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: {
                            beginAtZero: true
                        }
                    }
                }
            });

            this.charts.bar = chart;
            return chart;
        } catch (error) {
            console.error('Error creating bar chart:', error);
        }
    }

    /**
     * Update existing chart with new data
     */
    updateChart(chartName, newData) {
        try {
            const chart = this.charts[chartName];
            if (!chart) {
                console.warn(`Chart '${chartName}' not found`);
                return;
            }

            if (newData.labels) {
                chart.data.labels = newData.labels;
            }

            if (newData.data) {
                if (Array.isArray(newData.data) && chart.data.datasets.length > 0) {
                    chart.data.datasets[0].data = newData.data;
                }
            }

            if (newData.datasets) {
                chart.data.datasets = newData.datasets;
            }

            chart.update('none'); // Update without animation
        } catch (error) {
            console.error(`Error updating chart '${chartName}':`, error);
        }
    }

    /**
     * Destroy a chart
     */
    destroyChart(chartName) {
        try {
            const chart = this.charts[chartName];
            if (chart) {
                chart.destroy();
                delete this.charts[chartName];
            }
        } catch (error) {
            console.error(`Error destroying chart '${chartName}':`, error);
        }
    }

    /**
     * Destroy all charts
     */
    destroyAllCharts() {
        try {
            Object.keys(this.charts).forEach(name => {
                this.destroyChart(name);
            });
        } catch (error) {
            console.error('Error destroying all charts:', error);
        }
    }

    /**
     * Export chart as image
     */
    exportChartImage(chartName, filename = 'chart.png') {
        try {
            const chart = this.charts[chartName];
            if (!chart) {
                console.warn(`Chart '${chartName}' not found`);
                return;
            }

            const image = chart.toBase64Image();
            const link = document.createElement('a');
            link.href = image;
            link.download = filename;
            link.click();
        } catch (error) {
            console.error(`Error exporting chart '${chartName}':`, error);
        }
    }
}

// Initialize chart manager globally
const chartManager = new ChartManager();

// Expose to dashboard
window.chartManager = chartManager;

/**
 * Helper function to fetch and render stock chart
 */
async function renderStockChart(symbol, containerSelector, days = 90) {
    try {
        const canvas = document.querySelector(containerSelector);
        if (!canvas) {
            console.error(`Container not found: ${containerSelector}`);
            return;
        }

        // Fetch chart data via WebSocket or HTTP
        if (window.socket && socket.connected) {
            socket.emit('get_price_history', {
                symbol: symbol,
                days: days
            });

            // Listen for response
            socket.once('price_history', (data) => {
                if (data.status === 'success') {
                    const chartData = {
                        labels: data.data.map(d => d.date),
                        data: data.data.map(d => d.close)
                    };
                    chartManager.createLineChart(canvas, chartData);
                }
            });
        } else {
            // Fallback to HTTP
            const response = await fetch(`/dashboard/api/stock/${symbol}/chart?days=${days}`);
            const data = await response.json();
            
            if (data.status === 'success') {
                const chartData = {
                    labels: data.data.labels,
                    data: data.data.data
                };
                chartManager.createLineChart(canvas, chartData);
            }
        }
    } catch (error) {
        console.error(`Error rendering chart for ${symbol}:`, error);
    }
}

/**
 * Helper function to render indicators chart
 */
async function renderIndicatorsChart(symbol, containerSelector, indicators) {
    try {
        const canvas = document.querySelector(containerSelector);
        if (!canvas) {
            console.error(`Container not found: ${containerSelector}`);
            return;
        }

        const response = await fetch(`/dashboard/api/indicators/${symbol}?format=chart`);
        const data = await response.json();

        if (data.status === 'success') {
            chartManager.createIndicatorChart(canvas, data.data);
        }
    } catch (error) {
        console.error(`Error rendering indicators chart for ${symbol}:`, error);
    }
}

/**
 * Helper function to render portfolio allocation
 */
function renderPortfolioChart(holdings, containerSelector) {
    try {
        const canvas = document.querySelector(containerSelector);
        if (!canvas) {
            console.error(`Container not found: ${containerSelector}`);
            return;
        }

        const labels = Object.keys(holdings);
        const values = Object.values(holdings).map(h => h.current_value || h.price * h.quantity);

        chartManager.createPieChart(canvas, labels, values);
    } catch (error) {
        console.error('Error rendering portfolio chart:', error);
    }
}
