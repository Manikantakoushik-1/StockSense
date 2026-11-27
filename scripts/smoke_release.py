#!/usr/bin/env python3
"""Exercise the deployed HTTP API with a disposable synthetic dataset; no third-party dependencies."""
import argparse
import csv
import getpass
import io
import json
import math
import os
from pathlib import Path
import statistics
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def sample_bytes(run_id):
    with (ROOT / 'sample_business_insights.csv').open(encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        output = io.StringIO(newline='')
        writer = csv.DictWriter(output, fieldnames=reader.fieldnames)
        writer.writeheader()
        for row in reader:
            row['Transaction ID'] = run_id + '-' + row['Transaction ID']
            writer.writerow(row)
        return output.getvalue().encode('utf-8')


class API:
    def __init__(self, base_url):
        self.base = base_url.rstrip('/')
        self.token = None

    def request(self, path, *, method='GET', body=None, data=None, expected=200, content_type=None):
        headers = {'Accept': 'application/json'}
        if self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        if body is not None:
            data = json.dumps(body).encode(); content_type = 'application/json'
        if content_type:
            headers['Content-Type'] = content_type
        req = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=180) as response:
                status, raw, received_headers = response.status, response.read(), response.headers
        except HTTPError as error:
            status, raw, received_headers = error.code, error.read(), error.headers
        if status != expected:
            # Do not print response payloads, bearer credentials, or uploaded data.
            raise RuntimeError(f'{method} {path}: expected {expected}, got {status}')
        if not raw:
            return None, received_headers
        if 'application/json' in received_headers.get('Content-Type', ''):
            return json.loads(raw), received_headers
        return raw, received_headers


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(args):
    api = API(args.base_url)
    p = '/api/v1'
    api.request('/healthz')
    _, h = api.request('/')
    check(h.get('X-Content-Type-Options') == 'nosniff', 'Missing Nginx security header')
    check("frame-ancestors 'none'" in h.get('Content-Security-Policy', ''), 'Missing frame protection')
    _, h = api.request(p + '/health/ready')
    check(h.get('X-Request-ID'), 'API request ID missing')
    api.request(p + '/datasets', expected=401)
    api.request(p + '/not-a-route', expected=404)
    api.request('/assets/not-a-real-bundle.js', expected=404)
    print('PASS: reverse proxy, health, security headers, protected routes')
    username = os.getenv('STOCKSENSE_SMOKE_USERNAME') or input('StockSense username: ')
    password = os.getenv('STOCKSENSE_SMOKE_PASSWORD') or getpass.getpass('Password: ')
    login, _ = api.request(p + '/auth/login', method='POST', body={'username':username,'password':password})
    api.token = login['access_token']
    del password, login
    api.request(p + '/auth/me')
    run_id = 'smoke-' + uuid4().hex[:12]
    boundary = uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{run_id}.csv"\r\nContent-Type: text/csv\r\n\r\n'.encode()
            + sample_bytes(run_id) + f'\r\n--{boundary}--\r\n'.encode())
    dataset = None
    try:
        uploaded, _ = api.request(p + '/datasets/upload', method='POST', data=body,
                                  content_type='multipart/form-data; boundary=' + boundary, expected=201)
        check(not uploaded['duplicate'], 'Refusing to modify an existing dataset')
        dataset = p + '/datasets/' + uploaded['dataset']['id']
        check(uploaded['dataset']['accepted_rows'] == 450, 'Unexpected imported record count')
        preview, _ = api.request(dataset + '/preview')
        check(preview['total_rows'] == 450, 'Unexpected preview record count')
        if os.getenv('STOCKSENSE_SMOKE_MEMBER'):
            member = API(args.base_url)
            member_login, _ = member.request(p + '/auth/login', method='POST', body={
                'username': os.environ['STOCKSENSE_SMOKE_MEMBER'],
                'password': os.environ['STOCKSENSE_SMOKE_MEMBER_PASSWORD'],
            })
            member.token = member_login['access_token']
            try:
                member.request(dataset, expected=404)
                member.request(dataset + '/insights', expected=404)
                member.request(dataset, method='DELETE', expected=404)
                print('PASS: separate-account dataset isolation')
            finally:
                member.request(p + '/auth/logout', method='POST', expected=204)
        api.request(dataset + '/analytics/overview')
        api.request(dataset + '/analytics/trends')
        api.request(dataset + '/inventory/overview')
        api.request(dataset + '/inventory/items/SKU-202/policy', method='PUT', body={'lead_time_days':7,'service_level':0.95,'review_period_days':7})
        movement, _ = api.request(dataset + '/inventory/items/SKU-202/movements', method='POST', body={'movement_type':'receipt','quantity':2,'reason':'Release smoke test'}, expected=201)
        check(movement['quantity_after'] - movement['quantity_before'] == 2, 'Incorrect receipt delta')
        api.request(dataset + '/marketing/growth')
        api.request(dataset + '/marketing/discount-simulation', method='POST', body={'product_key':'SKU-202','discount_pct':10})
        pairs, _ = api.request(dataset + '/marketing/associations')
        check(len(pairs['pairs']) > 0, 'No basket associations')
        insights, _ = api.request(dataset + '/insights?window_days=30&include_forecasts=true')
        check(len(insights['recommendations']) > 0, 'No business recommendations')
        print('PASS: CSV, analytics, inventory receipt and PUT, marketing, insights')
        # This uses the real job API and the separate worker process.
        job, _ = api.request(dataset + '/forecast/jobs', method='POST', body={'product':'Wireless Mouse','horizon_days':7}, expected=202)
        deadline = time.monotonic() + 180
        while job['state'] not in ('completed','failed'):
            check(time.monotonic() < deadline, 'Forecast job did not finish; inspect worker logs')
            time.sleep(1)
            job, _ = api.request(dataset + '/forecast/jobs/' + job['id'])
        check(job['state'] == 'completed' and job['result'], 'Forecast job failed')
        check(job['result']['horizon_days'] == 7, 'Unexpected forecast horizon')
        print('PASS: background Random Forest forecasting')
        if args.bench_requests:
            # Deliberately modest sequential requests; this is a latency sample, not capacity testing.
            timings = []
            for _ in range(args.bench_requests):
                started = time.perf_counter()
                api.request(dataset + '/analytics/overview')
                timings.append((time.perf_counter() - started) * 1000)
                time.sleep(.07)
            timings.sort()
            print(f'Latency sample ({len(timings)} sequential requests): p50={statistics.median(timings):.1f} ms; p95={timings[math.ceil(.95*len(timings))-1]:.1f} ms; max={timings[-1]:.1f} ms')
    finally:
        if dataset:
            api.request(dataset, method='DELETE', expected=204)
            print('PASS: removed only the disposable smoke dataset')
        if api.token:
            api.request(p + '/auth/logout', method='POST', expected=204)
            api.request(p + '/auth/me', expected=401)
            api.token = None
    print('PASS: logout and revoked token; release HTTP smoke completed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:8080')
    parser.add_argument('--bench-requests', type=int, choices=range(0, 101), default=0, metavar='0..100')
    args = parser.parse_args()
    # Do not send credentials over unencrypted remote HTTP.
    from urllib.parse import urlparse
    parsed = urlparse(args.base_url)
    if parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in ('127.0.0.1','localhost','::1')):
        parser.error('Remote smoke endpoints must use HTTPS.')
    run(args)
