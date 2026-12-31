import io
import sqlite3
import tempfile
import unittest
from pathlib import Path

from exer2WebAppStud import create_app
from students import report
from test_email_verification import FakeMailer


class CourseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = dict(TESTING=True, SECRET_KEY='local', LECTURER_PASSWORD='test',
                           DATABASE=str(Path(folder.name)/'test.db'), MAILER=FakeMailer())
        self.app = create_app(self.config)
        self.repo = self.app.extensions['attendance']
        self.verify = self.app.extensions['email_verification']
        self.a, self.b = [self.repo.create_session('Networks') for _ in range(2)]
        self.person = dict(name='Dana Levy', student_id='0012', email='Dana@example.edu')
        self.client = self.app.test_client()
        self.client.get('/lecturer/login')
        with self.client.session_transaction() as s:
            csrf = s['csrf']
        self.assertEqual(self.client.post('/lecturer/login', data=dict(csrf=csrf, password='test')).status_code,302)
        with self.client.session_transaction() as s:
            s['csrf'] = 'test'

    def url(self, code):
        return '/lecturer/session/' + code + '/students'

    def post(self, code, action='add', **data):
        return self.client.post(self.url(code), data=dict(action=action, csrf='test', **data),
                                follow_redirects=True)

    def stats(self, code):
        lesson = self.repo.find_session(code)
        with self.repo.connect() as db:
            return report(db, lesson)

    def test_isolation_and_multiple_courses(self):
        self.post(self.a, **self.person)
        other = self.repo.find_session(self.b)
        _, code, _ = self.verify.issue(other['id'], 'other', 'dana@example.edu', 'Dana Levy')
        self.assertIsNone(code)
        self.post(self.b, **self.person)
        first = self.stats(self.a)[0][0]['id']
        self.assertEqual(self.post(self.b,'remove',member=first).status_code,404)
        self.post(self.a,'remove',member=first)
        self.assertFalse(self.stats(self.a)[0])
        self.assertEqual(len(self.stats(self.b)[0]),1)

    def test_default_edits_persist_across_sessions_and_restart(self):
        self.post(self.a, **self.person)
        self.post(self.a, 'defaults')
        key = self.repo.find_session(self.a)['course_key']
        member = self.stats(self.a)[0][0]['id']
        self.post(self.a, 'edit', member=member, name='Edited', student_id='02', email='edit@example.edu')
        repo = create_app(self.config).extensions['attendance']
        repo.create_session('Next',key)
        self.assertEqual([p['email'] for p in self.stats(self.a)[0]], ['edit@example.edu'])
        self.post(self.a, 'remove', member=member)
        repo.create_session('Another',key)
        self.assertFalse(self.stats(self.a)[0])
        independent = repo.create_session('Other')
        self.assertEqual(self.stats(independent)[0][0]['email'], 'dana@example.edu')

    def test_release_only_last_standalone_roster(self):
        self.post(self.a, **self.person)
        first = self.repo.find_session(self.a)
        other = self.repo.create_session('Next',first['course_key'])
        self.repo.delete_session(first['id'])
        self.assertEqual(self.verify.roster_count(),1)
        self.assertEqual(len(self.stats(other)[0]),1)
        self.repo.delete_session(self.repo.find_session(other)['id'])
        with self.repo.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM enrollments').fetchone()[0],0)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
        self.assertEqual(self.verify.roster_count(),0)

    def test_duplicates_and_atomic_csv(self):
        self.post(self.a, **self.person)
        for change in [dict(email='new@example.edu'),dict(student_id='99',email='dana@example.edu')]:
            self.assertIn(b'already belongs',self.post(self.a, **(self.person | change)).data)
        data = b'name,student_id,email\nA,04,a@uni.edu\nB,04,b@uni.edu'
        self.assertIn(b'Row 3',self.post(self.a,'import',file=(io.BytesIO(data),'test.csv')).data)
        self.assertEqual(len(self.stats(self.a)[0]),1)
        self.post(self.a,'import',file=(io.BytesIO(data.replace(b'B,04',b'B,05')),'test.csv'))
        self.assertEqual(len(self.stats(self.a)[0]),3)

    def authorized(self):
        self.post(self.a, **self.person)
        lesson = self.repo.find_session(self.a)
        token,pin,_ = self.verify.issue(lesson['id'],'browser','dana@example.edu','Dana Levy')
        self.assertIsNotNone(pin)
        self.verify.mark_sent(token)
        self.assertTrue(self.verify.verify(token,lesson['id'],'browser',pin))
        return token

    def test_removed_student_cannot_reuse_code(self):
        token = self.authorized()
        self.post(self.a,'remove',member=self.stats(self.a)[0][0]['id'])
        self.post(self.a, **self.person)
        self.assertEqual(self.verify.check_in(self.a,token,'browser',(32,34,10)),'unverified')

    def test_history_stats_and_edits(self):
        token = self.authorized()
        self.assertEqual(self.verify.check_in(self.a,token,'browser',(32,34,10)),'recorded')
        self.assertEqual(self.repo.records(self.repo.find_session(self.a)['id'])[0]['student_id'],'0012')
        self.post(self.a,'start',title='Week two')
        people,rate = self.stats(self.a)
        self.assertEqual(rate,50)
        self.assertEqual(people[0]['rate'],50)
        self.post(self.a,'edit',member=people[0]['id'],**(self.person | dict(student_id='0099',name='New name')))
        self.assertIn(b'New name',self.client.get(self.url(self.a)).data)
        self.assertEqual(self.stats(self.a)[0][0]['present'],1)
        self.assertEqual(self.stats(self.b),([],None))

    def test_lecturer_and_csrf_required(self):
        self.assertEqual(self.app.test_client().get(self.url(self.a)).status_code,302)
        self.assertEqual(self.client.post(self.url(self.a),data=self.person).status_code,400)

    def test_migrate_and_reopen_legacy(self):
        old = str(Path(self.config['DATABASE']).with_name('legacy.db'))
        db = sqlite3.connect(old)
        db.executescript("""
            CREATE TABLE class_sessions(id INTEGER PRIMARY KEY,title TEXT,code TEXT UNIQUE,is_open INTEGER);
            CREATE TABLE attendance(id INTEGER PRIMARY KEY,session_id INTEGER,student_id TEXT,name TEXT,checked_in_at TEXT);
            INSERT INTO class_sessions VALUES(1,'Networks','ABC123',0),(2,'Networks','XYZ789',1);
            INSERT INTO attendance VALUES(1,1,'0012','Dana','2026-11-30T10:00:00+00:00');
            CREATE TABLE student_roster(email TEXT PRIMARY KEY,expected_name TEXT,active INTEGER);
            INSERT INTO student_roster VALUES('dana@example.edu','Dana Levy',1);
        """)
        db.close()
        cfg = self.config | dict(DATABASE=old)
        app = create_app(cfg)
        backup = Path(old).with_suffix('.before-courses.sqlite3')
        self.assertTrue(backup.is_file())
        with sqlite3.connect(backup) as original:
            self.assertEqual(original.execute("SELECT name FROM attendance").fetchone()[0], 'Dana')
        original.close()
        self.client = app.test_client()
        self.client.get('/lecturer/login')
        with self.client.session_transaction() as s:
            csrf = s['csrf']
        self.assertEqual(self.client.post('/lecturer/login', data=dict(csrf=csrf, password='test')).status_code,302)
        with self.client.session_transaction() as s:
            s['csrf'] = 'test'
        self.assertIsNone(app.extensions['email_verification'].issue(2,'phone','dana@example.edu','Dana Levy')[1])
        self.post('ABC123', **self.person)
        self.repo = create_app(cfg).extensions['attendance']
        self.assertEqual(self.stats('ABC123')[1],100)
        self.assertEqual(self.stats('XYZ789'),([],None))
        self.assertEqual(self.repo.records(1)[0]['name'],'Dana')
        with self.repo.connect() as db:
            self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())
