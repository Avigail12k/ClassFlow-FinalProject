"""Password setup and bounded login attempts for the shared lecturer account."""
import getpass
import hashlib
import hmac
import json
import os
import secrets
import tempfile
import time
from pathlib import Path

from flask import request, session
from werkzeug.security import check_password_hash, generate_password_hash


def credentials(instance):
    path = instance / 'credentials.json'
    saved = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    secret = saved.get('secret') or secrets.token_hex(32)
    local_hash = saved.get('password_hash')
    if saved.get('password'):
        local_hash = generate_password_hash(saved['password'])
    override = os.environ.get('LECTURER_PASSWORD')
    if not override and not local_hash:
        if os.environ.get('RENDER') or not os.isatty(0):
            raise RuntimeError('Set LECTURER_PASSWORD before starting the service.')
        password = getpass.getpass('Choose a local lecturer password (12+ characters): ')
        if len(password) < 12 or password != getpass.getpass('Repeat password: '):
            raise ValueError('Passwords must match and have at least 12 characters.')
        local_hash = generate_password_hash(password)
    updated = dict(secret=secret, password_hash=local_hash)
    if saved != updated:
        with tempfile.NamedTemporaryFile(mode='w', dir=instance, delete=False) as tmp:
            json.dump(updated, tmp)
        Path(tmp.name).replace(path)
    return secret, generate_password_hash(override) if override else local_hash


def configure_login(app, repo, password_hash):
    # A new process invalidates prior lecturer logins without clearing student cookies.
    epoch = secrets.token_hex(16)
    with repo.connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS login_attempts(
            id INTEGER PRIMARY KEY, source TEXT NOT NULL, attempted INTEGER NOT NULL)""")

    @app.before_request
    def expire_login():
        if session.get('lecturer') and (session.get('login_epoch') != epoch or
                time.time() - session.get('login_time', 0) >= app.config['LECTURER_SESSION_SECONDS']):
            session.clear()

    @app.after_request
    def protect_private_pages(response):
        if request.path.startswith(('/lecturer', '/teaching/', '/join/')) or (session.get('lecturer') and request.endpoint != 'static'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    def authenticate(password):
        source = hmac.new(app.secret_key.encode(), (request.remote_addr or '').encode(),
                          hashlib.sha256).hexdigest()
        now = int(time.time())
        with repo.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM login_attempts WHERE attempted<=?', (now-60,))
            attempts = db.execute('SELECT count(*) FROM login_attempts WHERE source=?',
                                  (source,)).fetchone()[0]
            if attempts >= 8:
                return 'limited'
            db.execute('INSERT INTO login_attempts(source,attempted) VALUES(?,?)',(source,now))
        if not check_password_hash(password_hash, password):
            return 'invalid'
        with repo.connect() as db:
            db.execute('DELETE FROM login_attempts WHERE source=?',(source,))
        session.clear()
        session.update(lecturer=True, csrf=secrets.token_hex(32), login_epoch=epoch, login_time=now)
        return 'ok'

    return authenticate
