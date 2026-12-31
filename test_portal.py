import unittest
import tempfile
from pathlib import Path
from datetime import datetime,timedelta
from student_portal import ZONE, NAV
from exer2WebAppStud import create_app
from test_email_verification import FakeMailer
from students import save


class PortalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.mail = FakeMailer()
        self.app = create_app(dict(TESTING=True, SECRET_KEY='temp', LECTURER_PASSWORD='teacher',
                                   MAILER=self.mail, DATABASE=str(Path(temp.name)/'test.db')))
        self.repo = self.app.extensions['attendance']
        self.client = self.app.test_client()
        self.email = 'student@example.test'
        now = datetime.now(ZONE)
        self.due = (now+timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
        self.code = self.repo.create_session('First lecture',starts_at=now.strftime('%Y-%m-%dT%H:%M'))
        self.lesson = self.repo.find_session(self.code)
        with self.repo.connect() as db:
            save(db,self.lesson['course_key'],('Student Example','123',self.email))

    def post(self, path, **fields):
        self.client.get('/student/login')
        with self.client.session_transaction() as cookie:
            fields['csrf'] = cookie['csrf']
        return self.client.post(path,data=fields)

    def login(self):
        self.post('/student/login',email=self.email)
        self.assertEqual(self.post('/student/login',pin=self.mail.messages[-1][1]).status_code,302)

    def test_default_only_login_without_sessions(self):
        with self.repo.connect() as db:
            db.execute('INSERT INTO default_roster VALUES(?,?,?)',('Roster Name','123',self.email))
        self.repo.delete_session(self.lesson['id'])
        self.login()
        self.assertEqual(len(self.mail.messages),1)
        for tab,_,_ in NAV:
            self.assertEqual(self.client.get('/student/'+tab).status_code,200)
        home = self.client.get('/student').data
        self.assertIn(b'Roster Name',home)
        self.assertIn(b'No courses yet',home)
        self.repo.create_session('New course')
        self.assertIn(b'New course',self.client.get('/student').data)

    def test_default_only_does_not_grant_course_access(self):
        with self.repo.connect() as db:
            db.execute('INSERT INTO default_roster VALUES(?,?,?)',('Roster Name','123',self.email))
            db.execute('UPDATE enrollments SET active=0')
        self.login()
        self.assertNotIn(b'First lecture',self.client.get('/student/courses').data)
        self.post('/join/'+self.code+'/request-code',email=self.email)
        self.assertEqual(len(self.mail.messages),1)
        with self.repo.connect() as db:
            db.execute('DELETE FROM default_roster')
        self.assertEqual(self.client.get('/student').status_code,302)

    def test_login_and_access_revocation(self):
        self.assertEqual(self.client.get('/student').status_code,302)
        self.post('/student/login',email='unlisted@example.test')
        self.assertFalse(self.mail.messages)
        self.client = self.app.test_client()
        self.login()
        for tab,_,_ in NAV:
            response = self.client.get('/student/'+tab)
            self.assertEqual(response.status_code,200)
            self.assertTrue(response.cache_control.no_store)
        self.post('/student/logout')
        self.assertEqual(self.client.get('/student').status_code,302)
        self.post('/student/login',pin=self.mail.messages[-1][1])
        self.assertEqual(self.client.get('/student').status_code,302)

    def test_course_scope_and_live_data(self):
        self.post('/lecturer/login',password='teacher')
        self.post('/lecturer/session/'+self.code+'/announce',body='Room changed')
        self.post('/teaching/'+self.code+'/assignments',title='Design brief',rubric='Check work',due_at=self.due)
        self.client = self.app.test_client()
        teaching = self.app.extensions['teaching']
        foreign = self.repo.find_session(self.repo.create_session('Private class'))
        teaching.add_assignment(foreign['id'],'Other homework','Private')
        for shared in [True,False]:
            tid=teaching.add_task(self.lesson['id'],'teacher','summary','Notes '+str(shared),'private prompt')
            teaching.save_result(tid,'Summary','test',shared)
        self.login()
        home = self.client.get('/student').get_data(as_text=True)
        for text in ['Room changed','Design brief','Notes True','1 scheduled today','Student Example','0 of 1']:
            self.assertIn(text,home)
        for text in ['Other homework','Notes False','private prompt','Private class']:
            self.assertNotIn(text,home)
        self.assertIn(datetime.fromisoformat(self.due).strftime('%d %b %Y, %H:%M'),self.client.get('/student/calendar').get_data(as_text=True))
        with self.repo.connect() as db:
            db.execute('UPDATE enrollments SET active=0')
        self.assertEqual(self.client.get('/student').status_code,302)

    def test_verified_check_in_opens_dashboard(self):
        path='/join/'+self.code
        self.post(path+'/request-code',email=self.email)
        self.post(path+'/verify-email',verification_code=self.mail.messages[-1][1])
        self.post(path,latitude='32',longitude='34',accuracy='10')
        self.assertIn(b'1 of 1',self.client.get('/student').data)
        self.assertEqual(self.app.test_client().get('/student').status_code,302)
