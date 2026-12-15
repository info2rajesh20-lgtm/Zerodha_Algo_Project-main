"""
Fetch complete NSE equity list and generate nse_stocks.json.

Sources (tried in order, merged together):
  1. NSE India equity list CSV (EQUITY_L.csv) — all series
  2. Zerodha Instruments API (public CSV dump) — NSE EQ segment

Steps:
  1. Download full stock list from both sources
  2. Extract: SYMBOL, COMPANY NAME
  3. Filter: exchange=NSE, instrument_type=EQ, remove govt bonds/strips/iNAVs
  4. Transform: Format as {symbol, name, exchange}
  5. Remove duplicates (prefer NSE CSV data over Zerodha)
  6. Sort alphabetically by symbol
  7. Return as JSON with total count

Also:
  - Cached in static/data/nse_stocks.json
  - Backed up before overwrite
  - Symbol aliases for renamed/demerged stocks
"""

import csv
import io
import json
import logging
import os
import sys
import time
from pathlib import Path

import requests

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

OUTPUT_PATH = Path(__file__).parent / 'static' / 'data' / 'nse_stocks.json'

# --- NSE headers (required to avoid 403) ---
NSE_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
    'Accept-Encoding': 'gzip, deflate, br',
    'Referer': 'https://www.nseindia.com/',
}

# Only standard EQ series from NSE
EQUITY_SERIES = {'EQ'}

# Sectors by industry keyword (rough mapping)
SECTOR_MAP = {
    'bank': 'BANKING', 'financ': 'BANKING', 'nbfc': 'BANKING',
    'insur': 'BANKING', 'gold': 'BANKING',
    'pharma': 'PHARMA', 'health': 'PHARMA', 'hospital': 'PHARMA',
    'drug': 'PHARMA', 'medic': 'PHARMA',
    'tech': 'IT', 'soft': 'IT', 'comput': 'IT', 'digital': 'IT',
    'consult': 'IT', 'info': 'IT',
    'auto': 'AUTO', 'vehic': 'AUTO', 'tyre': 'AUTO', 'tire': 'AUTO',
    'motor': 'AUTO',
    'metal': 'METALS', 'steel': 'METALS', 'iron': 'METALS',
    'alumin': 'METALS', 'miner': 'METALS', 'mining': 'METALS',
    'oil': 'ENERGY', 'gas': 'ENERGY', 'petro': 'ENERGY', 'refin': 'ENERGY',
    'power': 'ENERGY', 'electri': 'ENERGY', 'energy': 'ENERGY',
    'solar': 'RENEWABLE ENERGY', 'wind': 'RENEWABLE ENERGY',
    'renewable': 'RENEWABLE ENERGY', 'green': 'RENEWABLE ENERGY',
    'cement': 'INFRA', 'construct': 'INFRA', 'infra': 'INFRA',
    'engineer': 'INFRA', 'road': 'INFRA', 'build': 'INFRA',
    'rail': 'INFRA',
    'fmcg': 'CONSUMER', 'food': 'CONSUMER', 'beverag': 'CONSUMER',
    'consumer': 'CONSUMER', 'retail': 'CONSUMER', 'cloth': 'CONSUMER',
    'garment': 'CONSUMER', 'textile': 'CONSUMER', 'fashion': 'CONSUMER',
    'hotel': 'CONSUMER', 'tourism': 'CONSUMER',
    'telecom': 'TELECOM', 'communi': 'TELECOM',
    'media': 'MEDIA', 'entertain': 'MEDIA', 'broadcast': 'MEDIA',
    'publish': 'MEDIA',
    'real': 'REALTY', 'realty': 'REALTY', 'hous': 'REALTY',
    'property': 'REALTY',
    'chem': 'CHEMICALS', 'fertil': 'CHEMICALS', 'agro': 'CHEMICALS',
    'agri': 'CHEMICALS', 'pestici': 'CHEMICALS',
}


