"""Optional end-to-end test. Requires Playwright and installed Microsoft Edge."""

import os
from pathlib import Path
import tempfile
import threading

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server

from exer2WebAppStud import create_app
from test_email_verification import FakeMailer


def main():
    with tempfile.TemporaryDirectory() as directory:
        mail = FakeMailer()
        app = create_app(dict(TESTING=True, MAILER=mail, SECRET_KEY="browser-test-only",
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
                lecturer.goto(base + "/lecturer")
                lecturer.set_default_timeout(5000)
                lecturer.get_by_label("Lecturer password").fill("browser-test-password")
                lecturer.get_by_role("button", name="Open dashboard").click()
                lecturer.get_by_role("button", name="Start a Class", exact=True).click()
                lecturer.get_by_label("Class name").fill("Networks - Week 1")
                lecturer.get_by_role("dialog").get_by_role("button", name="Start session").click()
                join_url = lecturer.locator(".share-link").get_attribute("href")
                lecturer.get_by_role("link", name="Students", exact=True).click()
                expect(lecturer.get_by_text("Build your course roster")).to_be_visible()
                button = lambda name: lecturer.get_by_role("button",name=name,exact=True)
                lecturer.locator('[data-open="student"]').click()
                lecturer.get_by_label("Student name").fill("Dana Levy")
                lecturer.get_by_label("Student ID").fill("0012")
                lecturer.get_by_label("Academic email").fill("dana@example.edu")
                button("Save student").click()
                expect(lecturer.locator("[data-member]")).to_have_count(1)
                lecturer.locator('[data-open="upload"]').click()
                lecturer.get_by_label("CSV file").set_input_files(dict(name="class.csv",mimeType="text/csv",
                    buffer=b"name,student_id,email\nAlex Chan,007,alex@example.edu\nSam Jones,217,sam@example.edu"))
                button("Import students").click()
                expect(lecturer.locator("[data-member]")).to_have_count(3)
                phone = browser.new_page(viewport={"width":390,"height":844}, is_mobile=True,
                    geolocation={"latitude":32,"longitude":34,"accuracy":10},permissions=["geolocation"])
                phone.goto(base + "/join/" + join_url.rsplit("/", 1)[-1])
                phone.get_by_label("Full name").fill("Dana Levy")
                phone.get_by_label("Your email from the class list").fill("dana@example.edu")
                phone.get_by_role("button",name="Email me a verification code").click()
                expect(phone.get_by_label("Six-digit email code")).to_be_visible()
                phone.get_by_label("Six-digit email code").fill(mail.messages[-1][1])
                phone.get_by_role("button",name="Confirm my email").click()
                phone.get_by_role("button",name="Share my current location").click()
                phone.get_by_role("button",name="Confirm attendance").click()
                expect(phone.get_by_text("You're checked in.",exact=True)).to_be_visible()
                lecturer.reload()
                expect(lecturer.locator(".summary strong")).to_have_text(["3","1","33.3%"])
                for width in (1440, 390, 320):
                    lecturer.set_viewport_size({"width":width,"height":900})
                    lecturer.screenshot(path=str(screenshots / f"roster-{width}.png"),full_page=True)
                    assert lecturer.evaluate("document.documentElement.scrollWidth <= innerWidth"),width
                    lecturer.get_by_label("Search students").fill("0012")
                    expect(lecturer.locator("[data-member]:visible")).to_have_count(1)
                    lecturer.locator("#student-filter").select_option("no")
                    button("Clear filters").click()
                    lecturer.locator(".history-link").first.click()
                    button("Close").click()
                button("Edit").first.click()
                lecturer.get_by_label("Student name").fill("Alex Chen")
                button("Save student").click()
                expect(lecturer.get_by_text("Alex Chen",exact=True).first).to_be_visible()
                button("Remove").first.click()
                button("Cancel").click()
                button("Remove").first.click()
                button("Remove student").click()
                expect(lecturer.locator("[data-member]")).to_have_count(2)
                lecturer.locator('[data-open="next"]').click()
                lecturer.get_by_label("Session name").fill("Networks - Week 2")
                button("Start session").click()
                lecturer.get_by_role("link", name="Manage students").click()
                expect(lecturer.locator("[data-member]")).to_have_count(2)
                assert not javascript_errors, javascript_errors
                browser.close()
                print("Roster desktop and mobile checks passed.")
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    main()
