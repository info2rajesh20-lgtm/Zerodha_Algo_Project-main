document.addEventListener('DOMContentLoaded', function() {
    const btn = document.getElementById('analyze-btn');
    const assetType = document.getElementById('asset-type');
    const resultsCard = document.getElementById('results-card');
    const resultsTable = document.getElementById('results-table');

    btn.addEventListener('click', async function() {
        btn.disabled = true;
        resultsCard.style.display = 'none';
        resultsTable.innerHTML = 'Analyzing...';
        let url = '/api/pattern-analyzer?type=' + assetType.value;
        try {
            const resp = await fetch(url);
            const data = await resp.json();
            if (data && data.results && data.results.length) {
                resultsTable.innerHTML = renderTable(data.results);
                resultsCard.style.display = '';
            } else {
                resultsTable.innerHTML = '<div style="color:#c62828;">No results found.</div>';
                resultsCard.style.display = '';
            }
        } catch (e) {
            resultsTable.innerHTML = '<div style="color:#c62828;">Error: ' + e.message + '</div>';
            resultsCard.style.display = '';
        } finally {
            btn.disabled = false;
        }
    });

    function renderTable(rows) {
        let html = '<table><thead><tr>' +
            '<th>Symbol</th><th>Asset Type</th><th>Timeframe</th><th>Pattern</th><th>Signal</th>' +
            '<th>Buy Point</th><th>Sell Point</th><th>Upside %</th><th>Downside %</th>' +
            '<th>Confidence</th><th>Trade Horizon</th><th>Notes</th>' +
            '</tr></thead><tbody>';
        for (const row of rows) {
            html += '<tr>' +
                `<td>${row.Symbol}</td>` +
                `<td>${row['Asset Type']}</td>` +
                `<td>${row.Timeframe}</td>` +
                `<td>${row.Pattern}</td>` +
                `<td>${row.Signal}</td>` +
                `<td>${row['Buy Point']}</td>` +
                `<td>${row['Sell Point']}</td>` +
                `<td>${row['Upside %']}</td>` +
                `<td>${row['Downside %']}</td>` +
                `<td>${row.Confidence}</td>` +
                `<td>${row['Trade Horizon']}</td>` +
                `<td>${row.Notes}</td>` +
                '</tr>';
        }
        html += '</tbody></table>';
        return html;
    }
});
