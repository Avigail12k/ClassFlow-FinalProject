"""Student workspace scoped to a verified mailbox and active course memberships."""
import hmac
import secrets
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import abort, flash, g, redirect, render_template, request, session, url_for
from email_verification import normalize_email

ZONE = ZoneInfo('Asia/Jerusalem')
NAV = [('home','Home','layout-dashboard'),('courses','My courses','book-open'),
       ('attendance','Attendance','clipboard-check'),('assignments','Assignments','clipboard-list'),
       ('calendar','Calendar','calendar-days'),('notifications','Notifications','bell'),
       ('profile','Profile','user-round')]
MEMBERS = """SELECT e.id AS member,e.name,e.course_key,c.course_code,c.semester,c.color,
    coalesce(c.name,(SELECT title FROM class_sessions WHERE course_key=e.course_key
    ORDER BY id LIMIT 1)) AS course FROM enrollments e LEFT JOIN courses c ON c.id=e.course_key
    WHERE e.active=1 AND e.email=? AND (c.archived=0 OR (c.id IS NULL AND EXISTS
    (SELECT 1 FROM class_sessions WHERE course_key=e.course_key AND course_id IS NULL)))"""


def dashboard_identity(db, email):
    # Roster membership grants a dashboard, never access to a course.
    courses = [dict(r) for r in db.execute(MEMBERS+' ORDER BY course',(email,))]
    default = db.execute('SELECT name FROM default_roster WHERE email=?',(email,)).fetchone()
    if not courses and not default:
        return None, []
    name = next((c['name'] for c in courses if c['name']), None)
    return name or (default and default['name']) or email.split('@')[0], courses


def sign_in(email):
    session.update(student_email=email, student_until=time.time()+8*3600,
                   student_browser=g.browser_token)
    session.pop('student_request',None)


def workspace(db, email, courses):
    now = datetime.now(ZONE)
    stamp = now.strftime('%Y-%m-%dT%H:%M')
    today = stamp[:10]
    base = 'WITH mine AS ('+MEMBERS+'), lessons AS (SELECT m.*,s.id AS sid,s.code,s.title AS lesson,s.starts_at,s.is_open,s.started FROM mine m JOIN class_sessions s ON s.course_key=m.course_key) '
    def query(sql):
        return [dict(row) for row in db.execute(base+sql,(email,))]
    lessons = query("""SELECT l.*,a.checked_in_at,sm.member_id IS NOT NULL AS eligible
        FROM lessons l LEFT JOIN session_members sm ON sm.session_id=l.sid AND sm.member_id=l.member
        LEFT JOIN attendance a ON a.session_id=l.sid AND a.member_id=l.member
        ORDER BY l.starts_at,l.sid""")
    work = query("""SELECT l.*,t.id,t.title,t.due_at,t.rubric,w.id IS NOT NULL AS submitted
        FROM lessons l JOIN teaching_assignments t ON t.session_id=l.sid
        LEFT JOIN attendance a ON a.session_id=l.sid AND a.member_id=l.member
        LEFT JOIN teaching_work w ON w.assignment_id=t.id AND w.attendance_id=a.id
        ORDER BY t.due_at IS NULL,t.due_at,t.id DESC""")
    summaries = query("""SELECT l.*,t.id,t.title,t.created_at FROM lessons l
        JOIN teaching_tasks t ON t.session_id=l.sid WHERE t.kind='summary' AND t.is_shared=1
        AND t.result<>'' ORDER BY t.created_at DESC,t.id DESC""")
    news = query("""SELECT l.*,n.id,n.body,n.created_at FROM lessons l
        JOIN course_news n ON n.session_id=l.sid ORDER BY n.id DESC""")
    history = [s for s in lessons if s['eligible'] and s['started']]
    attended = sum(bool(s['checked_in_at']) for s in history)
    for course in courses:
        course['classes'] = [s for s in lessons if s['member']==course['member']]
    pending = [w for w in work if not w['submitted'] and (not w['due_at'] or w['due_at']>=stamp)]
    events = [(s['starts_at'],'Class',s['lesson'],s['course'],url_for('join',code=s['code']))
              for s in lessons if s['starts_at']]
    events += [(w['due_at'],'Due',w['title'],w['course'],url_for('teaching',code=w['code']))
               for w in work if w['due_at']]
    live = [s for s in lessons if s['is_open'] and not s['checked_in_at']]
    alerts = len(live)+len(news)+sum(bool(w['due_at']) for w in work if not w['submitted'])+len(summaries)
    return dict(courses=courses,work=work,news=news,summaries=summaries,history=history[::-1],
                attended=attended,rate=round(100*attended/len(history)) if history else None,
                pending=pending,events=sorted(events),today=today,stamp=stamp,now=now,
                classes=[s for s in lessons if (s['starts_at'] or '')[:10]==today],
                other_open=[s for s in lessons if s['is_open'] and (s['starts_at'] or '')[:10]!=today],
                live=live,alerts=alerts)


