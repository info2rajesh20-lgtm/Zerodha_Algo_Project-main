"""Analysis-only entry point for public hosting."""

import os

from flask import Flask, jsonify, redirect, send_from_directory

from src.dashboard.routes import algo_analyze_api, algo_trading_page


app = Flask(__name__, static_folder=None)
app.config.update(ANALYSIS_ONLY=True, MAX_CONTENT_LENGTH=64 * 1024)
app.add_url_rule('/dashboard/algo-trading', view_func=algo_trading_page, methods=['GET'])
app.add_url_rule('/dashboard/api/algo/analyze', view_func=algo_analyze_api, methods=['POST'])


@app.get('/')
def index():
    return redirect('/dashboard/algo-trading')


@app.get('/health')
def health():
    return jsonify(status='healthy')


@app.get('/static/css/style.css')
def stylesheet():
    return send_from_directory(os.path.join(app.root_path, 'static', 'css'), 'style.css')


@app.get('/static/js/algo_trading_scanner.js')
def scanner_script():
    return send_from_directory(os.path.join(app.root_path, 'static', 'js'), 'algo_trading_scanner.js')


@app.get('/static/data/nse_stocks.json')
def stock_list():
    return send_from_directory(os.path.join(app.root_path, 'static', 'data'), 'nse_stocks.json')
