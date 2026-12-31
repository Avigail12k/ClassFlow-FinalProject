"""Read-only attendance reports over closed course sessions."""
from collections import defaultdict
from datetime import date, timedelta
from itertools import takewhile

from flask import abort, flash, redirect, render_template, request, url_for

LABELS = {'ok': 'Meets requirement', 'near': 'Near minimum', 'low': 'Below minimum',
          'none': 'No data'}
FIELDS = {'course','semester','student','q','start','end','status','low','high','miss','download'}


def number(value, low, high):
    if not value.isascii() or not value.isdecimal() or len(value)>10 or not low<=int(value)<=high:
        raise ValueError
    return int(value)


def filters(args, courses):
    if set(args)-FIELDS or any(len(args.getlist(k))!=1 for k in args):
        raise ValueError
    f = {k:args.get(k,'').strip() for k in FIELDS}
    if (f['course'] and f['course'] not in courses or
        f['semester'] and f['semester'] not in {c['semester'] for c in courses.values()} or
        f['status'] and f['status'] not in LABELS or len(f['q'])>100 or
        f['download'] not in ('','csv','pdf')):
        raise ValueError
    for k in ('start','end'):
        if f[k] and date.fromisoformat(f[k]).isoformat()!=f[k]:
            raise ValueError
    if f['end'] and f['start']>f['end']:
        raise ValueError
    for k,limit in [('low',100),('high',100),('miss',99999),('student',2147483647)]:
        if f[k]:
            f[k] = number(f[k], 1 if k=='student' else 0, limit)
    if f['high']!='' and f['low']!='' and f['low']>f['high']:
        raise ValueError
    return f


def percentage(hits, total):
    return 100*hits/total if total else None


def display(rate):
    return '—' if rate is None else f'{round(rate,1):g}%'


def summarize(person, course):
    history = person['history']
    total = len(history)
    hits = sum(bool(h['checked']) for h in history)
    rate = percentage(hits,total)
    streak = sum(1 for _ in takewhile(lambda h:not h['checked'], reversed(history)))
    status = ('none' if rate is None else 'low' if rate<course['minimum'] else
              'near' if rate<course['minimum']+course['warning'] and rate<100 else 'ok')
    half = total//2
    declining = half>=2 and (sum(bool(h['checked']) for h in history[-half:]) <
                             sum(bool(h['checked']) for h in history[:half]))
    last = next((h for h in reversed(history) if h['checked']),None)
    person.update(rate=rate, total=total, hits=hits, absent=total-hits, streak=streak,
                  repeated=streak>=course['streak'], declining=declining, status=status,
                  last=last, course=course, attention=bool(person['active'] and
                  (declining or streak>=course['streak'] or status in ('low','near'))))


def matches(p,f):
    return ((not f['status'] or p['status']==f['status']) and
            (f['low']=='' or p['rate'] is not None and p['rate']>=f['low']) and
            (f['high']=='' or p['rate'] is not None and p['rate']<=f['high']) and
            p['streak'] >= (f['miss'] or 0))


def totals(people, lectures):
    active = [p for p in people if p['active']]
    def count(group):
        return len({p['identity'] for p in group})
    hits = sum(p['hits'] for p in people)
    total = sum(p['total'] for p in people)
    return dict(enrolled=count(active), completed=len(lectures), hits=hits, total=total,
                absent=total-hits, rate=percentage(hits,total),
                below=count(p for p in active if p['status']=='low'),
                repeated=count(p for p in active if p['repeated']))


def series(lectures, mode):
    buckets = {}
    for s in lectures:
        label = s['day']
        if mode=='Semester':
            key = s['id']
            label = (label or 'Undated')+' · '+s['title']
        elif not label:
            continue
        elif mode=='Monthly':
            key = label = label[:7]
        else:
            d = date.fromisoformat(label)
            key = label = (d-timedelta(days=(d.weekday()+1)%7)).isoformat()
        point = buckets.setdefault(key,dict(label=label,hits=0,total=0,required=0))
        point['hits'] += s['hits']
        point['total'] += s['total']
        point['required'] += s['minimum']*s['total']
    for b in buckets.values():
        b.update(rate=percentage(b['hits'],b['total']), absent=b['total']-b['hits'],
                 target=b['required']/b['total'] if b['total'] else None)
    return list(buckets.values())


