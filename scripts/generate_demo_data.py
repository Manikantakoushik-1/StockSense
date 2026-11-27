#!/usr/bin/env python3
"""Generate reproducible, entirely synthetic retail transaction lines for scale demonstrations."""
import argparse
import csv
from datetime import date, timedelta
from pathlib import Path
import random

# SKU, product, category, selling price in INR, unit cost, relative demand weight.
CATALOG = [
    ('SKU-301','Wireless Mouse','Accessories',599,310,16),
    ('SKU-302','Mechanical Keyboard','Accessories',1899,1120,9),
    ('SKU-303','Laptop Stand','Accessories',899,460,10),
    ('SKU-304','USB-C Hub','Electronics',1299,720,11),
    ('SKU-305','Webcam','Electronics',1599,890,6),
    ('SKU-306','USB-C Cable','Accessories',399,130,17),
    ('SKU-307','Bluetooth Speaker','Electronics',2199,1390,4),
    ('SKU-308','Noise-Isolating Earphones','Audio',999,540,8),
    ('SKU-309','Wireless Headphones','Audio',2999,1790,4),
    ('SKU-310','Portable SSD','Storage',4499,3150,3),
    ('SKU-311','USB Flash Drive','Storage',649,350,10),
    ('SKU-312','Monitor Light Bar','Accessories',1799,1080,5),
]
FIELDS=['Date','Transaction ID','Product ID','Product','Category','Quantity','Unit Price','Unit Cost','Current Stock']


def generate(path: Path, days: int, orders_per_day: int, seed: int, end_date: date):
    rng = random.Random(seed)
    first_date = end_date - timedelta(days=days-1)
    stock = {row[0]: 200 for row in CATALOG}
    rows = baskets = 0
    with path.open('x', newline='', encoding='utf-8') as f:
        writer = csv.writer(f); writer.writerow(FIELDS)
        for day_index in range(days):
            current = first_date + timedelta(days=day_index)
            # Weekly deliveries and changing popularity; this is simulated behavior, not actual POS data.
            if day_index % 7 == 0:
                for sku, *_ in CATALOG:
                    stock[sku] += max(0, 220-stock[sku])
            weekend = current.weekday() >= 5
            demand_weights = [row[5] * (1.4 if weekend and row[2]=='Audio' else 1) * (1.25 if day_index >= days//2 and row[0]=='SKU-304' else 1) for row in CATALOG]
            day_orders = max(1, round(orders_per_day*(1.25 if weekend else 1)*rng.uniform(.85,1.15)))
            for order in range(1,day_orders+1):
                basket_size = rng.choices([1,2,3,4],weights=[35,42,18,5])[0]
                selected = []
                # Draw distinct products per basket; introduce some plausible cross-selling co-occurrence.
                for _ in range(basket_size):
                    candidates = [i for i,row in enumerate(CATALOG) if row[0] not in selected and stock[row[0]]>0]
                    if not candidates: break
                    weights = [demand_weights[i] * (3 if CATALOG[i][0]=='SKU-306' and 'SKU-304' in selected else 1) for i in candidates]
                    selected.append(CATALOG[rng.choices(candidates,weights=weights)[0]][0])
                if not selected: continue
                baskets += 1
                order_id=f'SYN-{current:%Y%m%d}-{order:04d}'
                for sku in selected:
                    _,product,category,price,cost,_=next(item for item in CATALOG if item[0]==sku)
                    quantity=min(stock[sku],rng.choices([1,2,3],weights=[82,15,3])[0])
                    stock[sku]-=quantity
                    discount=.1 if day_index%30 in (27,28,29) and category in ('Accessories','Audio') else 0
                    writer.writerow([current.isoformat(),order_id,sku,product,category,quantity,f'{price*(1-discount):.2f}',f'{cost:.2f}',stock[sku]])
                    rows+=1
    return rows,baskets


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,default=Path('sample_scale_retail.csv'))
    p.add_argument('--days',type=int,default=180)
    p.add_argument('--orders-per-day',type=int,default=45)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--end-date',type=date.fromisoformat,default=date(2026,10,29))
    args=p.parse_args()
    if not 1<=args.days<=365 or not 1<=args.orders_per_day<=200:
        p.error('days must be 1–365 and orders per day must be 1–200.')
    if args.output.exists(): p.error('Output already exists; choose a new filename.')
    n,b=generate(args.output,args.days,args.orders_per_day,args.seed,args.end_date)
    print(f'Synthetic CSV: {n:,} sales lines, {b:,} baskets, {args.days} days; {len(CATALOG)} catalog SKUs. No real customer or business data.')
