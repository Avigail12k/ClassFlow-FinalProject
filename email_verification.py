"""Roster-only, browser-bound email verification for attendance."""
import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import ssl
import time
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from flask import abort, flash, g, redirect, render_template, request, session, url_for


def normalize_email(value):
    value = value.strip().lower()
    if len(value) > 254 or not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,63}", value):
        raise ValueError('Enter a valid email address from the class list.')
    return value


class SMTPMailer:
    def __init__(self, config, instance_path):
        path = Path(instance_path) / 'mail-settings.json'
        settings = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        def setting(key, default=''):
            return config.get(key, os.environ.get(key, settings.get(key, default)))
        self.host = setting('SMTP_HOST', 'smtp.gmail.com')
        self.port = int(setting('SMTP_PORT', 465))
        self.username = setting('SMTP_USERNAME')
        self.password = setting('SMTP_PASSWORD')
        self.sender = setting('SMTP_FROM', self.username)

    @property
    def available(self):
        return bool(self.host and self.username and self.password and self.sender)

    def send(self, email, code, title):
        if not self.available:
            raise ValueError('Email delivery is not configured. Ask your lecturer to set up the sender.')
        message = EmailMessage()
        message['From'] = self.sender
        message['To'] = email
        message['Subject'] = ('Your Classroom dashboard login code' if title == 'Student dashboard' else 'Your Classroom attendance verification code')
        message.set_content(f'Your verification code is: {code}\n\nClass: {title}\n'
                            'It expires in 10 minutes. Enter it in the same browser where you requested it.\n'
                            'Do not share this code. If you did not request it, ignore this email.\n')
        try:
            context = ssl.create_default_context()
            if self.port == 465:
                connection = smtplib.SMTP_SSL(self.host, self.port, timeout=15, context=context)
            else:
                connection = smtplib.SMTP(self.host, self.port, timeout=15)
            with connection as smtp:
                if self.port != 465:
                    smtp.starttls(context=context)
                smtp.login(self.username, self.password)
                refused = smtp.send_message(message)
                if refused:
                    raise ValueError('Email could not be delivered. Try again later or contact your lecturer.')
        except (OSError, smtplib.SMTPException):
            # SMTP errors may contain credentials or student addresses; do not expose them.
            raise ValueError('Email could not be delivered. Try again later or contact your lecturer.') from None


