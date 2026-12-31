import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from exer2WebAppStud import create_app
from students import report
from test_email_verification import FakeMailer


class DirectoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'classes.db'
        self.config = dict(TESTING=True, SECRET_KEY='test', DATABASE=str(self.path),
                           LECTURER_PASSWORD='local', MAILER=FakeMailer())
        self.app = create_app(self.config)
        self.repo = self.app.extensions['attendance']
        self.verify = self.app.extensions['email_verification']
        self.client = self.app.test_client()
        self.client.get('/lecturer/login')
        with self.client.session_transaction() as s:
            csrf = s['csrf']
        self.assertEqual(self.client.post('/lecturer/login', data=dict(csrf=csrf, password=self.config['LECTURER_PASSWORD'])).status_code,302)
        with self.client.session_transaction() as s:
            s['csrf'] = 'token'
        self.base = '/lecturer/courses'
        self.fields = dict(name='Networks',course_code='N10',semester='Fall',color='sky',description='Intro')
        self.student = dict(name='Dana',student_id='012',email='dana@example.edu')

    def post(self,path,**data):
        return self.client.post(path,data=dict(csrf='token',**data))

    def test_saved_defaults(self):
        code = self.repo.create_session('Source')
        path = f'/lecturer/session/{code}/students'
        self.post(path,action='add',**self.student)
        self.post(path,action='defaults')
        key = self.create().split('/')[-1]
        with self.repo.connect() as db:
            row = db.execute('SELECT * FROM enrollments WHERE course_key=?',(key,)).fetchone()
            self.assertEqual(row['email'],self.student['email'])
        first = self.repo.create_session('One',key)
        self.post(f'/lecturer/session/{first}/students',action='remove',member=row['id'])
        self.repo.create_session('Two',key)
        new = self.repo.create_session('Independent')
        with self.repo.connect() as db:
            self.assertEqual(db.execute('SELECT active FROM enrollments WHERE id=?',(row['id'],)).fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM session_members JOIN class_sessions ON session_id=class_sessions.id WHERE code=?',(new,)).fetchone()[0],1)

    def create(self, source='', **kwargs):
        result = self.post(self.base+'/new'+source,**(self.fields | kwargs))
        self.assertEqual(result.status_code,302)
        return result.location

    def test_attendance_overview(self):
        path = self.create()
        key = path.split('/')[-1]
        url = path+'?tab=attendance'
        self.assertIn(b'No completed sessions', self.client.get(url).data)
        self.post(path+'?tab=students', action='add', **self.student)
        for i, day in enumerate(['01','02','08','09','16']):
            code = self.repo.create_session('Lecture', key, '2026-03-'+day+'T10:00')
            sid = self.repo.find_session(code)['id']
            if i < 3:
                with self.repo.connect() as db:
                    db.execute("""INSERT INTO attendance(session_id,member_id,name,student_id,checked_in_at)
                        SELECT ?,id,name,student_id,'2026-03-01' FROM enrollments WHERE course_key=?""",(sid,key))
            if i < 4:
                self.repo.close(sid)
        html = self.client.get(url).data
        self.assertIn(b'75%', html)
        self.assertIn(b'50%', html)
        self.assertIn(b'No students below 75%', html)
        self.repo.close(sid)
        html = self.client.get(url).data
        self.assertIn(b'Dana', html)
        self.assertIn(b'60%', html)

    def test_directory(self):
        self.assertEqual(self.app.test_client().get(self.base).status_code,302)
        self.assertEqual(self.client.post(self.base+'/new').status_code,400)
        course = self.create()
        self.assertIn(b'already in use',self.post(self.base+'/new',**self.fields).data)
        self.create(semester='Spring',name='Security')
        self.post(course+'/edit',**(self.fields | dict(name='Routing')))
        page = self.client.get(self.base+'?q=rout&term=Fall').data
        self.assertIn(b'Routing',page)
        self.assertNotIn(b'Security',page)
        self.assertIn(b'cover-sky',page)

    def test_dashboard_start_in_existing_course(self):
        course = self.create()
        self.assertIn(b'Networks', self.client.get('/lecturer').data)
        key = course.split('/')[-1]
        self.post('/lecturer',title='A',course=key)
        self.assertEqual(self.repo.sessions()[0]['course_id'],key)
        self.assertIn(b'Networks', self.client.get('/lecturer').data)
        self.assertEqual(self.post('/lecturer',title='B',course='unknown').status_code,400)

    def test_planning_and_archive(self):
        url = self.create()
        key = url.split('/')[-1]
        roster = url+'?tab=students'
        self.post(roster,action='add',**self.student)
        self.post(url,action='new',title='Lab',date='2030-01-01',time='09:00')
        lesson = self.repo.sessions()[0]
        code = lesson['code']
        path = '/lecturer/session/'+code
        with self.repo.connect() as db:
            self.assertIsNone(report(db,lesson)[1])
        self.post(path+'/open')
        self.post(path+'/edit',title='Lab 2',date='2030-01-02',time='11:20')
        self.assertEqual(self.repo.find_session(code)['starts_at'],'2030-01-02T11:20')
        with self.repo.connect() as db:
            self.assertEqual(report(db,lesson)[1],0)
        other = self.repo.create_session('Lecture', key)
        self.post(url,action='archive')
        self.assertFalse(any(s['is_open'] for s in self.repo.sessions()))
        self.post(path+'/open')
        self.post(url,action='new',title='Blocked')
        self.assertEqual(len(self.repo.sessions()),2)
        self.assertNotIn(b'Networks',self.client.get(self.base).data)
        self.assertIn(b'Networks',self.client.get(self.base+'?state=archived').data)
        self.post(url,action='restore')
        self.post(path+'/open')
        self.assertTrue(self.repo.find_session(code)['is_open'])
        self.assertFalse(self.repo.find_session(other)['is_open'])

    def test_move_preserves_history_and_changes_authorization(self):
        url = self.create()
        code = self.repo.create_session('Old')
        old = self.repo.find_session(code)
        path = '/lecturer/session/'+code
        self.post(path+'/students',action='add',**self.student)
        self.post(url+'?tab=students',action='add',name='Bo',email='bo@example.edu',student_id='456')
        def issue(person,browser):
            return self.verify.issue(old['id'],browser,person+'@example.edu',person.title())
        token,pin,_ = issue('dana','one')
        self.verify.mark_sent(token)
        self.assertTrue(self.verify.verify(token,old['id'],'one',pin))
        self.assertEqual(self.verify.check_in(code,token,'one',(32,34,10)),'recorded')
        self.repo.add_feedback(old['id'],'Dana','comment','Hello')
        self.post(path+'/assign',course=url.split('/')[-1])
        with self.repo.connect() as db:
            db.execute("UPDATE email_request_limits SET created_at=created_at-61")
        self.assertIsNone(issue('dana','two')[1])
        self.assertIsNotNone(issue('bo','three')[1])
        self.assertEqual(self.repo.records(old['id'])[0]['student_id'],'012')
        self.assertEqual(self.repo.feedback(old['id'])[0]['message'],'Hello')
        with self.repo.connect() as db:
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
        self.post(url+'?tab=students',action='add',**self.student)
        with self.repo.connect() as db:
            self.assertEqual(report(db,self.repo.find_session(code))[1],50)

    def test_conflicts_rollback(self):
        url=self.create()
        code=self.repo.create_session('Original')
        path='/lecturer/session/'+code
        self.post(path+'/students',action='add',**self.student)
        self.post(url+'?tab=students',action='add',**(self.student | dict(email='other@example.edu')))
        self.post(path+'/assign',course=url.split('/')[-1])
        self.assertIsNone(self.repo.find_session(code)['course_id'])

    def test_shared_group(self):
        a=self.repo.create_session('Intro')
        b=self.repo.create_session('Lab',self.repo.find_session(a)['course_key'])
        self.post('/lecturer/session/'+a+'/students',action='add',**self.student)
        url=self.create('?from_session='+a)
        self.assertEqual(self.repo.find_session(b)['course_id'],url.split('/')[-1])
        self.assertIn(b'Dana',self.client.get(url+'?tab=students').data)

    def test_existing_course_keys_migration_is_repeatable(self):
        path=self.path.with_name('previous.db')
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE class_sessions(id INTEGER PRIMARY KEY,title TEXT,code TEXT UNIQUE,
                    is_open INTEGER,course_key TEXT);
                INSERT INTO class_sessions VALUES(5,'Old','ABC123',0,'original');
                CREATE TABLE attendance(id INTEGER PRIMARY KEY,session_id INTEGER REFERENCES class_sessions(id),
                    name TEXT,student_id TEXT,checked_in_at TEXT);
                INSERT INTO attendance VALUES(9,5,'Test','012','2026-02-01T10:00:00+00:00');
            """)
        for _ in range(2):
            repo=create_app(self.config | dict(DATABASE=str(path))).extensions['attendance']
            self.assertEqual(repo.find_session('ABC123')['course_key'],'original')
            self.assertEqual(repo.records(5)[0]['id'],9)
        with closing(sqlite3.connect(path.with_suffix('.before-directory.sqlite3'))) as db:
            self.assertEqual(len(db.execute('PRAGMA table_info(class_sessions)').fetchall()),5)
            self.assertEqual(db.execute('SELECT session_id FROM attendance').fetchone()[0],5)