def _guess_sector(industry_or_name: str) -> str:
    """Guess sector from industry/name string."""
    if not industry_or_name:
        return ''
    lower = industry_or_name.lower()
    for keyword, sector in SECTOR_MAP.items():
        if keyword in lower:
            return sector
    return ''


def _get_nse_session():
    """Get a session with NSE cookies (required for API access)."""
    session = requests.Session()
    session.headers.update(NSE_HEADERS)
    # Hit the homepage first to get cookies
    try:
        session.get('https://www.nseindia.com/', timeout=10)
    except Exception:
        pass
    return session


def fetch_from_nse_api() -> list:
    """Fetch equity stock list from NSE India CSV — all equity series."""
    logger.info("Trying NSE India API...")
    session = _get_nse_session()
    time.sleep(1)  # Be polite

    stocks = []

    # Primary: Full equity list CSV from NSE archives (all listed companies)
    csv_urls = [
        'https://archives.nseindia.com/content/equities/EQUITY_L.csv',
        'https://www.nseindia.com/api/equity-stockIndices?index=BROAD%20MARKET%20INDICES',
    ]
    csv_url = csv_urls[0]
    try:
        resp = session.get(csv_url, timeout=15)
        resp.raise_for_status()
        reader = csv.DictReader(io.StringIO(resp.text))
        seen = set()
        for row in reader:
            symbol = (row.get('SYMBOL') or row.get('Symbol') or '').strip().upper()
            name = (row.get('NAME OF COMPANY') or row.get('Company Name') or '').strip()
            series = (row.get(' SERIES') or row.get('SERIES') or row.get('Series') or '').strip().upper()

            if not symbol or not name:
                continue
            # Accept all equity series (EQ, BE, SM, ST, etc.)
            if series and series not in EQUITY_SERIES:
                continue
            if symbol in seen:
                continue
            seen.add(symbol)

            industry = row.get(' INDUSTRY') or row.get('INDUSTRY') or ''
            sector = _guess_sector(industry.strip()) or _guess_sector(name)
            entry = {'symbol': symbol, 'name': name, 'exchange': 'NSE'}
            if sector:
                entry['sector'] = sector
            stocks.append(entry)

        if stocks:
            logger.info(f"  NSE CSV: fetched {len(stocks)} EQ stocks")
            return stocks
    except Exception as e:
        logger.warning(f"  NSE CSV failed: {e}")

    return stocks


def fetch_from_zerodha_instruments() -> list:
    """Fetch from Zerodha's public instruments dump (no auth needed)."""
    logger.info("Trying Zerodha instruments dump...")
    url = 'https://api.kite.trade/instruments'
    try:
        resp = requests.get(url, timeout=30, headers={
            'User-Agent': 'Mozilla/5.0'
        })
        resp.raise_for_status()
        reader = csv.DictReader(io.StringIO(resp.text))
        stocks = []
        seen = set()
        for row in reader:
            exchange = (row.get('exchange') or '').strip()
            if exchange != 'NSE':
                continue
            segment = (row.get('segment') or '').strip()
            if segment != 'NSE':
                continue
            instrument_type = (row.get('instrument_type') or '').strip()
            if instrument_type != 'EQ':
                continue

            symbol = (row.get('tradingsymbol') or '').strip().upper()
            name = (row.get('name') or '').strip()
            if not symbol or not name:
                continue
            if symbol in seen:
                continue
            seen.add(symbol)

            sector = _guess_sector(name)
            entry = {'symbol': symbol, 'name': name, 'exchange': 'NSE'}
            if sector:
                entry['sector'] = sector
            stocks.append(entry)

        if stocks:
            logger.info(f"  Zerodha instruments: fetched {len(stocks)} NSE EQ stocks")
        return stocks
    except Exception as e:
        logger.warning(f"  Zerodha instruments failed: {e}")
        return []


def merge_and_deduplicate(primary: list, secondary: list) -> list:
    """Merge two stock lists, preferring primary for duplicates."""
    by_symbol = {}
    for s in primary:
        by_symbol[s['symbol']] = s
    for s in secondary:
        if s['symbol'] not in by_symbol:
            by_symbol[s['symbol']] = s
    return list(by_symbol.values())


