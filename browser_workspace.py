"""Optional end-to-end test. Requires Playwright and installed Microsoft Edge."""

import os
import re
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
                lecturer = browser.new_page(viewport={"width": 1440, "height": 1000})
                lecturer.on("pageerror", lambda error: javascript_errors.append(str(error)))
                lecturer.set_default_timeout(5000)
                lecturer.goto(base + "/lecturer")
                lecturer.set_viewport_size({"width": 375, "height": 800})
                lecturer.get_by_label("Show password").check()
                expect(lecturer.locator("#password")).to_have_attribute("type", "text")
                lecturer.get_by_label("Lecturer password").fill("browser-test-password")
                lecturer.get_by_role("button", name="Open dashboard").click()
                def capture(label):
                    lecturer.evaluate("document.fonts.ready")
                    lecturer.screenshot(path=str(screenshots / f"workspace-{label}.png"), full_page=True, animations="disabled")
                    assert lecturer.evaluate("document.documentElement.scrollWidth <= innerWidth"), label
                expect(lecturer.locator(".metrics strong")).to_have_text(["0","0","0"])
                expect(lecturer.get_by_text("No sessions yet")).to_be_visible()
                lecturer.get_by_role("button", name="Create your first session").click()
                lecturer.keyboard.press("Escape")
                lecturer.get_by_role("button", name="Start a Class", exact=True).click()
                capture("form")
                lecturer.get_by_label("Class name").fill("Introduction to Software Engineering")
                lecturer.get_by_role("dialog").get_by_role("button", name="Start session").click()
                code = lecturer.locator(".join-code").inner_text()
                lecturer.goto(base + "/lecturer")
                expect(lecturer.locator(".metrics strong")).to_have_text(["1", "1", "0"])
                search = lecturer.locator("#session-search")
                row = lecturer.locator("[data-session]")
                search.fill("missing")
                expect(row).to_be_hidden()
                search.fill(code.lower())
                expect(row).to_be_visible()
                lecturer.locator("#session-status").select_option("Closed")
                expect(row).to_be_hidden()
                lecturer.locator("#reset-search").click()
                expect(row).to_be_visible()
                assert lecturer.evaluate("document.documentElement.scrollWidth <= innerWidth")
                repo = app.extensions["attendance"]
                assert repo.check_in(code, "test-1", "Test student") == "recorded"
                closed = repo.create_session("Linear Algebra")
                repo.close(repo.find_session(closed)["id"])
                repo.create_session("Data Structures and Algorithms")
                lecturer.reload()
                expect(lecturer.locator(".metrics strong")).to_have_text(["3", "2", "1"])
                expect(lecturer.locator("aside")).to_have_count(1)
                for width in [1440, 1024, 768, 390, 320]:
                    lecturer.set_viewport_size({"width":width,"height":900})
                    capture(width)
                    if width > 960:
                        lecturer.get_by_role("button",name="Collapse navigation").click()
                        lecturer.reload()
                        expect(lecturer.locator("body")).to_have_class(re.compile("nav-compact"))
                        lecturer.get_by_role("button",name="Expand navigation").click()
                    else:
                        lecturer.get_by_role("button",name="Open navigation").click()
                        expect(lecturer.get_by_role("button",name="Close navigation")).to_be_focused()
                        lecturer.keyboard.press("Escape")
                        expect(lecturer.get_by_role("button",name="Open navigation")).to_be_focused()
                lecturer.locator("#session-status").select_option("Closed")
                expect(lecturer.locator("[data-session]:visible")).to_have_count(1)
                search.fill("missing")
                lecturer.get_by_role("button",name="Clear filters").click()
                expect(lecturer.locator("[data-session]:visible")).to_have_count(3)
                lecturer.get_by_role("link",name="Linear Algebra").click()
                expect(lecturer.get_by_role("heading",name="Linear Algebra")).to_be_visible()
                lecturer.get_by_role("button",name="Open navigation").click()
                lecturer.get_by_role("link", name="Email verification", exact=True).click()
                expect(lecturer.get_by_role("heading", name="Email verification.")).to_be_visible()
                assert not javascript_errors, javascript_errors
                browser.close()
                print("Dashboard, session filters, navigation and settings passed at five widths.")
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    main()
