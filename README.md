# ClassFlow | Classroom Teaching App

## Changes from Exercise 2

Exercise 2 helped lecturers run a single class. ClassFlow connects those classes across a semester. Lecturers can now track attendance trends and identify students who may need support. Students have one place to review their courses, deadlines and attendance.

This comparison uses the [Exercise 2 application](https://github.com/tamargord/exercise2AppWebStud) with email verification as the starting point.

### Lecturer tools

| Area | Exercise 2 | ClassFlow today |
| --- | --- | --- |
| Course organization | Lecturers managed individual class sessions. | Group sessions by course and semester. Schedule classes, search courses, and archive or restore a course without losing its history. |
| Student lists | Check-in used a shared class email list. | Manage a roster for each course, import students from CSV and reuse a default roster. Each session keeps its own membership history. |
| Attendance | Lecturers could view a session's check-ins and download a CSV. | Compare courses, explore weekly and monthly trends, and set a minimum per course. Export filtered CSV or PDF reports. |
| Student follow-up | Lecturers reviewed check-ins one session at a time. | See consecutive absences, declining attendance and students near or below the minimum. Open a student's history to review the individual lectures. |
| Dashboard | Lecturers opened individual sessions to review activity. | See total sessions, open sessions and cumulative check-ins. Search by title or code and filter by status. |
| Teaching materials | Lecturers could prepare lesson summaries and review homework. | Publish summaries and announcements to students and add optional assignment deadlines to their calendars. |

### Student experience

| Area | Exercise 2 | ClassFlow today |
| --- | --- | --- |
| Access | Students joined a specific class using a link, QR code or class code. | Students can also sign in outside class to a personal dashboard. Signing in alone does not record attendance. |
| Progress | Students received check-in confirmation for the current session. | Students can review their own attendance history, assignments, deadlines, notifications and shared summaries across courses. |
| Questions | Students could send private comments and suggestions. | A shared Q&A board lets students ask anonymously or by name, upvote questions and revisit lecturer answers after class. Private comments remain available. |
| Understanding | Lecturers used written feedback and polls to gauge understanding. | Students can update a one-tap response during class. Lecturers see a live percentage chart based on the students who responded. |

### Example of the new attendance workflow

Open **Courses → select a course → Attendance**. With the default 75% minimum, if a student attended three of five eligible closed sessions, the lecturer sees **60%** and the student appears on the follow-up list. A student who attended three of four is at **75%** and meets the minimum. The analytics dashboard flags this student as near the minimum. Sessions before a student joined the roster do not count against them.

### Design, security and data

- **Navigation.** Responsive course cards, shared menus and a guided check-in flow make the main actions available on phones and computers.
- **Account protection.** Lecturer sign-in now limits repeated failed attempts. Lecturer access expires after eight hours or a server restart. Sensitive pages and exports tell browsers not to cache their contents.
- **Existing records.** Database upgrades preserve session codes and attendance history. Lecturers can assign older sessions to courses without changing their join links.

### Features carried forward from Exercise 2

QR check-in, email verification, location checks, CSV export, private feedback, polls, OOP quizzes, transcript summaries and rubric-based homework reviews were already part of the starting application.

## Feature guide

### Lecturer password and login

Sign in with the private lecturer password. Keep credentials outside the repository.

### Attendance Analytics

Exercise 2 exported one attendance list per session. The **Attendance Analytics** sidebar page connects closed lectures across named courses and semesters. Lecturers can also open it from **Courses → Attendance**. Assign standalone sessions to a course to include them. The original session view and CSV remain available.

1. **Choose a scope.** Filter by course, semester, student name or ID, inclusive dates, status, percentage range and minimum consecutive absences. Apply filters to update the cards, charts, tables and downloads. **Reset filters** returns to all courses.
2. **Compare courses.** Select a course in the comparison table. Expand its settings to change the minimum, warning range and absence alert. With the defaults, below 75% is red, 75% to under 80% is orange and 80% or higher is green. No eligible lectures means no rate or warning.
3. **Review trends.** Switch between Sunday-based weeks, calendar months and a lecture-by-lecture semester view. Hover over a point or expand the values below the chart. The dashed line weights each course minimum by eligible check-ins. Weekly change compares the latest two weeks with eligible records inside the selection, in percentage points.
4. **Follow up.** Three consecutive missed eligible lectures trigger an alert by default. A decline means the latest half of at least four eligible lectures has a lower attendance rate than the earliest half. For odd counts the middle lecture is skipped. Each course is evaluated separately. These indicators never change grades or attendance.
5. **Open a student.** Select a name to see that student's full history across named courses, including check-in times, individual trends and course totals. Matching requires both the same student ID and email, ignoring case. This opens a fresh view without the previous filters.
6. **Download reports.** Select CSV or PDF for the current view. Select a semester for a semester report, a course for a class report, or **Below minimum** for active students below their course requirement. Individual downloads include lecture history. CSV uses UTF-8 and prefixes formula-like values and leading-zero numeric IDs with an apostrophe for spreadsheet safety. Store downloaded student records privately.

#### Calculation and storage

Attendance equals recorded eligible check-ins divided by eligible student–lecture pairs. A lecture must have started and closed. Open lectures still accept check-ins in the live session view and contribute neither absences nor attendance to analytics until closed. Reopening temporarily removes a lecture from analytics. The existing session roster determines eligibility. A student who joins later is not counted against earlier rosters.

Unfiltered historical rates retain former members' eligible records. Enrollment, follow-up, status filters and alert counts use active students. Headcounts count the same ID and email once across courses. Individual filters limit lecture counts to sessions with matching eligible members. Undated classes use session order before dated records and are excluded from date filters and calendar charts.

Startup adds three integer columns to SQLite's `courses` table if missing. The defaults are `minimum=75`, `warning=5` percentage points and `streak=3` lectures. No attendance rows are rewritten. Reports are generated in memory using `fpdf2` and `uharfbuzz`. Install the updated requirements and provide Arial on Windows or DejaVu Sans on Linux for Hebrew PDF text. Without a supported font the PDF falls back to Latin-1. CSV retains Unicode.

Run `python -m unittest discover` and `python browser_analytics.py` for automated verification. The browser check uses Edge and disposable test records at desktop, tablet and mobile widths.

### Semester attendance

Open **Courses → select a course → Attendance** for the lecturer overview. The average divides recorded roster check-ins by expected check-ins across closed, previously opened sessions. Historical rosters preserve earlier attendance when enrollment changes. The follow-up list shows active students below the configured minimum (75% by default) for their own eligible sessions, lowest first. Students with no eligible sessions are excluded from follow-up.

The chart shows weeks with roster data, starting Sunday. Expand the breakdown for counts and dates. Sessions use their scheduled date or, for new unscheduled sessions, the first day attendance opened in Israel. The app adds a nullable first_open_date column automatically. Older undated sessions contribute to totals only.

### Live lecture Q&A

Exercise 5 adds a shared question board to each lecture alongside the existing private comments. Checked-in students can open **Lecture Q&A** from the class page or expand the course under **My courses** in their verified dashboard. Post anonymously by default or explicitly select the displayed check-in name. Students can upvote once per question and undo their vote. Closing the lecture stops new questions and votes. Participants can return to read answers after class.

Lecturers open **Q&A** in the lecture navigation. Sort by votes, newest or oldest. Highlight a question, mark it answered verbally, reopen it or publish and edit a written answer. Archiving hides a question and its answer from students. Use **View archive** to restore it. Visible boards check for updates every three seconds while preserving drafts. Answers and moderation remain available after class.

SQLite stores the question history for each session until the session is deleted. Anonymous question rows contain no author name, attendance reference, browser token or email. Votes use a separate session-specific pseudonymous key. The board displays the submission time. Students should omit identifying details from anonymous text. Run `python -m unittest test_questions` for permission, privacy, voting and lifecycle tests.

### Personal student dashboard

Unlike Exercise 2, students on the saved default roster can request a dashboard sign-in code before any courses or sessions exist. Their roster name appears with an empty course list until enrollment. Course data and attendance codes still require active enrollment in the specific course.

Open [My dashboard](https://classroom-task5-tamargord.onrender.com/student) from the student header. Exercise 5 adds a private workspace with Home, My courses, Attendance, Assignments, Calendar, Notifications and Profile. Sign in with a ten-minute code sent to an active roster email, even outside class hours. A successful verified check-in also opens access for eight hours in that browser. Dashboard sign-in alone never records attendance. Signing out of the dashboard leaves the existing class browser registration intact.

The dashboard reads active enrollments, session membership, check-ins, submitted work and published lecture summaries from SQLite. Attendance includes started sessions in the student's membership history, including open sessions. Scheduled dates and deadlines use Israel time. Open sessions without today's date appear separately. The calendar lists dated classes and deadlines. Notifications combine announcements, pending check-ins, assignment deadlines and shared summaries when the page loads.

Lecturers can publish a course announcement from the session teaching page and optionally add a deadline when creating an assignment. Announcements are linked to the originating session and are removed with it. Deadlines are advisory. Older assignments remain undated. No demonstration records are added.

Use **QR check-in** on a supported HTTPS browser with camera permission or enter the six-character code. The scanner accepts only this site's classroom join links. Existing email and location checks still apply. Test with `python -m unittest test_portal`.

### Roster integrity and lecturer sign-in

- Exercise 5 remembers the original default roster entry for each matching enrollment. Editing both identifiers or removing an enrolled student no longer restores the old entry when a session starts. Existing ambiguous duplicates require manual review.
- Deleting or moving the final standalone session releases only its unused enrollments. Named course rosters, shared sessions and the default list remain intact. Email setup counts unique active addresses in non-archived courses and standalone sessions. Older detached rows are excluded from counts and left untouched.
- The email setup page distinguishes saved settings from delivery and covers Render and local setup. The homework comparison form explains who can see opted-in excerpts.
- Lecturer pages, CSV exports and student check-in responses use `Cache-Control: no-store`. Lecturer access expires after eight hours or a server restart. Sign in again after deployment. Eight unsuccessful attempts from the same server-visible address within one minute temporarily block login. A shared network or reverse proxy can share that limit.
- The local launcher prompts privately for a password of at least 12 characters on first setup. It migrates an existing local password to a Werkzeug hash while preserving the signing secret. For unattended deployment configure `LECTURER_PASSWORD` privately. The environment value takes precedence and is never written to the credentials file. Restart after rotating it. Removing a credential from documentation does not remove prior Git history.

### Course directory and session management

Exercise 5 adds a [course directory](https://classroom-task5-tamargord.onrender.com/lecturer/courses) to the original session-based app. Use **Courses > Create course** to enter a name, course code and semester. Each code is unique within a semester. Description and cover color are optional. Search by keyword and filter by semester, active status or archive status. Use **Edit course** to update details without changing session links.

- **Overview** shows enrollment, session and check-in totals. Archiving closes attendance and quizzes and preserves records. Filter Courses by **Archived** and open the course to restore it. Attendance stays closed until explicitly reopened.
- **Students** manages the roster even before the first session. **Sessions** creates lessons and lists previous meetings. Date and time are optional together and use Israel local time. Scheduling is informational. Unless **Open attendance immediately** is checked, a planned session starts closed and does not count in attendance rates until opened. Opening or reopening keeps the same join code and adds current students to the eligible roster.
- **Attendance**, **Quizzes and polls**, **Lesson summaries**, **Homework** and **Feedback** list the course's sessions with direct links to the existing tools. **View session** provides QR sharing while open, location controls and attendance export.
- **Unassigned sessions** keeps existing groups intact. **Create course from this group** includes every session sharing the same roster, even when filtered. **Assign** moves one session to an active course. The destination roster controls check-in. Existing attendance, feedback, quizzes and links stay with the session. Old members without an exact destination match retain historical membership without automatic access. Enroll them with their original ID and email to activate that history. Identity conflicts cancel the entire move. Pending verification codes expire.

#### Migration and tests

For an existing Exercise 5 database with roster keys, startup takes a private SQLite backup beside the database using the suffix `.before-directory.sqlite3` before the first upgrade. Keep that file private and ensure there is space for the copy. The transactional upgrade adds `courses`, a nullable foreign key from `class_sessions.course_id` to `courses.id`, a local schedule and a started flag. Existing sessions keep their IDs, codes, roster keys and attendance links. Existing meetings are marked started and left unassigned until a lecturer chooses a course. No course names or dates are guessed. The earlier Exercise 2 migration is documented below.

Run `python -m unittest discover` including `test_courses.py` for repeat migration, backups, course editing, authorization, conflicts, registration and archive behavior. Run `python browser_courses.py` with Playwright and Edge for the lecturer workflow and layout checks at 1366, 768, 390 and 320 pixels. Both use temporary databases.

### Pastel theme, December 28, 2026

Exercise 5 replaces the original green palette with a coral-to-lavender-to-sky gradient, translucent cards and dark violet controls. The login and study illustrations retain their shapes with updated colors. Shared theme rules live in `static/pastel.css`, also cached for offline feedback. This is a visual update only. Exercise 2 and the attendance database are unchanged.

### Classroom redesign, December 28, 2026

- **Lecturer overview** groups meetings by the existing course key. Named courses use their saved names. Unassigned groups use the earliest remaining session title. Separate courses with identical titles stay separate. Open sessions and the five most recent check-ins or feedback submissions link to the relevant classes. Activity previews omit student identities and message contents.
- **Course workspace** provides direct links to attendance, students, polls, summaries, assignments and feedback. Share the QR code or copy the class link. Pause and resume the ten-second refresh when reviewing attendance.
- **Student home** puts the six-character code and open classes first, with lesson summaries and a collapsible presentation below. The usual single-class redirect still works. [All classes](https://classroom-task5-tamargord.onrender.com/?choose=1) always opens the chooser. Check-in explains the email and location steps.
- **Shared interface** uses local Inter and Lucide assets, coral pink, lavender and sky blue accents, a new study illustration, visible keyboard focus, reduced-motion styles and form progress messages. The university login illustration is preserved. No database migration or changes to authentication, QR codes or enrollment checks are required for this redesign.

Run `python browser_classroom.py` with Playwright and Chromium installed to check the student chooser, validation, course grouping, navigation, QR rendering and refresh controls at desktop, tablet and phone sizes. It uses a temporary database.

### Dashboard controls

The [dashboard](https://classroom-task5-tamargord.onrender.com/lecturer) now shows one set of three figures from the current lecturer session list. Total sessions counts all sessions, open now counts sessions accepting attendance, and total check-ins sums attendance records across sessions. Search and status filters narrow the list without changing these totals. No sample records are inserted into the application.

- **Start a Class** lets you select an active course or start a standalone meeting. You can also open a session and choose **Students → New session** to reuse its roster.
- Search by class name or join code, filter by status, and select a meeting on a course card to open the session. Cards stack on phones.
- Collapse the sidebar with the top-left button. The desktop preference is stored in the browser. On smaller screens, the menu opens a drawer. Escape dismisses the drawer or session dialog.
- **Settings → Email verification** opens the existing sender and roster setup. Account settings and the lecturer profile menu remain available.

The shared layout uses Jinja components in `templates/ui.html` and `templates/navigation.html`, design tokens and responsive controls in `static/system.css`, and local [Inter](static/inter-LICENSE.txt) and [Lucide](static/lucide-LICENSE.txt) assets. Flask routes, SQLite storage and attendance logic are unchanged.

Run `python browser_workspace.py` to exercise the empty state, session creation, real test-database totals, search, status selection, sidebar preference, keyboard controls and settings navigation at 1440, 1024, 768, 390 and 320 pixels. Use the full test suite below for attendance, QR codes, student email verification and session management.

### Lecturer login and account settings, December 28, 2026

The [lecturer login](https://classroom-task5-tamargord.onrender.com/lecturer/login) now pairs a pastel campus illustration with a responsive password form. Use the configured lecturer password. Students can use **Join a class** without signing in as a lecturer.

After signing in, select the initials in the top bar to open the lecturer menu. Choose **Account settings** to edit the display name, optional academic email and department. Select **Save changes** to update the menu and dashboard. The menu also links to the dashboard and sign-out. Press Escape to close it.

This application has one shared lecturer login. Everyone using it shares the same SQLite profile. Student pages do not display profile data. The academic email is informational. It does not change the password, email sender or student roster. Startup creates the profile table automatically.

Login and settings show inline validation errors. The submit button displays progress and prevents repeated submissions while the request is pending. The server validates fields even when JavaScript is unavailable.

Run `python -m unittest test_profile` for access control, validation, privacy and SQLite persistence. Run `python browser_profile.py` with Edge and Playwright for the sign-in, menu, loading, validation, save and logout flows at 1366, 390 and 320 pixels.

### Course rosters and attendance, December 28, 2026

[Exercise 5 lecturer login](https://classroom-task5-tamargord.onrender.com/lecturer/login)

1. Choose **Courses > Create course**, then open **Students** in that course. Use **Sessions** for another meeting with the same roster. Each session has its own code, QR link, location, quizzes and attendance. Matching titles never merge courses.
2. Choose **Add student** or **Import CSV**. Download the [CSV template](static/roster-template.csv). Save files in UTF-8, keep uploads below 250 KB and treat IDs as text.

```csv
name,student_id,email
Dana Levy,00123456,dana@example.edu
```

3. The web import adds students. An invalid row or duplicate ID or email cancels the whole upload. IDs allow letters, digits, dots, underscores and hyphens. IDs and emails must be unique within a course. The lecturer approves academic addresses and students verify mailbox access. No single university domain is assumed.
4. Search by name, ID or email and filter by check-in status. **History** shows sessions, timestamps and percentages. Students can belong to several courses. Edits and removals affect only the selected course and invalidate pending verification codes there. Re-add a removed student with the same ID and email to restore their history.
5. The course rate divides recorded check-ins by eligible student/session pairs. Individual rates use each student's eligible sessions. Open sessions count immediately. New students join open and future sessions. Removing someone preserves closed sessions and recorded visits. A dash means there are no eligible sessions.

### Upgrading SQLite

The first startup saves a private backup named `attendance.before-courses.sqlite3` beside an existing pre-course database. Migration adds course keys, enrollments, session membership and attendance links. Original attendance details remain intact.

When upgrading an original Exercise 2 database without roster keys, every old session receives its own course key. The shared address list cannot establish individual course membership. **Import the appropriate roster into each course before accepting check-ins.** Verified email matches and older ID-only records link when students are added. Unmatched records remain visible in the original session and CSV export and do not inflate rates.

### Verification

Run `python -m unittest discover` and all `browser_*.py` scripts with development dependencies and Edge installed. The student browser test covers desktop and 390/320 px widths, import, editing, removal, a simulated email code, location and a second session. The older ID-based browser fixtures explicitly use legacy mode. Production still requires email verification. Tests use temporary databases and synthetic students.

### Earlier Assignment 5 improvements

Based on [Exercise 2](https://github.com/tamargord/exercise2AppWebStud) and its local email verification release. The lecturer dashboard shows total sessions, open sessions and cumulative check-ins. Search by title or code and filter by status. On the login page, use Show password to check typing or Join a class for student access.

**[Watch the project presentation](static/project-presentation.mp4)** · 4 min 33 sec

**Run the web app on Windows**. Download or clone the project, then double-click `start-local.cmd` in the project folder. It starts the server and opens the lecturer sign-in page.

See [Windows setup](#start-on-the-computer) for prerequisites. For a shareable address that works on other networks while your computer is off, use [cloud hosting](#host-it-for-remote-access). For a temporary live phone demo, use the [public HTTPS setup](#open-it-from-a-phone).

This project is part of the Introduction to Software Engineering course. The idea is to put a few useful classroom tools in one website, so students can use them from their phones and the lecturer can manage them from a laptop.

The main feature is attendance: students scan a QR code, enter their name and class email, confirm an emailed code, and share their location. The lecturer gets a saved attendance list that can be downloaded as a CSV file. The project also includes feedback, polls, lesson summaries, and homework reviews.

The assignment focuses on software design, so the repository includes the requirements, use cases, diagrams, and testing plan as well as the application.

## 1. What the app includes

| Feature | What it does |
| --- | --- |
| Attendance | Students verify an email from the class list before checking in. The lecturer can see the attendance list, verified emails, reported locations, and download a CSV. |
| Comments and suggestions | Students can send feedback during or after class, or save an offline draft to send later. |
| Polls and quizzes | The lecturer can write a poll for the current lesson or start a quiz from the OOP question bank. |
| Lesson summaries | The lecturer can use a recording transcript to prepare an AI summary, review it, and share it with the class. |
| Homework reviews | Students can get AI feedback based on the lecturer's rubric, including comparisons with classmates who agreed to share their work. |

Students do not need to install an app. They use their browser, while the lecturer signs in to a separate dashboard.

## 2. Tools used

- **Python and Flask** for the web application.
- **SQLite** to save classes, attendance, messages, quizzes, and reviews.
- **HTML, CSS, and JavaScript** for the pages and phone layout.
- **qrcode** to generate class and quiz QR codes.
- **Browser storage and a service worker** for offline feedback drafts.
- **An external AI tool** for summaries and homework feedback, through copy/paste or an optional API connection.

These tools keep the project small enough to run on one computer. There is no direct integration with Moodle, Zoom, or Meet.

## 3. How to run it

### Start on the computer

Install Python 3 for Windows, then double-click `start-local.cmd` in the extracted or cloned project folder. The first launch downloads the dependencies, so it needs internet access. The launcher chooses an available local port and opens the lecturer sign-in page. Choose a password at the hidden prompt on first local launch and keep the launcher open. If the browser does not open automatically, copy the dashboard address from the window.

Class data and the generated login settings are saved in the local `instance/` folder. Closing and reopening the app preserves the saved records. A fresh download starts with an empty database and asks you to set a local password unless LECTURER_PASSWORD is provided.

### Start from a terminal

Open PowerShell in the project folder. On the first run, create the environment and install the dependencies.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start the server with:

```powershell
.\.venv\Scripts\python.exe exer2WebAppStud.py
```

Open [the lecturer dashboard](http://127.0.0.1:5000/lecturer). Local passwords are hashed on disk. Existing local credentials are upgraded automatically. To choose a different password, set the `LECTURER_PASSWORD` environment variable before starting the app.

### Open it from a phone

Phone attendance needs **HTTPS** because it uses the browser's location permission. Opening the laptop's IP address over plain HTTP usually will not work for location sharing.

```powershell
.\start-public.ps1
```

This script needs the virtual environment and a signed copy of `cloudflared.exe` in `instance/`. On another computer, download it using the [Cloudflare installation instructions](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) first.

The script prints a public HTTPS link and runs the app on port 5001. Open that lecturer link and share the class QR code with students. Keep the computer and terminal running during the demo.

The public link can change when the script restarts. Use the new link and QR codes each time. Offline drafts saved under an old link do not move to the new one. A grader who needs to open a link independently needs a hosted HTTPS URL that stays available while your computer is off.

### Host it for remote access

The [Render configuration](render.yaml) defines an always-on paid web service with a persistent disk for SQLite. You can use the assigned HTTPS address from other networks even when the Windows launcher is closed.

1. Push the app source and `render.yaml` to the GitHub branch you want to deploy.
2. In Render, choose **New → Blueprint**, connect the repository, select the branch, review the proposed charges, and deploy. [Render Blueprint setup](https://render.com/docs/infrastructure-as-code#setup)
3. Open `/lecturer` on the HTTPS address shown in the service dashboard. Get the generated `LECTURER_PASSWORD` from the service’s **Environment** settings and keep it private.
4. Create a class from the hosted dashboard. Verify sign-in and open the class QR code from a device on another network. Share the hosted address or the new QR code.

For a new deployment, set SMTP credentials in Render’s **Environment** settings and import private rosters through each course's Students tab. Class data lives on the persistent disk at `/var/data/classroom-task5`. Keep student records and credentials out of Git.

## 4. Using the app

### Set up the class list and email sender

Attendance requires an enrolled address and a verification code. For older email-only files the optional command below replaces one course roster. Replace ABC123 with the intended session code. Run it against the intended database only.

```powershell
.\.venv\Scripts\python.exe manage_roster.py instance/student-roster.json --course ABC123
```

JSON uses a `students` list with `email` and optional `name` fields. Legacy CSV needs `Email` or `Email Address` and may include `Name` or `Full name`. This command generates placeholder IDs for new entries. Edit those in Students to supply official IDs. When the imported name is blank the student supplies their own name.

For Gmail, enable [2-Step Verification and create an app password](https://support.google.com/accounts/answer/185833), then run this in a terminal on the server computer:

```powershell
.\.venv\Scripts\python.exe setup_email.py
```

Enter your Gmail address and app password when prompted. The password is hidden while typing. The script checks the Gmail login and saves settings under the ignored `instance/` folder; it does not send student emails. Restart the app afterward. Do not paste the app password into chat, use your normal Gmail password, or commit the settings.

Open **Settings → Email verification** to see the roster count and whether a sender is configured. Without a sender, check-in stays blocked. Test a real code after configuring delivery.

### Attendance

1. Sign in as lecturer and create a class.
2. Set the campus location and radius if you want to compare students' reported locations.
3. Students scan the QR code, enter their listed email and optionally a name, and request a code.
4. They enter the six-digit code received by email, share location, wait for **Location ready**, and select **Confirm attendance**.
5. Check the lecturer's attendance table or select **Download CSV**.
6. Select **Close session** when attendance should end.

Codes last ten minutes and allow five attempts. Wait one minute between code requests from the same email address or browser, even across classes. A new code replaces the previous code for that browser and class. A code works only in its original browser and class. Only active roster addresses receive codes, and no roster is displayed publicly.

The table refreshes every ten seconds. Repeated check-ins with the same verified email or browser are prevented. Students should use the same browser later for quizzes and homework. Name/email come from the verification request, so changing the final form cannot change them. Old records are kept and labeled as not email verified.

Times are shown in Israel time, including daylight saving. When opening the CSV in a spreadsheet program, import student identifiers as text to keep leading zeros.

Location is required for new check-ins, but it does not prove that a student is in class. GPS can be inaccurate, and browser restrictions can be bypassed. A location outside the chosen radius is flagged for the lecturer to review; it does not automatically block attendance.

### Comments and suggestions

Students select **Send a comment or suggestion** on the class page. A name is optional, and only the lecturer can read submitted messages. Feedback stays available after attendance closes.

For offline use:

1. Open **Open offline feedback** once while connected over HTTPS.
2. Wait for **Offline composer ready**.
3. When disconnected, write a message and select **Save draft on this browser**.
4. Reconnect and select **Send saved drafts**.

Saving a draft does not send it. Failed messages stay saved for another attempt. Drafts are stored in that browser and can be seen by someone else using it until they are sent or deleted.

### Polls and OOP quizzes

From the lecturer's class page, open **Live polls & OOP quizzes**.

- For a custom poll, enter a question and 2–6 different choices, then select **Start my poll**. These polls have no grade.
- For an OOP quiz, choose 1–10 random questions from the 20-question bank.

Checked-in students open the quiz room and submit once. Results update every five seconds. Only one poll or quiz can be open in a class at a time. Quiz scores and explanations appear after the lecturer closes it.

### Lesson summaries

Open **Class summaries & homework**, then enter the recording title and paste its transcript. The app accepts transcripts up to 30,000 characters; a video file or link alone is not enough.

The app prepares a prompt for an AI tool. Copy it to the tool, paste the response back, and save it. The lecturer can check the summary before sharing it with students.

There is also a saved OOP video-summary example under **Lesson summaries**. That example is separate from the workflow for new recordings.

### Homework reviews

The lecturer creates an assignment with instructions and a review rubric. Checked-in students can choose a listed GitHub project, enter a public GitHub repository link when no project is listed for their email, or paste up to 12,000 characters of text or code. The app prepares a prompt from a bounded sample of the repository's default branch, including source files, tests, and a README when available.

The lecturer can choose a project directly from the imported list under **Review a submitted GitHub project**. The optional private catalog is an ignored file at `instance/homework-projects.json` containing a JSON list of objects with `email` and `url` fields. Restart the app after updating this list.

Peer sharing is off by default. If a student agrees to share, excerpts can be included in other students' AI prompts for the same assignment. The app includes up to three consenting peer submissions and leaves out their identity fields. Students should still remove names or personal details from the work itself.

Copy the prepared review prompt to an AI tool and save its response, or use the optional API connection. The student and lecturer can read the review; other students cannot. If no shared peer work is available, the prompt says so.

AI feedback needs to be checked against the original work and rubric. It is not a final grade or proof of plagiarism. Changing sharing permission affects future prompts, but does not remove excerpts from prompts already saved.

### Optional AI API connection

The copy/paste method works without an API key. For automatic generation, set these environment variables before starting the server:

- `OPENAI_API_KEY`: your API key.
- `OPENAI_MODEL`: a model available to your account that supports the Responses API.

The variable names are also listed in [.env.example](.env.example). The app reads environment variables; it does not load that file automatically.

Each generation asks for confirmation before sending the prompt to the provider. If a request fails, the saved prompt and previous result remain available.

## 5. Project documents

| Document | Contents |
| --- | --- |
| [Statement of Work](docs/SoW.md) | Project scope, work to complete, and acceptance criteria |
| [SRS](docs/SRS.md) | Functional and nonfunctional requirements |
| [Use cases](docs/use-cases.md) | Student and lecturer stories and main workflows |
| [Software design](docs/design.md) | Components, class diagrams, data model, and sequence diagrams |
| [Testing strategy](docs/testing-strategy.md) | What is tested and how tests relate to the requirements |
| [Tools report](docs/tools-report.md) | Tools used, checks performed, and remaining limitations |
| [Demo script](docs/demo.md) | Plan for the ten-minute classroom demonstration |
| [Results](docs/results.md) | Current results and what still needs to be checked |

The diagrams use Mermaid and can be viewed on GitHub.

## 6. Running the tests

Run the behavior tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

For the browser checks, install the development requirements and make sure Microsoft Edge is installed:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe browser_smoke.py
.\.venv\Scripts\python.exe browser_quiz_smoke.py
.\.venv\Scripts\python.exe browser_summary_smoke.py
.\.venv\Scripts\python.exe browser_teaching_smoke.py
.\.venv\Scripts\python.exe browser_email_smoke.py
```

The latest behavior run passed **57 tests**. The email browser check passes using a captured test mailbox; no real student messages are sent by tests. Older browser scripts explicitly use the legacy check-in fixture to isolate their original features. `browser_email_smoke.py` tests the required-by-default email workflow, including wrong-code rejection, location, and lecturer visibility. AI responses are mocked or labeled test examples too.

## 7. Current limitations and remaining work

The app and design documents are ready for a classroom rehearsal. The following checks still need to be completed:

- Test a real phone on the classroom network, including location sharing and offline feedback.
- Configure the sender and confirm delivery of a real code. Email verification confirms access to the listed mailbox; without roster names it cannot independently verify the entered name.
- Open an exported CSV in the intended spreadsheet program.
- Try an actual AI tool with a recording transcript and two consenting homework samples, then check the results.
- Perform the classroom demonstration and submit the repository through the course form.

This is a course prototype running on a demonstration server. Keep passwords, API keys, student data, and the `instance/` folder out of Git. When committing, include the new source files, templates, tests, and documents.
## Exercise 5 live understanding feedback

After check-in, students can select **I understand**, **Not completely** or **I'm confused** on the class page. Unlike Exercise 2 comments, these responses update a percentage chart under **Feedback** on the lecturer's session page every three seconds. Percentages use responding students as the denominator. Each new selection replaces that student's last answer in this session. Responses are linked to attendance in SQLite, but the chart shows only totals. Closing attendance stops voting and keeps the results available.

## Exercise 5 shared default roster

Unlike Exercise 2, lecturers can select **Students → Save as default roster** to copy active students into private SQLite storage. This replaces the application-wide default. New courses and new sessions (including scheduled sessions at first opening) include missing students. Existing IDs and emails take priority, including removed students. Saving a default does not rewrite past attendance or remove existing enrollments. Changes to a source spreadsheet do not sync automatically.

For sheets without IDs, use stable internal identifiers in the CSV student_id column. Keep all real CSVs outside Git.

Exercise 5 checks only the active course email for code delivery. The optional name can be in any language. Attendance and the lecturer CSV use the entered name, falling back to the roster name or email. The course roster stays unchanged.
