"""Course directory and session lifecycle. Existing join codes remain permanent."""
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from flask import abort, flash, redirect, render_template, request, url_for

COLORS = {"": "Default", "rose": "Coral", "iris": "Lavender", "sky": "Sky blue", "peach": "Peach"}
TABS = {"overview": "Overview", "sessions": "Sessions", "students": "Students",
        "attendance": "Attendance", "polls": "Quizzes and polls", "summaries": "Lesson summaries",
        "homework": "Homework", "feedback": "Feedback"}


def migrate(db):
    db.execute("BEGIN IMMEDIATE")
    db.execute("""CREATE TABLE IF NOT EXISTS courses(
        id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL, course_code TEXT COLLATE NOCASE NOT NULL,
        semester TEXT COLLATE NOCASE NOT NULL, description TEXT NOT NULL DEFAULT '',
        color TEXT NOT NULL DEFAULT '', archived INTEGER NOT NULL DEFAULT 0,
        UNIQUE(course_code,semester))""")
    fields = {r["name"] for r in db.execute("PRAGMA table_info(class_sessions)")}
    for field, definition in {
        "course_id": "TEXT REFERENCES courses(id) CHECK(course_id IS NULL OR course_id=course_key)",
        "starts_at": "TEXT", "started": "INTEGER NOT NULL DEFAULT 1",
        "first_open_date": "TEXT"
    }.items():
        if field not in fields:
            db.execute(f"ALTER TABLE class_sessions ADD COLUMN {field} {definition}")
    db.execute("CREATE INDEX IF NOT EXISTS course_dates ON class_sessions(course_id,starts_at)")
    columns = {row['name'] for row in db.execute("PRAGMA table_info(courses)")}
    for name, default in [('minimum',75), ('warning',5), ('streak',3)]:
        if name not in columns:
            db.execute(f"ALTER TABLE courses ADD COLUMN {name} INTEGER NOT NULL DEFAULT {default}")


def attendance_overview(db, key, minimum):
    rows = db.execute("""SELECT s.id, coalesce(s.starts_at,s.first_open_date) AS stamp,
            e.id AS member, e.name, e.active, a.id IS NOT NULL AS present
        FROM class_sessions s JOIN session_members m ON m.session_id=s.id
        JOIN enrollments e ON e.id=m.member_id
        LEFT JOIN attendance a ON a.session_id=s.id AND a.member_id=m.member_id
        WHERE s.course_id=? AND s.started=1 AND s.is_open=0""", (key,))
    people, weeks, undated = {}, {}, set()
    total = attended = 0
    for row in rows:
        total += 1
        attended += row['present']
        if row['active']:
            person = people.setdefault(row['member'], dict(name=row['name'], hits=0, total=0))
            person['total'] += 1
            person['hits'] += row['present']
        if not row['stamp']:
            undated.add(row['id'])
            continue
        day = date.fromisoformat(row['stamp'][:10])
        sunday = day - timedelta(days=(day.weekday()+1) % 7)
        week = weeks.setdefault(sunday, dict(hits=0, total=0))
        week['total'] += 1
        week['hits'] += row['present']

    low = []
    for person in people.values():
        rate = 100 * person['hits'] / person['total']
        if rate < minimum:
            low.append(dict(person, rate=round(rate, 1)))
    low.sort(key=lambda p: (p['rate'], p['name']))
    points = []
    for i, (start, week) in enumerate(sorted(weeks.items())):
        rate = round(100 * week['hits'] / week['total'], 1)
        x = 320 if len(weeks) == 1 else 60 + 530*i/(len(weeks)-1)
        points.append(dict(week, start=start, rate=rate, x=x, y=225-2*rate))
    return dict(average=round(100*attended/total, 1) if total else None,
                low=low, points=points, undated=len(undated))


def get_course(db, key):
    course = db.execute("SELECT * FROM courses WHERE id=?", (key,)).fetchone()
    if not course:
        abort(404)
    return course


def field(name, limit, optional=False):
    value = request.form.get(name, "").strip()
    if (not optional and not value) or len(value) > limit or (
            name != 'description' and any(ord(c) < 32 for c in value)):
        raise ValueError(f"Check {name.replace('_', ' ')}. Use up to {limit} characters.")
    return value


def start_time():
    date, time = request.form.get('date', ''), request.form.get('time', '')
    if not date and not time:
        return None
    try:
        return datetime.strptime(date+' '+time, '%Y-%m-%d %H:%M').isoformat(timespec='minutes')
    except ValueError:
        raise ValueError("Enter both a valid date and a valid time.") from None


