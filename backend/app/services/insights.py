"""Read-only cross-module decision support. No actions are executed automatically."""
from datetime import timedelta, datetime, timezone
from collections import defaultdict
from hashlib import sha256
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.models import Dataset, SalesRecord
from app.services.analytics import get_analytics_overview
from app.services.inventory import get_inventory_overview, _all_item_views
from app.services.marketing import get_product_growth, get_product_associations, simulate_discount
from app.services.forecasting import get_forecast_products, get_product_observations, generate_product_forecast, ForecastError

RULES_VERSION = '1.0.0'
MAX_FORECASTS = 3
MAX_DISCOUNTS = 3
PRIORITIES = {'High': 0, 'Medium': 1, 'Low': 2}


class InsightsError(ValueError):
    pass


def build_insights(db: Session, dataset: Dataset, *, window_days: int = 30, include_forecasts: bool = True) -> dict:
    if not dataset.date_min or not dataset.date_max or dataset.date_min > dataset.date_max:
        raise InsightsError('Dataset has no valid transaction date range.')
    if not 1 <= window_days <= 90:
        raise InsightsError('Window must be between 1 and 90 days.')
    end = dataset.date_max
    # Short histories use at most half the observed span, leaving a comparable prior window.
    span = (end - dataset.date_min).days + 1
    days = min(window_days, max(1, span // 2))
    start = end - timedelta(days=days - 1)
    comparison_start = start - timedelta(days=days)
    sales = get_analytics_overview(db, dataset, start, end)
    growth = get_product_growth(db, dataset, start, end)
    inventory = get_inventory_overview(db, dataset)
    _, _, _, inventory_rows = _all_item_views(db, dataset.id)
    stock = {row['product_key']: row for row in inventory_rows}
    previous_rows = db.scalar(select(func.count(SalesRecord.id)).where(
        SalesRecord.dataset_id == dataset.id, SalesRecord.transaction_date >= comparison_start,
        SalesRecord.transaction_date < start)) or 0
    comparable = comparison_start >= dataset.date_min and previous_rows > 0 and sales['sales_records'] > 0
    warnings = list(inventory['warnings'])
    warnings.append('Sales and growth use the latest historical window; inventory is the current recorded stock snapshot and basket associations use the full dataset. Verify stock and history freshness before acting.')
    if not comparable:
        warnings.append('A complete observed comparison window is unavailable; growth-based recommendations are suppressed.')
        for field in ('revenue', 'units_sold', 'transactions', 'average_order_value', 'gross_profit'):
            if sales[field] is not None:
                sales[field]['previous'] = None
                sales[field]['change_pct'] = None
    else:
        warnings.append('Period comparisons use recorded sales, not proof that every trading day was captured.')
    for field in ('gross_profit_note', 'transaction_count_note'):
        if sales[field]: warnings.append(sales[field])
    recs = []

    def add(rule, priority, area, title, reason, action, evidence, key=None, identity=None):
        recs.append({'id': sha256(f'{rule}:{identity or key or "dataset"}'.encode()).hexdigest()[:20],
                     'priority': priority, 'area': area, 'title': title, 'reason': reason,
                     'action': action, 'product_key': key,
                     'evidence': [{'label': label, 'value': str(value)} for label, value in evidence]})

    def money(x): return f'INR {x:,.2f}'
    def pct(x): return f'{x:.2f}%'
    total = sales['revenue']['current'] or 0
    delta = sales['revenue']['change_pct']
    if comparable and delta is not None and delta <= -10:
        add('revenue-decline', 'High' if delta <= -25 else 'Medium', 'Sales', 'Investigate revenue decline',
            'Revenue fell against the immediately preceding equal-length window.',
            'Check product availability, transaction completeness and category performance before changing prices.',
            [('Current revenue', money(total)), ('Prior revenue', money(sales['revenue']['previous'])), ('Change', pct(delta))])
    if sales['gross_profit'] is None:
        add('missing-cost', 'Medium', 'Data quality', 'Complete unit-cost data', 'Gross profit is unavailable for the selected sales period.',
            'Import or correct missing unit costs before making margin-based decisions.', [('Cost coverage', 'Incomplete')])
    elif sales['gross_profit']['current'] < 0:
        add('negative-margin', 'High', 'Sales', 'Investigate negative gross profit', 'Recorded costs exceed revenue in this period.',
            'Audit price and cost fields and identify loss-making products.', [('Gross profit', money(sales['gross_profit']['current']))])
    if dataset.rejected_rows:
        add('rejected-rows', 'Medium', 'Data quality', 'Review rejected transactions', 'Invalid source rows were excluded during ingestion.',
            'Review the Data management quality report and correct the original file.', [('Rejected rows', dataset.rejected_rows), ('Received rows', dataset.rows_received)])
    if inventory_rows and inventory['summary']['demand_day_coverage_pct'] < 30:
        add('sparse-history', 'Medium', 'Data quality', 'Verify missing trading dates', 'Historical stock calculations assume unrecorded dates represent zero demand.',
            'Confirm complete trading-day coverage before relying on replenishment or forecasts.', [('Average sales-day coverage', pct(inventory['summary']['demand_day_coverage_pct']))])
    for row in inventory_rows:
        key, product, status = row['product_key'], row['product'], row['status']
        if status == 'Stock unavailable':
            add('unknown-stock', 'Medium', 'Inventory', f'Count stock: {product}', 'Current stock is not recorded.',
                'Perform a physical count before planning replenishment.', [('SKU', key), ('Stock status', status)], key)
        elif status in ('Out of stock', 'Reorder now', 'Low stock'):
            priority = 'High' if status in ('Out of stock', 'Reorder now') else 'Medium'
            add('stock-risk', priority, 'Inventory', f'Review replenishment: {product}', f'Inventory policy classifies this SKU as {status.lower()}.',
                'Verify physical stock, supplier lead time and incoming orders; review the suggested quantity before ordering.',
                [('SKU', key), ('Available units', row['available_quantity']), ('Inventory position', row['inventory_position']),
                 ('Reorder point', row['reorder_point']), ('Suggested units', row['recommended_order_quantity']),
                 ('Sales-day coverage', pct(row['sales_day_coverage_pct']))], key)
    products = sorted(growth['items'], key=lambda p: (-p['current_revenue'], p['product_key']))
    # Keep SKU identity for joins. Product names alone are not necessarily unique.
    signals = []
    decline_candidates = []
    for p in products:
        key = p['product_key']; row = stock.get(key)
        share = p['current_revenue'] / total * 100 if total > 0 else None
        change = p['change_pct'] if comparable else None
        signals.append({'product_key': key, 'product': p['product'], 'category': p['category'],
                        'revenue': p['current_revenue'], 'revenue_share_pct': round(share, 2) if share is not None else None,
                        'growth_pct': change, 'inventory_status': row['status'] if row else None})
        if change is not None and change <= -10 and p['previous_revenue'] > 0:
            add('product-decline', 'Medium', 'Sales', f'Investigate declining SKU: {p["product"]}',
                'Recorded SKU revenue decreased versus the prior window.',
                'Review availability, demand, pricing and data completeness; do not assume the cause.',
                [('SKU', key), ('Revenue change', pct(change)), ('Previous revenue', money(p['previous_revenue'])), ('Current revenue', money(p['current_revenue']))], key)
            if row and row['status'] == 'Healthy' and p['current_units'] > 0:
                decline_candidates.append(p)
    if signals and signals[0]['revenue_share_pct'] is not None and signals[0]['revenue_share_pct'] >= 40 and len(signals) > 1:
        top = signals[0]
        add('concentration', 'Medium', 'Sales', 'Review revenue concentration', 'One SKU contributes at least 40% of selected-window revenue.',
            'Monitor availability and supplier dependence; assess whether diversification is appropriate.',
            [('Product', top['product']), ('Revenue share', pct(top['revenue_share_pct']))], top['product_key'])
    for p in decline_candidates[:MAX_DISCOUNTS]:
        scenario = simulate_discount(db, dataset, product_key=p['product_key'], discount_pct=10, start_date=start, end_date=end)
        uplift = scenario['required_volume_uplift_pct']
        if scenario['break_even_possible'] and uplift is not None and uplift <= 50:
            add('discount-test', 'Low', 'Marketing', f'Evaluate a 10% promotion: {p["product"]}',
                'A 10% price reduction retains positive unit margin in the historical what-if calculation.',
                'Only consider a controlled promotion after validating achievable volume uplift; no demand response is predicted.',
                [('Discount', '10%'), ('Required volume uplift', pct(uplift)), ('Same-volume gross profit', money(scenario['projected_gross_profit_same_volume']))], p['product_key'])
    baskets = get_product_associations(db, dataset, min_support_pct=5, min_confidence_pct=20, limit=25)
    if baskets['identified_basket_count'] < 10 and baskets['available']:
        warnings.append('Fewer than 10 identified transaction baskets; bundle recommendations are suppressed.')
    if baskets['note']:
        warnings.append(baskets['note'])
    for pair in [p for p in baskets['pairs'] if p['lift'] >= 1.5 and p['pair_count'] >= 3][:5]:
        if baskets['identified_basket_count'] < 10: break
        # Do not promote unavailable or at-risk stock.
        a, b = stock.get(pair['product_a_key']), stock.get(pair['product_b_key'])
        if not a or not b or a['status'] != 'Healthy' or b['status'] != 'Healthy': continue
        add('bundle', 'Low', 'Marketing', f'Evaluate bundle: {pair["product_a"]} + {pair["product_b"]}',
            'Products co-occur more often than expected under independence in identified historical baskets.',
            'Test cross-selling with margin and stock checks; association does not establish causation.',
            [('Joint baskets', pair['pair_count']), ('Support', pct(pair['support_pct'])), ('Lift', f'{pair["lift"]:.2f}×'), ('Identified baskets', baskets['identified_basket_count'])],
            identity=repr((pair['product_a_key'], pair['product_b_key'])))
    forecasts = []
    if include_forecasts:
        candidates = {p['product']: p for p in get_forecast_products(db, dataset.id)}
        # Forecast service groups by name; reject ambiguous names across the full sales history.
        key_expr = func.coalesce(func.nullif(func.trim(SalesRecord.product_id), ''), SalesRecord.product)
        name_keys = defaultdict(set)
        key_names = defaultdict(set)
        for name, key in db.execute(select(SalesRecord.product, key_expr).where(SalesRecord.dataset_id == dataset.id).distinct()):
            name_keys[name].add(key)
            key_names[key].add(name)
        # Risk SKUs first, then current revenue. Bounded work per request.
        ranked = sorted(signals, key=lambda p: (0 if p['inventory_status'] in ('Out of stock', 'Reorder now', 'Low stock') else 1, -p['revenue'], p['product_key']))
        for p in ranked[:MAX_FORECASTS]:
            key, name = p['product_key'], p['product']; row = stock.get(key)
            signal = {'product': name, 'product_key': key, 'available_units': row['available_quantity'] if row else None, 'status': 'Unavailable'}
            candidate = candidates.get(name)
            if not candidate or name_keys[name] != {key} or key_names[key] != {name}:
                signal['note'] = 'Product name and SKU are not a one-to-one match; forecast comparison suppressed.'
            elif not candidate['eligible']:
                signal['note'] = candidate['eligibility_message'] or 'Insufficient history.'
            else:
                try:
                    f = generate_product_forecast(get_product_observations(db, dataset.id, name), name, horizon_days=7)
                except ForecastError as exc:
                    signal['note'] = str(exc)
                else:
                    predicted = round(sum(x['predicted_demand'] for x in f['future']), 2)
                    evaluation = f['evaluation']; coverage = f['coverage']['sales_day_coverage_pct']
                    signal.update(forecast_from=f['future'][0]['date'], forecast_to=f['future'][-1]['date'], predicted_units=predicted,
                                  coverage_pct=coverage, model_mae=evaluation['model_mae'], baseline_mae=evaluation['baseline_mae'])
                    if f['coverage']['last_sale_date'] != end or coverage < 30 or not evaluation['model_beats_baseline'] or signal['available_units'] is None:
                        signal.update(status='Caution', note='Stock-risk comparison withheld: check forecast date alignment, sales-day coverage, baseline performance and stock availability. ' + ' '.join(f['warnings']))
                    elif predicted > signal['available_units']:
                        signal.update(status='Review risk', note='Forecast exceeds currently available units; incoming orders and stock snapshot timing are not modeled.')
                        add('forecast-shortfall', 'Medium', 'Forecast', f'Review forecast coverage: {name}',
                            'Seven-day estimated sales exceed recorded available stock; the model beat the baseline on its holdout.',
                            'Verify stock snapshot date, inbound stock and forecast uncertainty; do not automatically order.',
                            [('Predicted units', predicted), ('Available units', signal['available_units']), ('Holdout MAE', evaluation['model_mae']), ('Baseline MAE', evaluation['baseline_mae'])], key)
                    else:
                        signal.update(status='No modeled shortfall', note='Estimated seven-day units do not exceed recorded available stock. This is not a stockout guarantee.')
            forecasts.append(signal)
        if not forecasts: warnings.append('No products available for forecast screening.')
    recs.sort(key=lambda r: (PRIORITIES[r['priority']], r['area'], r['title'], r['id']))
    return {'dataset_id': dataset.id, 'dataset_name': dataset.name, 'generated_at': datetime.now(timezone.utc),
            'rules_version': RULES_VERSION, 'window_days': days, 'comparison_available': comparable, 'sales': sales,
            'inventory': inventory['summary'], 'products': signals, 'forecast_enabled': include_forecasts, 'forecasts': forecasts,
            'recommendations': recs, 'counts': {p: sum(r['priority'] == p for r in recs) for p in PRIORITIES}, 'warnings': warnings}
