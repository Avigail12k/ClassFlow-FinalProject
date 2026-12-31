"""Course-scoped rosters. A course owns several independently joinable sessions."""
import csv
import io
import re
import sqlite3
from flask import abort, flash, redirect, render_template, request, url_for


def backup_before_migration(path):
    """Keep one consistent pre-course backup next to an existing private database."""
    from pathlib import Path
    source = Path(path)
    if not source.is_file():
        return
    from contextlib import closing
    with closing(sqlite3.connect(path)) as db:
        fields = {r[1] for r in db.execute("PRAGMA table_info(class_sessions)")}
        if not fields or 'course_id' in fields:
            return
        backup = source.with_suffix('.before-directory.sqlite3' if 'course_key' in fields else '.before-courses.sqlite3')
        if backup.exists():
            return
        import secrets
        temporary = backup.with_suffix('.' + secrets.token_hex(8) + '.pending.sqlite3')
        with closing(sqlite3.connect(temporary)) as target:
            db.backup(target)
        temporary.replace(backup)


def migrate(db):
    db.execute("BEGIN IMMEDIATE")
    if "course_key" not in {r["name"] for r in db.execute("PRAGMA table_info(class_sessions)")}:
        db.execute("ALTER TABLE class_sessions ADD COLUMN course_key TEXT")
    db.execute("UPDATE class_sessions SET course_key=lower(hex(randomblob(16))) WHERE course_key IS NULL")
    db.execute("CREATE INDEX IF NOT EXISTS course_sessions ON class_sessions(course_key)")
    db.execute("""CREATE TABLE IF NOT EXISTS default_roster(
        name TEXT NOT NULL, student_id TEXT PRIMARY KEY COLLATE NOCASE,
        email TEXT NOT NULL UNIQUE COLLATE NOCASE)""")
    db.execute("""CREATE TABLE IF NOT EXISTS enrollments(
        id INTEGER PRIMARY KEY, course_key TEXT NOT NULL, name TEXT NOT NULL,
        student_id TEXT NOT NULL COLLATE NOCASE, email TEXT NOT NULL COLLATE NOCASE,
        active INTEGER NOT NULL DEFAULT 1,
        UNIQUE(course_key, student_id), UNIQUE(course_key,email))""")
    db.execute("""CREATE TABLE IF NOT EXISTS roster_origins(
        member_id INTEGER PRIMARY KEY REFERENCES enrollments(id) ON DELETE CASCADE,
        student_id TEXT NOT NULL COLLATE NOCASE, email TEXT NOT NULL COLLATE NOCASE)""")
    db.execute("""CREATE INDEX IF NOT EXISTS roster_source ON roster_origins(student_id,email)""")
    remember_defaults(db)
    db.execute("""CREATE TABLE IF NOT EXISTS session_members(
        session_id INTEGER REFERENCES class_sessions(id) ON DELETE CASCADE,
        member_id INTEGER REFERENCES enrollments(id) ON DELETE CASCADE,
        PRIMARY KEY(session_id,member_id))""")
    if "member_id" not in {r["name"] for r in db.execute("PRAGMA table_info(attendance)")}:
        db.execute("ALTER TABLE attendance ADD COLUMN member_id INTEGER REFERENCES enrollments(id)")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS attendance_member ON attendance(session_id,member_id)")


def remember_defaults(db):
    # Bind exact matches only. Never guess which person owns a conflicting ID.
    db.execute("""INSERT OR IGNORE INTO roster_origins(member_id,student_id,email)
        SELECT e.id,d.student_id,d.email FROM enrollments e
        JOIN default_roster d ON e.student_id=d.student_id AND e.email=d.email""")


def include_defaults(db, key):
    # Retain the original association across course-specific edits and removals.
    db.execute("""INSERT INTO enrollments(course_key,name,student_id,email)
        SELECT ?,d.name,d.student_id,d.email FROM default_roster d
        WHERE NOT EXISTS (SELECT 1 FROM roster_origins o JOIN enrollments e ON e.id=o.member_id
          WHERE e.course_key=? AND o.student_id=d.student_id AND o.email=d.email)
        ON CONFLICT DO NOTHING""", (key,key))
    remember_defaults(db)


