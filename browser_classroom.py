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
                lecturer = browser.new_page(viewport={"width": 1440, "height": 1000})
                lecturer.on("pageerror", lambda error: javascript_errors.append(str(error)))
                lecturer.set_default_timeout(5000)
                student = browser.new_page(reduced_motion="reduce")
                student.set_default_timeout(5000)
                student.on("pageerror", lambda error: javascript_errors.append(str(error)))
                repo = app.extensions["attendance"]
                def capture(page, name):
                    for width in [1366, 768, 390, 320]:
                        page.set_viewport_size({"width": width, "height": 860})
                        page.evaluate("document.fonts.ready")
                        page.screenshot(path=str(screenshots / f"{name}-{width}.png"),
                                        full_page=True, animations="disabled")
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (name, width)
                student.goto(base)
                expect(student.get_by_text("No lecture is open",exact=False)).to_be_visible()
                code = repo.create_session("Introduction to Biology")
                lesson = repo.find_session(code)
                student.goto(base)
                expect(student).to_have_url(base + "/join/" + code)
                student.get_by_role("link",name="All classes").click()
                expect(student.locator("#code")).to_be_visible()
                second = repo.create_session("Genetics",lesson["course_key"])
                student.goto(base)
                capture(student,"home")
                student.locator("summary").click()
                expect(student.locator("video")).to_be_visible()
                student.locator("#code").fill("x!")
                student.get_by_role("button",name="Join class").click()
                assert not student.locator("#code").evaluate("el => el.checkValidity()")
                student.locator("#code").fill("ZZZZZZ")
                student.get_by_role("button",name="Join class").click()
                expect(student.get_by_role("alert")).to_contain_text("Session not found")
                student.locator("#code").fill(code.lower())
                student.get_by_role("button",name="Join class").click()
                expect(student.locator("#student-email")).to_be_visible()
                capture(student,"verify")
                lecturer.goto(base+"/lecturer")
                lecturer.get_by_label("Lecturer password").fill("browser-test-password")
                lecturer.get_by_role("button",name="Open dashboard").click()
                expect(lecturer.locator(".course-card")).to_have_count(1)
                expect(lecturer.locator(".meeting")).to_have_count(2)
                for name, target in [("Courses",".session-qr"), ("Attendance","#attendance"),
                                     ("Live polls",".page-quiz_manage"), ("Assignments","#set-homework-assignment")]:
                    lecturer.goto(base+"/lecturer")
                    lecturer.locator(".sidebar").get_by_role("link",name=name,exact=True).click()
                    lecturer.locator(".meeting").filter(has_text=code).click()
                    expect(lecturer.locator(target)).to_be_visible()
                    assert code in lecturer.url
                detail=base+"/lecturer/session/"+code
                lecturer.goto(detail)
                expect(lecturer.locator(".session-qr")).to_be_visible()
                assert lecturer.locator(".session-qr").evaluate("img => img.naturalWidth > 0")
                lecturer.get_by_role("button",name="Pause auto-refresh").click()
                lecturer.get_by_role("button",name="Resume auto-refresh").click()
                expect(lecturer.get_by_role("button",name="Pause auto-refresh")).to_be_visible()
                capture(lecturer,"classroom")
                for name, target in [("Attendance","#attendance"),("Students",".roster"),
                                     ("Polls",".page-quiz_manage"),("Summaries","#class-summary"),
                                     ("Assignments","#set-homework-assignment"),("Feedback","#feedback")]:
                    lecturer.goto(detail)
                    lecturer.locator(".course-tabs").get_by_role("link",name=name,exact=True).click()
                    expect(lecturer.locator(target)).to_be_visible()
                    assert lecturer.evaluate("document.documentElement.scrollWidth <= innerWidth"),name
                assert not javascript_errors, javascript_errors
                browser.close()
                print("Course directories, workspace, student home and code checks passed.")
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    main()
