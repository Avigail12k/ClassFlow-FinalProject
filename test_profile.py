"""Profile permissions, server validation, persistence and privacy."""
from pathlib import Path
import tempfile
import unittest

from exer2WebAppStud import create_app


class LecturerProfileTests(unittest.TestCase):
    def test_throttle_and_expiration(self):
        for _ in range(8):
            self.assertEqual(self.post('/lecturer/login',password='invalid').status_code,200)
        blocked = self.post('/lecturer/login',password='demo')
        self.assertEqual(blocked.status_code,429)
        self.assertEqual(blocked.headers['Retry-After'],'60')
        with self.client.application.extensions['attendance'].connect() as db:
            db.execute('UPDATE login_attempts SET attempted=attempted-61')
        self.post('/lecturer/login',password='demo')
        self.assertEqual(self.client.get('/lecturer/account').status_code,200)
        with self.client.session_transaction() as cookie:
            cookie['login_time'] -= 28801
        self.assertEqual(self.client.get('/lecturer/account').status_code,302)

    def test_local_password_migration(self):
        import json
        from unittest.mock import patch
        from werkzeug.security import check_password_hash
        from lecturer_auth import credentials
        folder = Path(self.config['DATABASE']).parent
        path = folder / 'credentials.json'
        path.write_text(json.dumps(dict(secret='existing',password='fixture')),encoding='utf8')
        with patch.dict('os.environ',LECTURER_PASSWORD=''):
            secret, digest = credentials(folder)
            self.assertEqual(secret,'existing')
            self.assertTrue(check_password_hash(digest,'fixture'))
            self.assertNotIn('fixture',path.read_text())
            self.assertEqual(credentials(folder),(secret,digest))
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = dict(TESTING=True, SECRET_KEY='test', LECTURER_PASSWORD='demo',
                           DATABASE=str(Path(directory.name) / 'settings.db'))
        self.client = create_app(self.config).test_client()
        self.client.get('/lecturer/login')

    def post(self, path='/lecturer/account', **fields):
        with self.client.session_transaction() as cookie:
            fields['csrf'] = cookie['csrf']
        return self.client.post(path, data=fields, follow_redirects=True)

    def test_authentication_and_csrf(self):
        self.assertEqual(self.client.get('/lecturer/account').status_code, 302)
        self.assertIn(b'Enter your lecturer password', self.post('/lecturer/login', password='').data)
        self.assertIn(b'Incorrect lecturer password', self.post('/lecturer/login', password='no').data)
        self.post('/lecturer/login', password='demo')
        self.assertEqual(self.client.post('/lecturer/account', data={'name':'new'}).status_code, 400)

    def test_invalid_settings_not_saved(self):
        self.post('/lecturer/login', password='demo')
        page = self.post(name='  ', email='bad', department='x'*91)
        for text in [b'Enter a display name', b'valid email', b'90 characters']:
            self.assertIn(text, page.data)
        self.assertNotIn(b'value="bad"', self.client.get('/lecturer/account').data)

    def test_persistence_and_student_privacy(self):
        self.post('/lecturer/login', password='demo')
        page = self.post(name='Dana Lee', email='Dana@Example.edu', department='Mathematics')
        self.assertIn(b'profile has been saved', page.data)
        self.assertIn(b'dana@example.edu', page.data)
        self.client = create_app(self.config).test_client()
        for path in ['/', '/lecturer/login']:
            self.assertNotIn(b'Dana Lee', self.client.get(path).data)
        self.assertIn(b'Dana Lee', self.post('/lecturer/login', password='demo').data)
        self.assertIn(b'Mathematics', self.client.get('/lecturer/account').data)
        self.post('/lecturer/logout')
        self.assertEqual(self.client.get('/lecturer/account').status_code, 302)
