"""Optional end-to-end test. Requires Playwright and installed Microsoft Edge."""

import os
from pathlib import Path
import tempfile
import threading

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server

from exer2WebAppStud import create_app


def main():
    with tempfile.TemporaryDirectory() as directory:
        app = create_app(dict(TESTING=True, SECRET_KEY="browser-test-only",
            LECTURER_PASSWORD="browser-test-password", DATABASE=str(Path(directory) / "test.sqlite3")))
        server = make_server("127.0.0.1", 0, app, threaded=True)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        base = f"http://127.0.0.1:{server.server_port}"
        screenshots = Path(os.environ.get("TEMP", directory)) / "exer2-preview"
        screenshots.mkdir(exist_ok=True)
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                javascript_errors = []
                for width in (1366, 390, 320):
                    page = browser.new_page(viewport={"width":width,"height":860})
                    page.set_default_timeout(5000)
                    page.on("pageerror", lambda error: javascript_errors.append(str(error)))
                    def capture(screen):
                        page.screenshot(path=str(screenshots / f"{screen}-{width}.png"), full_page=True)
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), screen
                    def check_busy(expected):
                        # Observe the form after its handler runs, without sending a second request.
                        result = page.locator('form[data-busy]').evaluate("""form => {
                            form.addEventListener('submit', e => e.preventDefault(), {once:true});
                            form.requestSubmit();
                            const btn = form.querySelector('button[type=submit]');
                            const state = [btn.disabled, btn.innerText, form.getAttribute('aria-busy')];
                            window.dispatchEvent(new Event('pageshow'));
                            return state;
                        }""")
                        assert result == [True, expected, 'true'], result
                    page.goto(base + "/lecturer")
                    capture("signin")
                    assert page.locator(".campus img").evaluate("el=>el.naturalWidth>0")
                    page.get_by_role("button",name="Open dashboard").click()
                    expect(page.locator("#password-error")).to_contain_text("Enter your")
                    page.get_by_label("Lecturer password").fill("wrong")
                    page.get_by_role("button",name="Open dashboard").click()
                    expect(page.locator("#password-error")).to_contain_text("Incorrect")
                    page.get_by_label("Lecturer password").fill("browser-test-password")
                    check_busy("Signing in\u2026")
                    page.get_by_role("button",name="Open dashboard").click()
                    profile = page.locator(".profile-menu summary")
                    profile.click()
                    page.keyboard.press("Escape")
                    expect(page.locator(".profile-panel")).to_be_hidden()
                    profile.click()
                    page.locator(".profile-panel").get_by_role("link",name="Account settings").click()
                    page.get_by_label("Display name").fill("Dana Lee")
                    page.get_by_label("Academic email").fill("wrong")
                    page.get_by_role("button",name="Save changes").click()
                    expect(page.locator("#email-error")).to_contain_text("valid email")
                    page.get_by_label("Academic email").fill("dana@example.edu")
                    page.get_by_label("Department").fill("Mathematics")
                    check_busy("Saving\u2026")
                    page.get_by_role("button",name="Save changes").click()
                    expect(page.get_by_role("alert").filter(has_text="saved")).to_be_visible()
                    expect(profile).to_contain_text("DL")
                    capture("account")
                    profile.click()
                    capture("menu")
                    page.locator(".profile-panel button").click()
                    page.goto(base + "/lecturer/account")
                    expect(page.locator("#password")).to_be_visible()
                    page.close()
                assert not javascript_errors, javascript_errors
                browser.close()
                print("Login, profile and settings passed at all three widths.")
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    main()