def register_portal(app,repo,lecturer_only,lesson_or_404):
    @app.template_filter('portal_date')
    def portal_date(value):
        return datetime.fromisoformat(value).strftime('%d %b %Y, %H:%M')

    verify = app.extensions['email_verification']
    mailer = app.extensions['mailer']
    with repo.connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS course_news(id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES class_sessions(id) ON DELETE CASCADE,
                body TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS student_signins(id TEXT PRIMARY KEY,email TEXT NOT NULL,
                browser TEXT NOT NULL,digest TEXT NOT NULL,expires REAL NOT NULL,tries INTEGER DEFAULT 0);
        """)
        if 'due_at' not in {r['name'] for r in db.execute('PRAGMA table_info(teaching_assignments)')}:
            db.execute('ALTER TABLE teaching_assignments ADD COLUMN due_at TEXT')

    @app.after_request
    def private_student(response):
        if request.path.startswith('/student'):
            response.headers['Cache-Control']='no-store'
        return response

    @app.post('/lecturer/session/<code>/announce')
    @lecturer_only
    def announce(code):
        lesson = lesson_or_404(code)
        body = request.form.get('body','').strip()
        if not body or len(body)>2000 or lesson['archived']:
            abort(400)
        with repo.connect() as db:
            db.execute('INSERT INTO course_news(session_id,body,created_at) VALUES(?,?,?)',
                       (lesson['id'],body,datetime.now(ZONE).isoformat()))
        flash('Announcement published to enrolled students.','success')
        return redirect(url_for('teaching',code=code))

    @app.post('/student/logout')
    def student_logout():
        for key in ('student_email','student_until','student_browser','student_request'):
            session.pop(key,None)
        return redirect(url_for('student_login'))

    @app.route('/student/login',methods=['GET','POST'])
    def student_login():
        error = None
        if request.method=='POST':
            try:
                if 'pin' in request.form:
                    key = session.get('student_request','')
                    with repo.connect() as db:
                        db.execute('BEGIN IMMEDIATE')
                        row = db.execute("""SELECT * FROM student_signins
                            WHERE id=? AND browser=? AND expires>? AND tries<?""",
                            (key,g.browser_token,time.time(),verify.MAX_ATTEMPTS)).fetchone()
                        if row and hmac.compare_digest(row['digest'],verify.digest(key+':'+request.form['pin'].strip())):
                            db.execute('DELETE FROM student_signins WHERE id=?',(key,))
                            sign_in(row['email'])
                            return redirect(url_for('student_home'))
                        db.execute('UPDATE student_signins SET tries=tries+1 WHERE id=? AND browser=?',
                                   (key,g.browser_token))
                    error='Invalid or expired code. Try again or request a new one.'
                elif 'reset' in request.form:
                    session.pop('student_request',None)
                    return redirect(url_for('student_login'))
                else:
                    email=normalize_email(request.form.get('email',''))
                    if not mailer.available:
                        raise ValueError('Email delivery is unavailable. Contact your lecturer.')
                    key,pin=secrets.token_hex(24),f'{secrets.randbelow(1000000):06d}'
                    with repo.connect() as db:
                        db.execute('BEGIN IMMEDIATE')
                        now=time.time()
                        db.execute('DELETE FROM student_signins WHERE expires<=? OR browser=?',(now,g.browser_token))
                        verify.limit(db,now,'portal:'+g.browser_token,'portal:'+email)
                        enrolled, _ = dashboard_identity(db,email)
                        if enrolled:
                            db.execute('INSERT INTO student_signins(id,email,browser,digest,expires) VALUES(?,?,?,?,?)',
                                       (key,email,g.browser_token,verify.digest(key+':'+pin),now+verify.TTL))
                    if enrolled:
                        mailer.send(email,pin,'Student dashboard')
                    session['student_request']=key
                    return redirect(url_for('student_login'))
            except ValueError as exc:
                error=str(exc)
        return render_template('portal.html',tab='login',error=error)

    @app.get('/student')
    @app.get('/student/<tab>')
    def student_home(tab='home'):
        if tab not in dict((key,label) for key,label,_ in NAV):
            abort(404)
        email=session.get('student_email')
        if not email or session.get('student_until',0)<=time.time() or session.get('student_browser')!=g.browser_token:
            return redirect(url_for('student_login'))
        with repo.connect() as db:
            db.execute('BEGIN')
            name,courses=dashboard_identity(db,email)
            if not name:
                return redirect(url_for('student_login'))
            data=workspace(db,email,courses)
        return render_template('portal.html',tab=tab,nav=NAV,name=name,email=email,**data)
