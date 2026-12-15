"""
Multibagger Penny Stock Scanner for NSE/BSE
Criteria:
- CMP < ₹100
- Debt-to-equity < 0.5
- Positive net worth
- Revenue & Net profit growth YoY > 10%
- No auditor qualifications or regulatory penalties (last 3 years)
- Sector: positive outlook
- Promoter holding > 40%, pledge < 5%
- Increasing FII/DII holdings (last 4 quarters)
- PEG < 1, ROE > 15%
- Recent positive news/triggers
"""

from typing import List, Dict

def scan_multibagger_stocks(stock_data: List[Dict]) -> List[Dict]:
    """
    Filters stocks based on updated multibagger criteria:
    - ROCE > 15% for last 3 years
    - Debt-to-Equity < 0.5
    - 5-Year Earnings CAGR > 20%
    - Positive Free Cash Flow trend
    - Promoter holding > 50% and increasing
    - PE ratio < Sector PE
    - Operating in sectors with projected 10%+ CAGR
    - (Optional) Insider buying in last 6 months
    Args:
        stock_data: List of dicts with all required stock fields.
    Returns:
        List of dicts for stocks passing all filters.
    """
    result = []
    for stock in stock_data:
        try:
            criteria = [
                False,  # 0: ROCE > 15% for last 3 years
                False,  # 1: Debt-to-Equity < 0.5
                False,  # 2: 5-Year Earnings CAGR > 20%
                False,  # 3: Positive Free Cash Flow trend (last 3 years)
                False,  # 4: Promoter holding > 50% and increasing
                False,  # 5: PE ratio < Sector PE
                False,  # 6: Sector with projected 10%+ CAGR
                False   # 7: Insider buying in last 6 months (optional)
            ]
            # 1. ROCE > 15% for last 3 years
            roce_3y = stock.get('roce_3y', [0, 0, 0])
            if isinstance(roce_3y, list) and all(x > 15 for x in roce_3y):
                criteria[0] = True
            # 2. Debt-to-Equity < 0.5
            if stock.get('de_ratio', 1) < 0.5:
                criteria[1] = True
            # 3. 5-Year Earnings CAGR > 20%
            if stock.get('earnings_cagr_5y', 0) > 20:
                criteria[2] = True
            # 4. Positive Free Cash Flow trend (last 3 years)
            fcf_trend = stock.get('fcf_trend', [0, 0, 0])
            if isinstance(fcf_trend, list) and all(x > 0 for x in fcf_trend):
                criteria[3] = True
            # 5. Promoter holding > 50% and increasing
            promoter_holding = stock.get('promoter_holding', [0, 0, 0])
            if (
                isinstance(promoter_holding, list)
                and promoter_holding[-1] > 50
                and promoter_holding[-1] > promoter_holding[0]
            ):
                criteria[4] = True
            # 6. PE ratio < Sector PE
            if stock.get('pe', 100) < stock.get('sector_pe', 100):
                criteria[5] = True
            # 7. Sector with projected 10%+ CAGR
            if stock.get('sector_cagr_proj', 0) >= 10:
                criteria[6] = True
            # 8. Insider buying in last 6 months (optional)
            if 'insider_buying_6m' in stock:
                if stock.get('insider_buying_6m', False):
                    criteria[7] = True
            else:
                criteria[7] = True  # If not present, don't penalize

            # Win chance logic

            matched = sum(criteria[:4])
            win_chance = 0
            if all(criteria):
                win_chance = 100
            elif sum(criteria[:4]) == 4:
                win_chance = 80
            elif sum(criteria[:3]) == 3:
                win_chance = 70
            elif sum(criteria) == 3:
                win_chance = 30
            else:
                continue  # Skip if not enough criteria

            stock_out = dict(stock)
            stock_out['win_chance'] = win_chance
            stock_out['criteria_matched'] = sum(criteria)
            stock_out['criteria_total'] = len(criteria)
            result.append(stock_out)
        except Exception:
            continue
    return result

# Example usage (to be replaced with real data integration)
if __name__ == "__main__":
    sample_data = [
        {
            'name': 'ABC Ltd', 'cmp': 85, 'de_ratio': 0.3, 'net_worth': 100,
            'revenue_growth_yoy': 15, 'profit_growth_yoy': 12, 'auditor_qualification': False,
            'reg_penalty_3y': False, 'sector_positive': True, 'promoter_holding': 55,
            'promoter_pledge': 0, 'fii_dii_increasing': True, 'peg': 0.8, 'roe': 18,
            'positive_news': True
        },
        # ... more stocks
    ]
    print(scan_multibagger_stocks(sample_data))
