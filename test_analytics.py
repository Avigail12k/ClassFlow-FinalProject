import unittest
import courses
import test_courses
from attendance_analytics import build,filters


def seed(repo):
    with repo.connect() as db:
        db.executemany("INSERT INTO courses(id,name,course_code,semester) VALUES(?,?,?,?)",
                       [('a','Algorithms','A','Fall'),('b','Biology','B','Spring')])
        db.execute("""INSERT INTO enrollments(course_key,name,student_id,email)
                      VALUES('a','=Dana','001','d@example.edu')""")
    for i in range(1,6):
        if i==3:
            with repo.connect() as db:
                db.execute("""INSERT INTO enrollments(course_key,name,student_id,email)
                            VALUES('a','נועה','002','n@example.edu')""")
        code = repo.create_session('Lecture '+str(i),'a',f'2026-0{i}-03T10:00')
        sid = repo.find_session(code)['id']
        with repo.connect() as db:
            db.execute("""INSERT INTO attendance(session_id,member_id,name,student_id,checked_in_at)
                SELECT ?,id,name,student_id,? FROM enrollments WHERE course_key='a'
                AND (student_id='002' OR ?<=2)""",(sid,f'2026-0{i}-03T07:00:00+00:00',i))
        repo.close(sid)
    repo.create_session('Open','a')
    repo.create_session('Planned','a',opened=False)


class AnalyticsTests(unittest.TestCase):
    setUp = test_courses.DirectoryTests.setUp
    endpoint = '/lecturer/analytics'

    def report(self,**args):
        with self.repo.connect() as db:
            courses = {r['id']:dict(r) for r in db.execute('SELECT * FROM courses')}
            from werkzeug.datastructures import MultiDict
            return build(db,courses,filters(MultiDict(args),courses))

    def test_empty_and_authorization(self):
        self.assertIn(b'No courses yet',self.client.get(self.endpoint).data)
        for suffix in ('','?download=csv','?student=1&download=pdf'):
            self.assertEqual(self.app.test_client().get(self.endpoint+suffix).status_code,302)
        self.assertEqual(self.client.post(self.endpoint+'?course=a').status_code,400)

    def test_membership_and_comparison(self):
        seed(self.repo)
        r = self.report()
        self.assertEqual(r['stats']['rate'],62.5)
        self.assertEqual(r['stats']['completed'],5)
        self.assertEqual(r['comparison'][0]['rate'],62.5)
        self.assertIsNone(r['comparison'][1]['rate'])
        self.assertEqual(len(r['charts']['Monthly']),5)
        self.assertEqual(self.report(q='002')['stats']['total'],3)
        p = self.report(miss='3')['rows'][0]
        self.assertTrue(p['repeated'] and p['declining'])
        self.assertEqual(p['streak'],3)
        self.assertEqual(p['last']['title'],'Lecture 2')
        with self.repo.connect() as db:
            db.execute("UPDATE enrollments SET active=0 WHERE student_id='001'")
        self.assertEqual(self.report()['stats']['rate'],62.5)
        self.assertEqual(self.report()['stats']['below'],0)
        self.assertEqual(self.report()['stats']['enrolled'],1)
        self.assertFalse(self.report(status='low')['rows'])

    def test_identity_and_migration(self):
        seed(self.repo)
        mid = self.report(q='001')['rows'][0]['id']
        with self.repo.connect() as db:
            db.execute("""INSERT INTO enrollments(course_key,name,student_id,email)
                          VALUES('b','Different student','001','different@example.edu')""")
        self.assertEqual(len(self.report(student=str(mid))['rows']),1)
        with self.repo.connect() as db:
            db.execute("UPDATE enrollments SET email='d@example.edu' WHERE course_key='b'")
        with self.repo.connect() as db:
            courses.migrate(db)
        self.assertEqual(len(self.report(student=str(mid))['rows']),2)
        self.assertEqual(self.report()['stats']['total'],8)
        self.assertEqual(self.report()['stats']['enrolled'],2)

    def test_filters_and_settings(self):
        seed(self.repo)
        self.assertEqual(self.report(start='2026-03-03',end='2026-04-03')['stats']['total'],4)
        self.assertEqual(self.report(status='low',high='40')['stats']['rate'],40)
        self.assertEqual(self.report(semester='Spring')['stats']['total'],0)
        for query in ('start=bad','start=2026-02-30','high=101','low=70&high=20','course=invalid',
                      'status=unknown','miss=-1','student=900','semester=no','q=1&q=2'):
            self.assertEqual(self.client.get(self.endpoint+'?'+query).status_code,400)
        url = self.endpoint+'?course=a'
        self.assertEqual(self.client.post(url,data=dict(csrf='token',minimum=40,warning=5,streak=4)).status_code,302)
        with self.repo.connect() as db:
            courses.migrate(db)
        p = self.report(status='near')['rows'][0]
        self.assertFalse(p['repeated'])
        self.assertEqual(self.report()['comparison'][1]['minimum'],75)
        self.assertIn(b'Minimum 40%',self.client.get(url).data)

    def test_reports(self):
        seed(self.repo)
        data = self.client.get(self.endpoint+'?download=csv&status=low').data.decode('utf-8-sig')
        self.assertIn("'001",data)
        self.assertIn("'=Dana",data)
        self.assertNotIn("002",data)
        mid = self.report(q='001')['rows'][0]['id']
        url = self.endpoint+'?student='+str(mid)
        self.assertIn(b'Lecture 5',self.client.get(url).data)
        self.assertIn(b'2026-05-03',self.client.get(url+'&download=csv').data)
        for page in (url+'&download=pdf', self.endpoint+'?download=pdf'):
            pdf = self.client.get(page)
            self.assertTrue(pdf.data.startswith(b'%PDF'))
            self.assertIn('no-store',pdf.headers['Cache-Control'])