class EmailVerificationRepository:
    TTL = 600
    MAX_ATTEMPTS = 5
    REQUEST_COOLDOWN = 60

    def __init__(self, attendance, secret):
        self.attendance = attendance
        self.secret = secret.encode() if isinstance(secret, str) else secret
        with attendance.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS student_roster (
                    email TEXT PRIMARY KEY, expected_name TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1);
                CREATE TABLE IF NOT EXISTS email_challenges (
                    id TEXT PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES class_sessions(id) ON DELETE CASCADE,
                    browser_token TEXT NOT NULL, email TEXT NOT NULL, name TEXT NOT NULL,
                    code_hash TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL NOT NULL,
                    sent INTEGER NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,
                    verified INTEGER NOT NULL DEFAULT 0, consumed INTEGER NOT NULL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS email_challenge_lookup ON email_challenges(session_id,browser_token);
                CREATE TABLE IF NOT EXISTS email_request_limits (
                    id INTEGER PRIMARY KEY, browser_hash TEXT NOT NULL, email_hash TEXT NOT NULL, created_at REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS email_limit_time ON email_request_limits(created_at);
            ''')

    def digest(self, value):
        return hmac.new(self.secret, value.encode(), hashlib.sha256).hexdigest()

    def import_roster(self, entries, course_key=None):
        """Compatibility import for older two-column lists, scoped to one course."""
        from students import remove, save
        roster = {normalize_email(email): name.strip() for email, name in entries}
        if not roster or any(len(n)>100 or any(ord(c)<32 for c in n) for n in roster.values()):
            raise ValueError("Enter valid names and emails.")
        key = course_key or self.attendance.import_course or secrets.token_hex(16)
        with self.attendance.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for row in db.execute("SELECT * FROM enrollments WHERE course_key=? AND active=1",(key,)).fetchall():
                if row["email"] not in roster:
                    remove(db, key, row)
            for email, name in roster.items():
                old = db.execute("SELECT * FROM enrollments WHERE course_key=? AND email=?",(key,email)).fetchone()
                sid = old["student_id"] if old else "email-" + hashlib.sha256(email.encode()).hexdigest()[:32]
                save(db,key,(name or (old["name"] if old else ""),sid,email),old)
        if course_key is None:
            self.attendance.import_course = key
        return len(roster)

    def roster_count(self):
        with self.attendance.connect() as db:
            return db.execute("""SELECT COUNT(DISTINCT e.email) FROM enrollments e WHERE e.active=1
                AND (EXISTS (SELECT 1 FROM courses c WHERE c.id=e.course_key AND c.archived=0)
                  OR EXISTS (SELECT 1 FROM class_sessions s WHERE s.course_key=e.course_key
                             AND s.course_id IS NULL))""").fetchone()[0]

    def limit(self, db, now, browser, email):
        browser_hash, email_hash = self.digest(browser), self.digest(email)
        db.execute('DELETE FROM email_request_limits WHERE created_at <= ?', (now - self.REQUEST_COOLDOWN,))
        db.execute('DELETE FROM email_challenges WHERE expires_at < ?', (now - 86400,))
        limits = db.execute('''SELECT COUNT(*) AS total,
            MAX(browser_hash=? OR email_hash=?) AS recent_match
            FROM email_request_limits''', (browser_hash, email_hash)).fetchone()
        if limits['total'] >= 300 or limits['recent_match']:
            raise ValueError('Too many code requests. Wait one minute before requesting another code.')
        db.execute('INSERT INTO email_request_limits(browser_hash,email_hash,created_at) VALUES (?,?,?)',
                   (browser_hash, email_hash, now))

    def issue(self, session_id, browser, email, name):
        with self.attendance.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            now = time.time()
            self.limit(db, now, browser, email)
            roster = db.execute("""SELECT e.name AS expected_name FROM enrollments e
                JOIN class_sessions s ON s.course_key=e.course_key
                WHERE s.id=? AND e.email=? AND e.active=1""", (session_id,email)).fetchone()
            title = db.execute('SELECT title FROM class_sessions WHERE id=? AND is_open=1', (session_id,)).fetchone()
            if title is None:
                raise ValueError('This class is closed.')
            # A dummy challenge keeps the public reply identical for unlisted addresses.
            challenge_id, code = secrets.token_hex(24), f'{secrets.randbelow(1000000):06d}'
            attendance_name = name or (roster['expected_name'] if roster else '') or email
            db.execute('UPDATE email_challenges SET consumed=1 WHERE session_id=? AND browser_token=?', (session_id, browser))
            db.execute('''INSERT INTO email_challenges(id,session_id,browser_token,email,name,code_hash,created_at,expires_at)
                          VALUES (?,?,?,?,?,?,?,?)''', (challenge_id, session_id, browser, email,
                          attendance_name,
                          self.digest(challenge_id + ':' + code), now, now + self.TTL))
        return challenge_id, code if roster is not None else None, title['title']

    def mark_sent(self, challenge_id):
        with self.attendance.connect() as db:
            db.execute('UPDATE email_challenges SET sent=1 WHERE id=?', (challenge_id,))

    def current(self, challenge_id, session_id, browser):
        with self.attendance.connect() as db:
            return db.execute('''SELECT c.*,r.id AS member_id,r.student_id FROM email_challenges c
                JOIN class_sessions s ON s.id=c.session_id
                JOIN enrollments r ON r.course_key=s.course_key AND r.email=c.email AND r.active=1
                WHERE c.id=? AND c.session_id=? AND c.browser_token=? AND c.sent=1 AND c.consumed=0
                AND c.expires_at>? AND c.attempts<?''',
                (challenge_id, session_id, browser, time.time(), self.MAX_ATTEMPTS)).fetchone()

    def verify(self, challenge_id, session_id, browser, code):
        with self.attendance.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('''SELECT c.*,r.id AS member_id,r.student_id FROM email_challenges c
                JOIN class_sessions s ON s.id=c.session_id
                JOIN enrollments r ON r.course_key=s.course_key AND r.email=c.email AND r.active=1
                WHERE c.id=? AND c.session_id=? AND c.browser_token=? AND c.sent=1 AND c.consumed=0
                AND c.expires_at>? AND c.attempts<?''',
                (challenge_id, session_id, browser, time.time(), self.MAX_ATTEMPTS)).fetchone()
            if row is None:
                return False
            matches = re.fullmatch(r'[0-9]{6}', code) and hmac.compare_digest(row['code_hash'], self.digest(challenge_id + ':' + code))
            if not matches:
                db.execute('UPDATE email_challenges SET attempts=attempts+1 WHERE id=?', (challenge_id,))
                return False
            db.execute('UPDATE email_challenges SET verified=1 WHERE id=?', (challenge_id,))
            return True

    def check_in(self, session_code, challenge_id, browser, location):
        with self.attendance.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            lesson = db.execute('SELECT * FROM class_sessions WHERE code=?', (session_code,)).fetchone()
            if lesson is None or not lesson['is_open']:
                return 'closed'
            row = db.execute('''SELECT c.*,r.id AS member_id,r.student_id FROM email_challenges c
                JOIN class_sessions s ON s.id=c.session_id
                JOIN enrollments r ON r.course_key=s.course_key AND r.email=c.email AND r.active=1
                WHERE c.id=? AND c.session_id=? AND c.browser_token=? AND c.sent=1 AND c.verified=1
                AND c.consumed=0 AND c.expires_at>? AND c.attempts<?''',
                (challenge_id, lesson['id'], browser, time.time(), self.MAX_ATTEMPTS)).fetchone()
            if row is None:
                return 'unverified'
            if db.execute('SELECT 1 FROM attendance WHERE session_id=? AND browser_token=?', (lesson['id'], browser)).fetchone():
                return 'browser_used'
            if db.execute('SELECT 1 FROM attendance WHERE session_id=? AND (email=? OR member_id=? OR student_id=?)', (lesson['id'], row['email'], row['member_id'], row['student_id'])).fetchone():
                return 'duplicate'
            identifier = row['student_id']
            timestamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
            db.execute('''INSERT INTO attendance(session_id,student_id,name,checked_in_at,browser_token,
                latitude,longitude,accuracy,email,email_verified_at,member_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
                (lesson['id'], identifier, row['name'], timestamp, browser, *location, row['email'], timestamp, row['member_id']))
            db.execute('UPDATE email_challenges SET consumed=1 WHERE id=?', (challenge_id,))
            return 'recorded'


def register_email_verification(app, attendance, lesson_or_404, lecturer_only):
    verification = EmailVerificationRepository(attendance, app.config['SECRET_KEY'])
    mailer = app.config.get('MAILER') or SMTPMailer(app.config, app.instance_path)
    app.extensions['email_verification'] = verification
    app.extensions['mailer'] = mailer

    def page(lesson, **extra):
        return render_template('page.html', page='verify_email', lesson=lesson, **extra)

    def show(lesson, **extra):
        row = verification.current(session.get('email_challenge', ''), lesson['id'], g.browser_token)
        return page(lesson, challenge=row, awaiting_code=bool(session.get('email_challenge')),
                    verified=bool(row and row['verified']), mail_ready=mailer.available, **extra)

    app.extensions['email_checkin_page'] = show

    @app.post('/join/<code>/request-code')
    def request_email_code(code):
        lesson = lesson_or_404(code.upper())
        if not app.config['EMAIL_VERIFICATION_REQUIRED']:
            abort(404)
        if not lesson['is_open']:
            return redirect(url_for('join', code=lesson['code']))
        if attendance.browser_registered(lesson['id'], g.browser_token):
            return redirect(url_for('join', code=lesson['code']))
        try:
            if not mailer.available:
                raise ValueError('Email delivery is not configured. Ask your lecturer to set up the sender.')
            email = normalize_email(request.form.get('email', ''))
            name = request.form.get('name', '').strip()
            if len(name) > 100 or any(ord(c) < 32 for c in name):
                raise ValueError('Enter your full name (up to 100 characters).')
            challenge_id, code_value, title = verification.issue(lesson['id'], g.browser_token, email, name)
            if code_value is not None:
                mailer.send(email, code_value, title)
                verification.mark_sent(challenge_id)
            session['email_challenge'] = challenge_id
            flash('If this email is on the class list, check your inbox and spam folder for a code. Codes expire after 10 minutes. If nothing arrives, check the address and ask your lecturer to confirm enrollment.', 'success')
        except ValueError as error:
            flash(str(error), 'error')
            return show(lesson)
        return redirect(url_for('join', code=lesson['code'], _anchor='enter-email-code'), code=303)

    @app.post('/join/<code>/verify-email')
    def verify_email(code):
        lesson = lesson_or_404(code.upper())
        if not app.config['EMAIL_VERIFICATION_REQUIRED']:
            abort(404)
        if not lesson['is_open']:
            return redirect(url_for('join', code=lesson['code']))
        if not verification.verify(session.get('email_challenge', ''), lesson['id'], g.browser_token,
                                   request.form.get('verification_code', '').strip()):
            flash('The code is incorrect, expired, or unavailable. You have up to five attempts; request a new code if needed.', 'error')
        else:
            flash('Email confirmed. Share your location below to complete attendance.', 'success')
        return show(lesson)

    @app.after_request
    def protect_verification_pages(response):
        if request.path.startswith('/join/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/lecturer/email-setup')
    @lecturer_only
    def email_setup():
        return render_template('page.html', page='email_setup', mail_ready=mailer.available,
                               roster_count=verification.roster_count())
