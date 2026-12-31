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
                page = lecturer
                def capture(name):
                    for width in [1366,768,390,320]:
                        page.set_viewport_size({"width":width,"height":880})
                        page.evaluate("document.fonts.ready")
                        page.screenshot(path=str(screenshots / f"{name}-{width}.png"),full_page=True)
                        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),(name,width)
                def click(label, role="link"):
                    page.get_by_role(role,name=label,exact=True).click()
                def fill(label,value):
                    page.get_by_label(label,exact=True).fill(value)
                page.goto(base+"/lecturer")
                fill("Lecturer password","browser-test-password")
                click("Open dashboard","button")
                click("Manage courses")
                click("Create course")
                fill("Course name","Cell Biology")
                fill("Semester","Fall 2027")
                fill("Course code","BIO-201")
                page.get_by_label("Sky blue").check()
                capture("course-form")
                click("Save course","button")
                capture("course-overview")
                click("Students")
                page.locator('[data-open=student]').click()
                page.locator("#student [name=name]").fill("Alex")
                page.locator("#student [name=student_id]").fill("A101")
                page.locator("#student [name=email]").fill("alex@example.edu")
                page.locator("#student button:not([type=button])").click()
                expect(page.locator(".roster")).to_contain_text("Alex")
                click("Sessions")
                fill("Lesson title","Cell walls")
                fill("Date","2027-09-20")
                fill("Time in Israel","09:30")
                click("Create session","button")
                click("Open attendance","button")
                expect(page.locator(".session-qr")).to_be_visible()
                click("Cell Biology")
                capture("course-sessions")
                click("Edit")
                fill("Class name","Cell walls and membranes")
                fill("Time in Israel","10:30")
                click("Save session","button")
                expect(page.locator(".course-heading")).to_contain_text("10:30")
                click("Cell Biology")
                click("Close attendance","button")
                click("Cell Biology")
                for label in ["Attendance","Quizzes and polls","Homework","Lesson summaries","Feedback"]:
                    page.locator(".catalog-tabs").get_by_role("link",name=label,exact=True).click()
                    expect(page.locator(".lesson-row")).to_contain_text("Cell walls")
                page.goto(base+"/lecturer/courses")
                capture("course-directory")
                page.locator(".catalog-item").click()
                page.locator("summary").filter(has_text="Archive course").click()
                click("Confirm archive","button")
                expect(page.locator(".course-banner")).to_contain_text("Archived")
                page.locator("summary").filter(has_text="Restore course").click()
                click("Confirm restore","button")
                click("Edit course")
                fill("Course name","Genetics")
                click("Save course","button")
                page.goto(base+"/lecturer/courses")
                fill("Search courses","genetics")
                click("Filter","button")
                expect(page.locator(".catalog-item")).to_contain_text("Genetics")
                repo = app.extensions["attendance"]
                code = repo.create_session("Lab")
                page.goto(base+"/lecturer/courses")
                click("Assign")
                page.get_by_label("Destination course").select_option(index=1)
                click("Move session","button")
                expect(page.locator(".lesson-row")).to_have_count(2)
                assert repo.find_session(code)["course_id"]
                assert not javascript_errors, javascript_errors
                browser.close()
                print("Course lifecycle passed")
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    main()