def release_roster(db, key):
    """Only clean up the last standalone session's unreferenced enrollments."""
    db.execute("""DELETE FROM enrollments WHERE course_key=?
        AND NOT EXISTS (SELECT 1 FROM courses WHERE id=?)
        AND NOT EXISTS (SELECT 1 FROM class_sessions WHERE course_key=?)
        AND NOT EXISTS (SELECT 1 FROM attendance WHERE member_id=enrollments.id)
        AND NOT EXISTS (SELECT 1 FROM session_members WHERE member_id=enrollments.id)""",
        (key,key,key))


def snapshot(db, session_id, key):
    db.execute("""INSERT INTO session_members SELECT ?,id FROM enrollments
                  WHERE course_key=? AND active=1""", (session_id, key))


def validate(row):
    from email_verification import normalize_email
    name, sid, email = (row.get(k, '').strip() for k in ('name','student_id','email'))
    if not name or len(name)>100 or any(ord(c)<32 for c in name):
        raise ValueError("Enter a name of 1–100 characters.")
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,39}', sid):
        raise ValueError("Use 1–40 letters or digits for the ID. Dots, hyphens and underscores are allowed.")
    return name, sid, normalize_email(email)


def csv_rows(upload):
    if not upload or not upload.filename.lower().endswith('.csv'):
        raise ValueError("Choose a UTF-8 CSV file.")
    try:
        reader = csv.reader(io.StringIO(upload.read().decode('utf-8-sig'), newline=''), strict=True)
        headers = [v.strip().lower().replace(' ','_') for v in next(reader, [])]
        headers = [{'academic_email':'email','student_name':'name','id':'student_id'}.get(v,v) for v in headers]
        if sorted(headers) != ['email','name','student_id']:
            raise ValueError("CSV headers must be name, student_id, email.")
        rows = []
        for line, values in enumerate(reader, 2):
            if not values:
                continue
            if len(values)!=3:
                raise ValueError(f"Row {line} must contain three fields.")
            rows.append((line, dict(zip(headers,values))))
        if not rows:
            raise ValueError("The CSV contains no students.")
        return rows
    except (UnicodeDecodeError, csv.Error):
        raise ValueError("Unable to read the file. Save it as UTF-8 CSV.") from None


def invalidate(db, key, email):
    db.execute("""UPDATE email_challenges SET consumed=1 WHERE email=? AND
        session_id IN (SELECT id FROM class_sessions WHERE course_key=?)""", (email,key))


def remove(db, key, member):
    invalidate(db, key, member['email'])
    db.execute('UPDATE enrollments SET active=0 WHERE id=?', (member['id'],))
    db.execute("""DELETE FROM session_members WHERE member_id=? AND session_id IN
        (SELECT id FROM class_sessions WHERE is_open=1) AND session_id NOT IN
        (SELECT session_id FROM attendance WHERE member_id=?)""", (member['id'],member['id']))


def save(db, key, values, member=None):
    name, sid, email = values
    matches = db.execute("""SELECT * FROM enrollments WHERE course_key=?
        AND (student_id=? OR email=?)""",(key,sid,email)).fetchall()
    if not member and len(matches)==1 and not matches[0]['active']:
        old = matches[0]
        if old['email']==email and old['student_id'].casefold()==sid.casefold():
            member=old
    if any(not member or r['id']!=member['id'] for r in matches):
        raise ValueError("This ID or email already belongs to a student in this course.")
    if member:
        mid=member['id']
        invalidate(db,key,member['email'])
        db.execute("UPDATE enrollments SET name=?,student_id=?,email=?,active=1 WHERE id=?", (*values,mid))
    else:
        mid=db.execute("INSERT INTO enrollments(course_key,name,student_id,email) VALUES(?,?,?,?)",
                       (key,*values)).lastrowid
    # Link unclaimed legacy records only by verified email or by ID when email is absent.
    db.execute("""UPDATE attendance SET member_id=? WHERE member_id IS NULL AND
        session_id IN (SELECT id FROM class_sessions WHERE course_key=?) AND
        ((email_verified_at IS NOT NULL AND lower(email)=?) OR (email IS NULL AND student_id=?))""",
        (mid,key,email,sid))
    db.execute("""INSERT OR IGNORE INTO session_members SELECT id,? FROM class_sessions
        WHERE course_key=? AND (is_open=1 OR id IN (SELECT session_id FROM attendance WHERE member_id=?))""",
        (mid,key,mid))