def validate_stocks(stocks: list) -> list:
    """Remove invalid entries — filter out bonds, T-bills, govt securities, iNAVs."""
    # Suffixes that indicate non-equity instruments
    EXCLUDE_SUFFIXES = ('-GS', '-TB', '-SG', '-SD', '-IL')
    # Name keywords that indicate non-equity instruments
    EXCLUDE_KEYWORDS = ('GOI LOAN', 'GOI TBILL', 'TBILL', 'TREPS', 'GSEC',
                        'GOVT STOCK', 'GOVERNMENT', 'IRF',
                        'SOVEREIGN GOLD', ' INAV', ' NAV',
                        'GOI STRIPS')

    valid = []
    seen = set()
    for s in stocks:
        sym = (s.get('symbol') or '').strip().upper()
        name = (s.get('name') or '').strip()
        if not sym or not name:
            continue
        if len(sym) > 20:
            continue
        # Symbol must start with a letter (no govt securities like 182D030926-TB)
        if not sym[0].isalpha():
            continue
        # Must be alphanumeric with hyphens/ampersands/underscores
        if not all(c.isalnum() or c in '-&_' for c in sym):
            continue
        # Skip govt securities / bonds by suffix
        if any(sym.endswith(suf) for suf in EXCLUDE_SUFFIXES):
            continue
        # Skip by name keyword
        name_upper = name.upper()
        if any(kw in name_upper for kw in EXCLUDE_KEYWORDS):
            continue
        # Deduplicate
        if sym in seen:
            continue
        seen.add(sym)
        s['symbol'] = sym
        s['name'] = name
        s['exchange'] = 'NSE'
        valid.append(s)
    return valid


def save_stocks(stocks: list) -> None:
    """Save to nse_stocks.json."""
    # Sort alphabetically by symbol
    stocks.sort(key=lambda s: s['symbol'])

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Backup existing file
    if OUTPUT_PATH.exists():
        backup_path = OUTPUT_PATH.with_suffix('.json.bak')
        if backup_path.exists():
            backup_path.unlink()
        OUTPUT_PATH.rename(backup_path)
        logger.info(f"Backed up existing file to {backup_path.name}")

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(stocks, f, indent=2, ensure_ascii=False)

    logger.info(f"Saved {len(stocks)} stocks to {OUTPUT_PATH}")


def main():
    logger.info("=" * 60)
    logger.info("NSE Stock List Fetcher")
    logger.info("=" * 60)

    # 1. Try NSE India
    nse_stocks = fetch_from_nse_api()

    # 2. Try Zerodha instruments as supplement/fallback
    zerodha_stocks = fetch_from_zerodha_instruments()

    if nse_stocks and zerodha_stocks:
        stocks = merge_and_deduplicate(nse_stocks, zerodha_stocks)
        logger.info(f"Merged: {len(nse_stocks)} NSE + {len(zerodha_stocks)} Zerodha -> {len(stocks)} unique")
    elif nse_stocks:
        stocks = nse_stocks
    elif zerodha_stocks:
        stocks = zerodha_stocks
    else:
        logger.error("Both sources failed. Keeping existing file.")
        sys.exit(1)

    # 3. Validate
    stocks = validate_stocks(stocks)
    logger.info(f"After validation: {len(stocks)} stocks")

    if len(stocks) < 100:
        logger.error(f"Only {len(stocks)} stocks fetched — seems too few. Aborting to protect existing data.")
        sys.exit(1)

    # 4. Save
    save_stocks(stocks)

    # 5. Summary
    print(f"\n{'=' * 60}")
    print(f"Total stocks: {len(stocks)}")
    print(f"Output: {OUTPUT_PATH}")
    print(f"Sample (first 5):")
    for s in stocks[:5]:
        sector = f" [{s['sector']}]" if s.get('sector') else ''
        print(f"  {s['symbol']} - {s['name']}{sector}")
    print(f"{'=' * 60}")


if __name__ == '__main__':
    main()
