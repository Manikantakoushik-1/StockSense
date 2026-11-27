#!/usr/bin/env python3
"""Optional Chromium UI acceptance test. Run only in an isolated demo/test account."""
import os
import tempfile
from pathlib import Path
from uuid import uuid4
from playwright.sync_api import sync_playwright, expect
from smoke_release import sample_bytes

url = os.getenv('STOCKSENSE_BROWSER_URL', 'http://127.0.0.1:8080')
from urllib.parse import urlparse
parsed = urlparse(url)
if parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in ('127.0.0.1','localhost','::1')):
    raise SystemExit('Remote browser test endpoints must use HTTPS.')
username = os.environ['STOCKSENSE_SMOKE_USERNAME']
password = os.environ['STOCKSENSE_SMOKE_PASSWORD']
name = 'browser-' + uuid4().hex[:12]
with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
    data = Path(temp) / (name + '.csv'); data.write_bytes(sample_bytes(name))
    browser = pw.chromium.launch(headless=True)
    page = browser.new_page(accept_downloads=True, viewport={'width':1440,'height':1000})
    page.set_default_timeout(45000)
    page.goto(url)
    expect(page.get_by_role('heading', name='Sign in to StockSense')).to_be_visible()
    page.get_by_label('Username').fill(username)
    page.get_by_label('Password').fill(password)
    page.get_by_role('button', name='Sign in').click()
    expect(page.get_by_role('heading', name='Imported datasets')).to_be_visible()
    page.locator('input[type=file]').set_input_files(str(data))
    row = page.locator('tr').filter(has_text=name)
    expect(row).to_be_visible()
    # Each page loads its latest dataset, which is the newly created test dataset.
    try:
        for nav, heading in [
            ('Sales analytics','Revenue over time'),
            ('Demand forecasting','Future demand outlook'),
            ('Inventory','Stock positions & reorder recommendations'),
            ('Product growth','Product growth breakdown'),
            ('Business insights','Prioritized action center'),
        ]:
            page.locator('nav.side-nav').get_by_role('button', name=nav, exact=True).click()
            expect(page.get_by_role('heading', name=heading, exact=True)).to_be_visible(timeout=120000)
            print('PASS: browser ' + nav)
        with page.expect_download() as download_info:
            page.get_by_role('button', name='Export CSV').click()
        download = download_info.value
        expect(page.get_by_role('heading', name='Prioritized action center')).to_be_visible()
        assert download.suggested_filename.endswith('.csv')
        print('PASS: browser CSV report download')
    finally:
        page.locator('nav.side-nav').get_by_role('button', name='Data management', exact=True).click()
        expect(row).to_be_visible()
        page.once('dialog', lambda dialog: dialog.accept())
        row.get_by_title('Delete dataset').click()
        expect(row).to_have_count(0)
        page.get_by_role('button', name='Sign out').click()
        expect(page.get_by_role('heading', name='Sign in to StockSense')).to_be_visible()
        browser.close()
print('PASS: browser end-to-end test')