def report(db, lesson):
    key=lesson['course_key']
    people={r['id']:dict(r,history=[],present=0,here=False) for r in db.execute(
        "SELECT * FROM enrollments WHERE course_key=? AND active=1 ORDER BY name COLLATE NOCASE",(key,))}
    history=db.execute("""SELECT m.member_id,s.code,s.title,s.is_open,a.checked_in_at
        FROM session_members m JOIN class_sessions s ON s.id=m.session_id
        LEFT JOIN attendance a ON a.session_id=s.id AND a.member_id=m.member_id
        WHERE s.course_key=? ORDER BY s.id DESC""",(key,))
    for row in history:
        p=people.get(row['member_id'])
        if p:
            p['history'].append(row)
            if row['checked_in_at']:
                p['present']+=1
                if row['code']==lesson['code']:
                    p['here']=True
    for p in people.values():
        n=len(p['history'])
        p['rate']=round(100*p['present']/n,1) if n else None
    total, attended=db.execute("""SELECT count(*),count(a.id) FROM session_members m
        JOIN class_sessions s ON s.id=m.session_id LEFT JOIN attendance a
        ON a.session_id=s.id AND a.member_id=m.member_id WHERE s.course_key=?""",(key,)).fetchone()
    return list(people.values()), round(100*attended/total,1) if total else None


def register_students(app, repo, lecturer_only, lesson_or_404):
    @app.errorhandler(413)
    def upload_too_large(error):
        return render_template('page.html', page='error',
            message='Upload too large. Split the data into smaller files under 250 KB.'), 413

    @app.route('/lecturer/session/<code>/students', methods=['GET','POST'])
    @lecturer_only
    def students(code, course=None, tabs=None):
        lesson = lesson_or_404(code) if code else dict(course_key=course['id'], code=None,
                                                       title=course['name'], is_open=False)
        key=lesson['course_key']
        if request.method=='POST':
            action=request.form.get('action')
            try:
                if action=='defaults':
                    with repo.connect() as db:
                        db.execute('BEGIN IMMEDIATE')
                        db.execute('DELETE FROM default_roster')
                        count=db.execute("""INSERT INTO default_roster SELECT name,student_id,email
                            FROM enrollments WHERE course_key=? AND active=1""",(key,)).rowcount
                        if not count:
                            raise ValueError('Enroll students before saving a default roster.')
                        remember_defaults(db)
                    flash(f'Saved {count} students as the default roster.', 'success')
                    return redirect(request.path)
                if action=='start':
                    title=request.form.get('title','').strip()
                    if not title or len(title)>120 or any(ord(c)<32 for c in title):
                        raise ValueError('Enter a session name of 1–120 characters.')
                    return redirect(url_for('detail',code=repo.create_session(title,key)))
                if action not in ('add','edit','remove','import'):
                    abort(400)
                rows=csv_rows(request.files.get('file')) if action=='import' else [(None,request.form)]
                with repo.connect() as db:
                    db.execute('BEGIN IMMEDIATE')
                    member=None
                    if action in ('edit','remove'):
                        member=db.execute('SELECT * FROM enrollments WHERE course_key=? AND id=? AND active=1',
                                          (key,request.form.get('member'))).fetchone()
                        if not member:
                            abort(404)
                    if action=='remove':
                        remove(db, key, member)
                    else:
                        for line,row in rows:
                            try:
                                save(db,key,validate(row),member)
                            except ValueError as exc:
                                if line:
                                    raise ValueError(f"Row {line} — {exc} No students imported.") from exc
                                raise
                flash({'remove':'Student removed. Attendance records retained.', 'add':'Student enrolled.',
                       'edit':'Student updated.', 'import':f'Imported {len(rows)} students.'}[action],'success')
            except ValueError as exc:
                flash(str(exc),'error')
            except sqlite3.IntegrityError:
                flash('Conflicting attendance records. Check the ID and email. No changes saved.','error')
            return redirect(url_for('students',code=code) if code else
                            url_for('course', key=key, tab='students'))
        with repo.connect() as db:
            people,rate=report(db,lesson)
        return render_template('page.html',page='students',lesson=lesson,people=people,rate=rate,
                               course=course,tabs=tabs,tab='students',section='courses',here=sum(p['here'] for p in people))