def move(db, lesson, key):
    """Move one unassigned meeting without granting its roster access to other classes."""
    sid = lesson['id']
    if lesson['course_id'] or get_course(db, key)['archived']:
        raise ValueError("Select an unassigned session and an active course.")
    members = db.execute("""SELECT * FROM enrollments WHERE id IN (
        SELECT member_id FROM session_members WHERE session_id=?
        UNION SELECT member_id FROM attendance WHERE session_id=?)""", (sid, sid)).fetchall()
    for old in members:
        identity = (key, old['student_id'], old['email'])
        target = db.execute("""SELECT id FROM enrollments WHERE course_key=?
            AND student_id=? AND email=?""", identity).fetchone()
        if target:
            mid = target['id']
        else:
            mid = db.execute("""INSERT INTO enrollments(course_key,student_id,email,name,active)
                VALUES(?,?,?,?,0)""", (*identity, old['name'])).lastrowid
        db.execute("UPDATE attendance SET member_id=? WHERE session_id=? AND member_id=?",
                   (mid, sid, old['id']))
        db.execute("UPDATE session_members SET member_id=? WHERE session_id=? AND member_id=?",
                   (mid, sid, old['id']))
    db.execute("UPDATE class_sessions SET course_key=?,course_id=? WHERE id=?", (key, key, sid))
    from students import release_roster
    release_roster(db,lesson['course_key'])
    db.execute("UPDATE email_challenges SET consumed=1 WHERE session_id=?", (sid,))
    db.execute("""UPDATE attendance SET member_id=(SELECT id FROM enrollments e WHERE
        e.course_key=? AND ((attendance.email_verified_at IS NOT NULL AND e.email=attendance.email)
        OR (attendance.email IS NULL AND e.student_id=attendance.student_id)))
        WHERE session_id=? AND member_id IS NULL""", (key, sid))
    db.execute("""INSERT OR IGNORE INTO session_members SELECT ?,id FROM enrollments
        WHERE course_key=? AND ((active=1 AND ?) OR id IN (
        SELECT member_id FROM attendance WHERE session_id=?))""", (sid, key, lesson['is_open'], sid))


