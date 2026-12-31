"""Settings for the existing shared lecturer login."""
from flask import flash, redirect, render_template, request, session, url_for
from email_verification import normalize_email


def register_profile(app, repo, lecturer_only):
    with repo.connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS lecturer_profile (
            id INTEGER PRIMARY KEY CHECK (id=1), name TEXT NOT NULL,
            email TEXT NOT NULL, department TEXT NOT NULL)""")
        db.execute("INSERT OR IGNORE INTO lecturer_profile VALUES(1,'Lecturer','','')")

    def read_profile():
        with repo.connect() as db:
            profile = dict(db.execute("SELECT name,email,department FROM lecturer_profile WHERE id=1").fetchone())
        words = profile['name'].split()
        profile['initials'] = ''.join(w[0] for w in (words[:1] + words[1:][-1:])).upper()[:2]
        return profile

    @app.context_processor
    def lecturer_context():
        return {'profile': read_profile()} if session.get('lecturer') else {}

    @app.route('/lecturer/account', methods=['GET', 'POST'])
    @lecturer_only
    def account():
        values = read_profile()
        errors = {}
        if request.method == 'POST':
            for field in ('name', 'email', 'department'):
                values[field] = request.form.get(field, '').strip()
                if any(ord(char) < 32 for char in values[field]):
                    errors[field] = 'Enter a single line of text.'
            if not values['name'] or len(values['name']) > 60:
                errors['name'] = 'Enter a display name between 1 and 60 characters.'
            if len(values['department']) > 90:
                errors['department'] = 'Use 90 characters or fewer.'
            if values['email']:
                try:
                    values['email'] = normalize_email(values['email'])
                except ValueError:
                    errors['email'] = 'Enter a valid email such as name@university.edu.'
            if not errors:
                with repo.connect() as db:
                    db.execute("UPDATE lecturer_profile SET name=?, email=?, department=? WHERE id=1",
                               (values['name'], values['email'], values['department']))
                flash('Your lecturer profile has been saved.', 'success')
                return redirect(url_for('account'))
        return render_template('page.html', page='account', values=values, errors=errors)
