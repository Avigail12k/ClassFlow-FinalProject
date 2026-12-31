"""Responsive analytics and drill-down checks against a disposable SQLite database."""
import tempfile
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server
from exer2WebAppStud import create_app
from test_analytics import seed


def main():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        app = create_app(dict(TESTING=True, SECRET_KEY='browser-test', LECTURER_PASSWORD='test-only',
                              DATABASE=str(Path(folder)/'test.db')))
        seed(app.extensions['attendance'])
        server = make_server('127.0.0.1',0,app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            browser = pw.chromium.launch(channel='msedge',headless=True)
            page = browser.new_page(viewport=dict(width=1366,height=900))
            page.set_default_timeout(5000)
            errors = []
            page.on('pageerror',lambda e: errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{server.server_port}/lecturer')
            page.get_by_label('Lecturer password',exact=True).fill('test-only')
            page.get_by_role('button',name='Open dashboard').click()
            page.get_by_role('link',name='Attendance Analytics',exact=True).click()
            expect(page.locator('.aa-stats')).to_contain_text('62.5%')
            for width in (1366,768,390,320):
                page.set_viewport_size(dict(width=width,height=900))
                page.evaluate('document.fonts.ready')
                page.screenshot(path=str(Path(tempfile.gettempdir())/f'analytics-{width}.png'))
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
                for mode in ['Monthly','Semester','Weekly']:
                    page.locator(f'[data-mode="{mode}"]').click()
                    expect(page.locator(f'[data-panel="{mode}"] circle')).to_have_count(5)
                    expect(page.locator(f'[data-panel="{mode}"]')).to_be_visible()
            page.get_by_role('link',name='Algorithms',exact=True).click()
            page.locator('summary').filter(has_text='Minimum').first.click()
            page.locator('[name=minimum]').fill('80')
            page.get_by_role('button',name='Save settings').click()
            expect(page.locator('.aa')).to_contain_text('Minimum 80%')
            page.locator('[name=status]').select_option('low')
            page.get_by_role('button',name='Apply filters').click()
            expect(page.locator('.aa-stats')).to_contain_text('40%')
            page.get_by_role('link',name='=Dana').first.click()
            expect(page.locator('.aa')).to_contain_text('Check-in (Israel)')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert not errors,errors
            browser.close()
        finally:
            server.shutdown()
            server.server_close()


if __name__=='__main__':
    main()