def register(app, repo, lecturer_only):
    @app.get('/lecturer/courses')
    @lecturer_only
    def directory():
        q = request.args.get('q', '').strip().casefold()
        state = request.args.get('state', 'active')
        term = request.args.get('term', '')
        with repo.connect() as db:
            rows = db.execute("""SELECT c.*, count(s.id) AS total, coalesce(sum(s.is_open),0) AS live
                FROM courses c LEFT JOIN class_sessions s ON s.course_id=c.id
                GROUP BY c.id ORDER BY c.name COLLATE NOCASE,c.semester DESC""").fetchall()
        courses = [c for c in rows if (state == 'all' or state == ('archived' if c['archived'] else 'active'))
                   and (not term or c['semester'] == term)
                   and any(q in c[k].casefold() for k in ('name','course_code','description','semester'))]
        groups = {}
        if state in ('all','active','unassigned') and not term:
            for s in repo.sessions():
                if not s['course_id'] and (q in s['title'].casefold() or q in s['code'].casefold()):
                    groups.setdefault(s['course_key'], []).append(s)
        return render_template('page.html', page='directory', section='courses', catalog=courses,
                               terms=sorted({c['semester'] for c in rows}), groups=groups, state=state)

    @app.route('/lecturer/courses/new', methods=['GET','POST'])
    @app.route('/lecturer/courses/<key>/edit', methods=['GET','POST'])
    @lecturer_only
    def course_form(key=None):
        source = request.args.get('from_session')
        with repo.connect() as db:
            course = get_course(db,key) if key else None
            old = None
            if source and not course:
                old = db.execute("""SELECT s.*, (SELECT count(*) FROM class_sessions
                    WHERE course_key=s.course_key) AS total FROM class_sessions s
                    WHERE code=? AND course_id IS NULL""", (source,)).fetchone()
                if not old:
                    abort(404)
        if request.method == 'POST':
            try:
                color = request.form.get('color','')
                if color not in COLORS:
                    raise ValueError("Choose a listed cover color.")
                values = (field('name',120), field('course_code',40), field('semester',60),
                          field('description',2000,True), color)
                with repo.connect() as db:
                    db.execute("BEGIN IMMEDIATE")
                    if course:
                        db.execute("""UPDATE courses SET name=?,course_code=?,semester=?,description=?,
                            color=? WHERE id=?""", (*values,key))
                    else:
                        key = old['course_key'] if old else secrets.token_hex(16)
                        if old and not db.execute("""SELECT 1 FROM class_sessions WHERE code=?
                                AND course_key=? AND course_id IS NULL""",(source,key)).fetchone():
                            abort(409)
                        db.execute("""INSERT INTO courses(name,course_code,semester,description,color,id)
                            VALUES(?,?,?,?,?,?)""", (*values,key))
                        if old:
                            db.execute("UPDATE class_sessions SET course_id=? WHERE course_key=?", (key,key))
                        else:
                            from students import include_defaults
                            include_defaults(db,key)
                flash("Course saved.", "success")
                return redirect(url_for("course",key=key))
            except ValueError as exc:
                flash(str(exc),'error')
            except sqlite3.IntegrityError:
                flash("That course code is already in use this semester.", "error")
        return render_template('page.html',page='course_form',section='courses',course=dict(course) if course else None,
                               old=old,colors=COLORS)

    @app.route('/lecturer/courses/<key>', methods=['GET','POST'])
    @lecturer_only
    def course(key):
        tab = request.args.get('tab','overview')
        if tab not in TABS:
            abort(404)
        with repo.connect() as db:
            item = get_course(db,key)
        if tab == 'students':
            return app.view_functions['students'](None, course=item, tabs=TABS)
        if request.method == 'POST':
            action = request.form.get('action')
            try:
                if action == 'new':
                    code = repo.create_session(field('title',120),key,start_time(),
                                               request.form.get('open') == 'yes')
                    flash("Session created.", "success")
                    return redirect(url_for('detail',code=code))
                if action not in ('archive','restore'):
                    abort(400)
                with repo.connect() as db:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("UPDATE courses SET archived=? WHERE id=?", (action=='archive',key))
                    if action == 'archive':
                        db.execute("UPDATE class_sessions SET is_open=0 WHERE course_id=?", (key,))
                        db.execute("""UPDATE quizzes SET is_open=0 WHERE session_id IN
                            (SELECT id FROM class_sessions WHERE course_id=?)""",(key,))
                        db.execute("""UPDATE email_challenges SET consumed=1 WHERE session_id IN
                            (SELECT id FROM class_sessions WHERE course_id=?)""",(key,))
                flash("Course archived." if action=='archive' else "Course restored.", "success")
                return redirect(url_for('course',key=key))
            except ValueError as exc:
                flash(str(exc),'error')
        with repo.connect() as db:
            lessons = db.execute("""SELECT s.*, count(a.id) AS attendance_count FROM class_sessions s
                LEFT JOIN attendance a ON a.session_id=s.id WHERE s.course_id=?
                GROUP BY s.id ORDER BY s.is_open DESC,s.starts_at DESC,s.id DESC""",(key,)).fetchall()
            count = db.execute("SELECT count(*) FROM enrollments WHERE course_key=? AND active=1",
                               (key,)).fetchone()[0]
            overview = attendance_overview(db,key,item['minimum']) if tab == 'attendance' else None
        return render_template('page.html',page='course',course=item,section='courses',tab=tab,
                               attendance=overview,
                               tabs=TABS,lessons=lessons,enrolled=count)

    @app.route('/lecturer/session/<code>/assign',methods=['GET','POST'])
    @lecturer_only
    def assign(code):
        try:
            with repo.connect() as db:
                if request.method == 'POST':
                    db.execute("BEGIN IMMEDIATE")
                s = db.execute("SELECT * FROM class_sessions WHERE code=? AND course_id IS NULL",
                               (code,)).fetchone()
                if not s:
                    abort(404)
                if request.method == 'POST':
                    key = request.form.get('course')
                    move(db,s,key)
                    flash("Session moved. Check the destination roster before sharing the link.",'success')
                    return redirect(url_for('course',key=key,tab='sessions'))
                choices = db.execute("SELECT * FROM courses WHERE archived=0 ORDER BY name").fetchall()
        except (ValueError,sqlite3.IntegrityError):
            flash("Move cancelled. Check the destination for conflicting IDs or emails. No records changed.",'error')
            return redirect(url_for('assign',code=code))
        return render_template('page.html',page='assign',section='courses',lesson=s,choices=choices)

    @app.post('/lecturer/session/<code>/open')
    @lecturer_only
    def open_session(code):
        with repo.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            s = db.execute("SELECT * FROM class_sessions WHERE code=?",(code,)).fetchone()
            if not s:
                abort(404)
            if s['course_id'] and get_course(db,s['course_id'])['archived']:
                flash("Restore the course before opening attendance.",'error')
            else:
                if not s['started']:
                    from students import include_defaults
                    include_defaults(db,s['course_key'])
                db.execute("""UPDATE class_sessions SET is_open=1,started=1,
                    first_open_date=CASE WHEN started=0 THEN ? ELSE first_open_date END WHERE id=?""",
                    (datetime.now(ZoneInfo('Asia/Jerusalem')).date().isoformat(), s['id']))
                db.execute("""INSERT OR IGNORE INTO session_members SELECT ?,id FROM enrollments
                    WHERE course_key=? AND active=1""",(s['id'],s['course_key']))
                flash("Attendance is open.",'success')
        return redirect(url_for('detail',code=code))
