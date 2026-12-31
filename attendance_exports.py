"""Lecturer downloads generated in memory from the same filtered report as the page."""
import csv
from datetime import datetime
from io import StringIO
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Response, current_app
from attendance_analytics import LABELS, display


def safe(value):
    text = str(value)
    if text.lstrip().startswith(('=', '+', '-', '@', '＝', '＋', '－', '＠')) or text.startswith(('\t','\n','\r')):
        return "'"+text
    return text


def spreadsheet(report):
    out = StringIO(newline='')
    writer = csv.writer(out,quoting=csv.QUOTE_ALL)
    writer.writerow(['Course','Code','Semester','Student','Student ID','Enrollment','Attendance',
                     'Eligible','Present','Absent','Consecutive absences','Last attended','Minimum',
                     'Status','Repeated absences','Declining','Lecture','Date','Result','Check-in'])
    for p in report['rows']:
        c = p['course']
        last = p['last']
        sid = p['student_id']
        if sid.startswith('0') and sid.isdecimal():
            sid = "'"+sid
        row = [c['name'],c['course_code'],c['semester'],p['name'],sid,
               'Active' if p['active'] else 'Former',display(p['rate']),p['total'],p['hits'],
               p['absent'],p['streak'],last['title'] if last else '',c['minimum'],
               LABELS[p['status']],p['repeated'],p['declining']]
        if report['student'] and p['history']:
            for h in p['history']:
                writer.writerow(map(safe,row+[h['title'],h['day'] or '',
                                    'Present' if h['checked'] else 'Absent',h['checked'] or '']))
        else:
            writer.writerow(map(safe,row+['']*4))
    return out.getvalue().encode('utf-8-sig')


def document(report,filters):
    from fpdf import FPDF, FontFace
    pdf = FPDF(orientation='L')
    pdf.set_auto_page_break(True,margin=14)
    fonts = [Path('C:/Windows/Fonts/arial.ttf'),
             Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
             Path('/usr/share/fonts/dejavu/DejaVuSans.ttf')]
    font = next((path for path in fonts if path.exists()),None)
    if font:
        pdf.add_font('Class',fname=str(font))
        pdf.set_text_shaping(True)
    def style(size):
        pdf.set_font('Class' if font else 'Helvetica',size=size)
    def text(value):
        return str(value) if font else str(value).encode('latin1','replace').decode('latin1')
    def line(value,size=10):
        style(size)
        pdf.multi_cell(0,7,text(value),new_x='LMARGIN',new_y='NEXT',wrapmode='CHAR')
    pdf.add_page()
    pdf.set_text_color(66,49,108)
    line('ClassFlow   /   Attendance Analytics',19)
    stamp = datetime.now(ZoneInfo('Asia/Jerusalem')).strftime('%Y-%m-%d %H:%M')
    line(f"Generated {stamp} Israel time    |    {filters['start'] or 'Beginning'} to {filters['end'] or 'latest'}")
    s = report['stats']
    line(f"{display(s['rate'])} attendance    |    {s['completed']} lectures    |    "
         f"{s['hits']} present    |    {s['absent']} absent    |    "
         f"{s['below']} below minimum    |    {s['repeated']} with repeated absences",12)
    line('Attendance by course',14)
    for c in report['comparison']:
        if pdf.get_y()>163:
            pdf.add_page()
        line(f"{c['name']} · {c['course_code']} · {c['semester']}   |   {display(c['rate'])}   |   "
             f"{c['completed']} lectures   |   Minimum {c['minimum']}%")
        y = pdf.get_y()
        pdf.set_fill_color(234,229,247)
        pdf.rect(10,y,250,4,'F')
        if c['rate']:
            pdf.set_fill_color(113,91,181)
            pdf.rect(10,y,2.5*c['rate'],4,'F')
        pdf.set_draw_color(201,84,68)
        pdf.line(10+2.5*c['minimum'],y-1,10+2.5*c['minimum'],y+5)
        pdf.ln(8)
    def table(headers,records):
        style(9)
        with pdf.table(text_align='LEFT',wrapmode='CHAR',line_height=5,padding=1,
                       headings_style=FontFace(fill_color=(234,229,247))) as t:
            t.row(headers)
            for record in records:
                t.row([text(v) for v in record])
    if report['rows']:
        line('Student attendance',14)
        table(['Student','ID','Course','Semester','Attendance','Present / eligible','Missed','In a row','Status'],
              ([p['name']+('' if p['active'] else ' (former)'),p['student_id'],p['course']['name'],
                p['course']['semester'],display(p['rate']),f"{p['hits']} / {p['total']}",p['absent'],
                p['streak'],LABELS[p['status']]] for p in report['rows']))
        if report['student'] and s['total']:
            line('Lecture history',14)
            table(['Course','Lecture','Date','Result','Check-in'],
                  ([p['course']['name'],h['title'],h['day'] or 'Undated',
                    'Present' if h['checked'] else 'Absent',h['checked'] or '']
                   for p in report['rows'] for h in p['history']))
    else:
        line('No students match this selection.')
    return bytes(pdf.output())


def download(report,filters):
    kind = filters['download']
    if kind=='csv':
        data = spreadsheet(report)
    else:
        try:
            data = document(report,filters)
        except (OSError,ValueError,RuntimeError,ImportError):
            current_app.logger.exception('Attendance PDF generation failed')
            return 'Could not create the PDF. Try a smaller selection or download CSV.',503
    return Response(data,mimetype='text/csv' if kind=='csv' else 'application/pdf',
                    headers={'Content-Disposition':f'attachment; filename="ClassFlow-attendance.{kind}"',
                             'Cache-Control':'no-store'})
