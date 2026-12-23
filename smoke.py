"""Run with the server on port 8765 and Playwright installed."""
from pathlib import Path
from shutil import which
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=which('chromium'), args=['--no-sandbox'])
    page = b.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(4000)
    page.goto('http://127.0.0.1:8765')
    page.wait_for_selector('.choice-btn')
    page.set_input_files('#txt', 'web/example.txt')
    with page.expect_response('**/run'):
        page.click('#generate')
    for _ in range(5):
        page.click('.choice-btn')
    page.click('#save')
    page.click('text=循原著前行')
    page.click('.choice-btn')
    assert '靠了岸' in page.inner_text('#text')
    page.click('#restore')
    page.click('text=留下另一封信')
    page.click('.choice-btn')
    assert '换我' in page.inner_text('#text')
    page.fill('#edit', page.input_value('#edit').replace('换我', '等我'))
    page.click('#apply')
    page.wait_for_selector('#text:has-text("等我")')
    with page.expect_download() as f:
        page.click('#export')
    page.set_input_files('#project',str(Path(f.value.path())))
    page.wait_for_selector('#text:has-text("雾港来信")')
    page.select_option('#node','8')
    page.click('#remove')
    page.wait_for_selector('#status:has-text("8 个节点")')
    page.select_option('#node','5')
    page.click('text=03　场景与立绘')
    png = page.locator('#stage').screenshot()
    for field in page.locator('#assets input').all()[:3]:
        # The controls are rebuilt after each assignment.
        field.set_input_files(dict(name='art.png', mimeType='image/png', buffer=png))
        page.wait_for_timeout(100)
    assert page.get_attribute('#portrait','src').startswith('data:image/png')
    assert 'data:image/png' in page.get_attribute('#stage','style')
    assert not errors, errors
    print('browser OK')
    b.close()
