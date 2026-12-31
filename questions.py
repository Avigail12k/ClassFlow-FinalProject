"""Session Q&A. Anonymous questions have no author key or browser identifier."""
import time
from datetime import datetime, timezone
from flask import abort, flash, g, redirect, render_template, request, session, url_for


def register_questions(app, repo, lecturer_only):
    with repo.connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS lecture_questions(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL REFERENCES class_sessions(id) ON DELETE CASCADE,
                body TEXT NOT NULL, display_name TEXT, created_at TEXT NOT NULL,
                reply TEXT NOT NULL DEFAULT '', answered INTEGER NOT NULL DEFAULT 0,
                highlighted INTEGER NOT NULL DEFAULT 0, archived INTEGER NOT NULL DEFAULT 0);
            CREATE INDEX IF NOT EXISTS lecture_board ON lecture_questions(session_id,archived,id);
            CREATE TABLE IF NOT EXISTS question_votes(
                question_id INTEGER NOT NULL REFERENCES lecture_questions(id) ON DELETE CASCADE,
                voter TEXT NOT NULL, PRIMARY KEY(question_id,voter));
        """)

    @app.route('/lecturer/session/<code>/questions',methods=['GET','POST'])
    @lecturer_only
    def manage_questions(code):
        return board(code,True)

    @app.route('/join/<code>/questions',methods=['GET','POST'])
    def student_questions(code):
        return board(code,False)

    def board(code, teacher):
        order = request.args.get('sort','popular')
        if order not in ('popular','newest','oldest'):
            abort(400)
        archived = teacher and request.args.get('archive') == '1'
        with repo.connect() as db:
            db.execute('BEGIN IMMEDIATE' if request.method=='POST' else 'BEGIN')
            lesson = db.execute('''SELECT s.*,c.name AS course_name FROM class_sessions s
                LEFT JOIN courses c ON c.id=s.course_id WHERE s.code=?''',(code.upper(),)).fetchone()
            if not lesson:
                abort(404)
            sid = lesson['id']
            member = None
            voter = ''
            if not teacher:
                if session.get('student_until',0)>time.time() and session.get('student_browser')==g.browser_token:
                    member = db.execute("""SELECT a.id,a.name FROM attendance a JOIN enrollments e ON e.id=a.member_id
                        WHERE a.session_id=? AND e.active=1 AND e.course_key=? AND e.email=?
                        AND a.email_verified_at IS NOT NULL AND a.email=e.email""",
                        (sid,lesson['course_key'],session.get('student_email'))).fetchone()
                else:
                    member = db.execute('SELECT id,name FROM attendance WHERE session_id=? AND browser_token=?',
                                        (sid,g.browser_token)).fetchone()
                if not member:
                    if request.method=='POST' or 'feed' in request.args:
                        abort(403)
                    flash('Check in to this lecture to view its questions.','error')
                    return redirect(url_for('join',code=code))
                voter = app.extensions['email_verification'].digest(f"question-vote:{sid}:{member['id']}")
            if request.method=='POST':
                change(db,lesson,teacher,member,voter)
                return redirect(url_for(request.endpoint,code=code,sort=order,archive=int(archived)),303)
            ordering = {'popular':'votes DESC,q.id DESC','newest':'q.id DESC','oldest':'q.id ASC'}[order]
            questions = db.execute("""SELECT q.*,count(v.question_id) AS votes,
                coalesce(max(v.voter=?),0) AS voted FROM lecture_questions q
                LEFT JOIN question_votes v ON v.question_id=q.id
                WHERE q.session_id=? AND q.archived=? GROUP BY q.id ORDER BY """+ordering,
                (voter,sid,archived)).fetchall()
        return render_template('question_feed.html' if 'feed' in request.args else 'page.html',
            page='questions',lesson=lesson,teacher=teacher,questions=questions,order=order,
            archived=archived,display_name=member['name'] if member else None)

    def body(limit):
        text = request.form.get('body','').strip()
        if not text or len(text)>limit or any(ord(c)<32 and c not in '\r\n\t' for c in text):
            abort(400,description='Enter a valid message within the length limit.')
        return text

    def change(db,lesson,teacher,member,voter):
        sid = lesson['id']
        action = request.form.get('action')
        if not teacher and not lesson['is_open']:
            abort(409,description='This lecture has closed. You can still read the answers.')
        if not teacher and action=='ask':
            name = member['name'] if request.form.get('identity')=='named' else None
            db.execute("""INSERT INTO lecture_questions(session_id,body,display_name,created_at)
                        VALUES(?,?,?,?)""",(sid,body(1000),name,datetime.now(timezone.utc).isoformat()))
            return
        qid = request.form.get('question',type=int)
        q = db.execute('SELECT * FROM lecture_questions WHERE id=? AND session_id=?',(qid,sid)).fetchone()
        if not q or (not teacher and q['archived']):
            abort(404)
        if not teacher:
            if action=='vote':
                db.execute('INSERT OR IGNORE INTO question_votes VALUES(?,?)',(qid,voter))
            elif action=='unvote':
                db.execute('DELETE FROM question_votes WHERE question_id=? AND voter=?',(qid,voter))
            else:
                abort(403)
        elif action=='reply':
            db.execute('UPDATE lecture_questions SET reply=?,answered=1 WHERE id=?',(body(4000),qid))
        elif action in ('archive','restore','highlight','unhighlight','answer','reopen'):
            field = {'archive':'archived','restore':'archived','highlight':'highlighted',
                     'unhighlight':'highlighted','answer':'answered','reopen':'answered'}[action]
            db.execute(f'UPDATE lecture_questions SET {field}=? WHERE id=?',
                       (action in ('archive','highlight','answer'),qid))
        else:
            abort(400)