def build(db, courses, f):
    selected = {k:c for k,c in courses.items() if (not f['course'] or k==f['course'])
                and (not f['semester'] or c['semester']==f['semester'])}
    people = {}
    for row in db.execute('SELECT * FROM enrollments ORDER BY name COLLATE NOCASE'):
        if row['course_key'] in courses:
            identity = (row['student_id'].casefold(),row['email'].casefold())
            people[row['id']] = dict(row,identity=identity,history=[])
    student = people.get(f['student'])
    if f['student'] and not student:
        raise ValueError
    lectures = {}
    for row in db.execute("""SELECT id,title,course_id,substr(coalesce(starts_at,first_open_date),1,10) day
            FROM class_sessions WHERE started=1 AND is_open=0 AND course_id IS NOT NULL
            ORDER BY day,starts_at,id"""):
        day = row['day']
        if row['course_id'] not in selected or (f['start'] or f['end']) and (
                not day or day<f['start'] or f['end'] and day>f['end']):
            continue
        lectures[row['id']] = dict(row,hits=0,total=0,minimum=selected[row['course_id']]['minimum'])
    for mid,sid,stamp in db.execute("""SELECT m.member_id,m.session_id,a.checked_in_at
            FROM session_members m JOIN class_sessions s ON s.id=m.session_id
            LEFT JOIN attendance a ON a.session_id=m.session_id AND a.member_id=m.member_id
            WHERE s.course_id IS NOT NULL AND s.started=1 AND s.is_open=0
            ORDER BY substr(coalesce(s.starts_at,s.first_open_date),1,10),s.starts_at,s.id"""):
        if sid in lectures and mid in people and people[mid]['course_key']==lectures[sid]['course_id']:
            people[mid]['history'].append(dict(lectures[sid],checked=stamp))
    grouped = defaultdict(list)
    for p in people.values():
        key = p['course_key']
        if key not in selected or student and student['identity']!=p['identity']:
            continue
        if not p['active'] and (f['status'] or not p['history'] and not student):
            continue
        if f['q'].casefold() not in (p['name']+' '+p['student_id']).casefold():
            continue
        summarize(p,selected[key])
        if matches(p,f):
            grouped[key].append(p)
            for h in p['history']:
                lectures[h['id']]['total'] += 1
                lectures[h['id']]['hits'] += bool(h['checked'])
    restricted = any(f[k]!='' for k in ('student','q','status','low','high','miss'))
    sessions = [s for s in lectures.values() if s['total'] or not restricted]
    comparison = []
    for key,c in selected.items():
        if grouped[key] or not restricted:
            comparison.append(dict(c,**totals(grouped[key],[s for s in sessions if s['course_id']==key])))
    rows = [p for group in grouped.values() for p in group]
    charts = {k:series(sessions,k) for k in ('Weekly','Monthly','Semester')}
    weeks = [b for b in charts['Weekly'] if b['rate'] is not None]
    delta = weeks[-1]['rate']-weeks[-2]['rate'] if len(weeks)>1 else None
    return dict(rows=rows,comparison=comparison,charts=charts,stats=totals(rows,sessions),
                delta=delta,student=student,undated=sum(not s['day'] for s in sessions))


def register(app,repo,lecturer_only):
    @app.route('/lecturer/analytics',methods=['GET','POST'])
    @lecturer_only
    def analytics():
        with repo.connect() as db:
            db.execute('BEGIN IMMEDIATE' if request.method=='POST' else 'BEGIN')
            courses = {r['id']:dict(r) for r in db.execute('SELECT * FROM courses ORDER BY name,semester')}
            try:
                f = filters(request.args,courses)
                if request.method=='POST':
                    if not f['course'] or f['download']:
                        raise ValueError
                    values = [number(request.form.get(k,''),lo,hi) for k,lo,hi in
                              [('minimum',0,100),('warning',0,100),('streak',1,999)]]
                    db.execute('UPDATE courses SET minimum=?,warning=?,streak=? WHERE id=?',
                               (*values,f['course']))
                    flash('Attendance settings saved.', 'success')
                    return redirect(url_for('analytics',**request.args))
                report = build(db,courses,f)
            except ValueError:
                return 'Invalid analytics selection. Check course, dates and numeric ranges.',400
        if f['download']:
            from attendance_exports import download
            return download(report,f)
        def link(**changes):
            return url_for('analytics',**{**request.args.to_dict(),**changes})
        return render_template('page.html',page='analytics',section='analytics',f=f,link=link,
                               catalog=courses.values(),chosen=courses.get(f['course']),
                               semesters=sorted({c['semester'] for c in courses.values()}),
                               labels=LABELS,pct=display,**report)
