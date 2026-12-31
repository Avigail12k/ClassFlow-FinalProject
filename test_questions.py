import tempfile
import unittest
from pathlib import Path
from exer2WebAppStud import create_app


class QuestionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = create_app(dict(TESTING=True,SECRET_KEY='test',LECTURER_PASSWORD='test',
            EMAIL_VERIFICATION_REQUIRED=False,DATABASE=str(Path(folder.name)/'test.db')))
        self.repo = self.app.extensions['attendance']
        self.code = self.repo.create_session('Lecture')
        self.join = '/join/'+self.code
        self.board = self.join+'/questions'
        self.detail = '/lecturer/session/'+self.code
        self.manage = self.detail+'/questions'
        self.student,self.peer,self.teacher,self.other = [self.app.test_client() for _ in range(4)]
        self.post(self.teacher,'/lecturer/login',password='test')
        for client,name in ((self.student,'Private Author'),(self.peer,'Named Peer')):
            self.post(client,self.join,name=name,student_id=name.split()[0],latitude='32',longitude='34',accuracy='10')

    def post(self,client,url,**data):
        client.get('/')
        with client.session_transaction() as s:
            data['csrf'] = s['csrf']
        return client.post(url,data=data)

    def ask(self):
        self.assertEqual(self.post(self.student,self.board,action='ask',body='First question').status_code,303)

    def test_privacy_permissions_and_order(self):
        self.ask()
        self.post(self.peer,self.board,action='ask',identity='named',body='Second question')
        self.assertEqual(self.other.get(self.board+'?feed=1').status_code,403)
        self.assertEqual(self.student.get(self.manage).status_code,302)
        self.assertEqual(self.student.post(self.board,data={'action':'ask'}).status_code,400)
        self.assertEqual(self.post(self.peer,self.board,action='reply',question=1,body='No').status_code,403)
        for _ in range(2):
            self.post(self.peer,self.board,action='vote',question=1)
        for client,url in [(self.teacher,self.manage),(self.peer,self.board)]:
            html=client.get(url+'?feed=1').data
            self.assertIn(b'Anonymous',html)
            self.assertNotIn(b'Private Author',html)
            self.assertIn(b'Named Peer',html)
            self.assertLess(html.index(b'First question'),html.index(b'Second question'))
            newest=client.get(url+'?sort=newest').data
            self.assertLess(newest.index(b'Second question'),newest.index(b'First question'))
        with self.repo.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM question_votes').fetchone()[0],1)
            self.assertIsNone(db.execute('SELECT display_name FROM lecture_questions WHERE id=1').fetchone()[0])
        self.post(self.peer,self.board,action='unvote',question=1)
        self.assertIn(b'0 upvotes',self.teacher.get(self.manage).data)

    def test_moderation_closure_and_deletion(self):
        self.ask()
        other=self.repo.create_session('Other')
        self.assertEqual(self.post(self.teacher,'/lecturer/session/'+other+'/questions',action='archive',question=1).status_code,404)
        for action in ('highlight','answer'):
            self.post(self.teacher,self.manage,question=1,action=action)
        html=self.peer.get(self.board).data
        self.assertIn(b'Important',html)
        self.assertIn(b'Answered',html)
        self.post(self.teacher,self.manage,question=1,action='archive')
        self.assertNotIn(b'First question',self.peer.get(self.board+'?archive=1').data)
        self.assertIn(b'First question',self.teacher.get(self.manage+'?archive=1').data)
        self.assertEqual(self.post(self.student,self.board,question=1,action='vote').status_code,404)
        self.post(self.teacher,self.manage,question=1,action='restore')
        self.post(self.peer,self.board,question=1,action='vote')
        lesson=self.repo.find_session(self.code)
        self.repo.close(lesson['id'])
        for action in ('ask','vote'):
            self.assertEqual(self.post(self.student,self.board,question=1,action=action,body='late').status_code,409)
        self.post(self.teacher,self.manage,question=1,action='reply',body='After class')
        self.assertIn(b'After class',self.student.get(self.board).data)
        self.repo.delete_session(lesson['id'])
        with self.repo.connect() as db:
            for table in ('lecture_questions','question_votes'):
                self.assertFalse(db.execute('SELECT * FROM '+table).fetchall())
