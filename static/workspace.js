(() => {
  const body = document.body;
  const nav = document.querySelector('#navigation');
  const toggle = document.querySelector('#toggle-nav');
  const close = document.querySelector('#close-nav');
  const backdrop = document.querySelector('#nav-backdrop');
  const narrow = matchMedia('(max-width:960px)');
  const content = document.querySelectorAll('.topbar,main,.skip-link');
  let compact = false;
  try { compact = localStorage.getItem('classroom.compact') === 'true'; } catch {}
  function update(open = false) {
    const mobile = narrow.matches;
    const drawer = mobile && open;
    body.classList.toggle('nav-open', drawer);
    body.classList.toggle('nav-compact', !mobile && compact);
    backdrop.hidden = !drawer;
    nav.inert = mobile && !drawer;
    content.forEach(element => { element.inert = drawer; });
    const expanded = mobile ? drawer : !compact;
    const label = mobile ? 'Open navigation' : expanded ? 'Collapse navigation' : 'Expand navigation';
    toggle.title = label;
    toggle.setAttribute('aria-label', label);
    toggle.setAttribute('aria-expanded', String(expanded));
    if (drawer) close.focus();
  }
  function dismiss() {
    update();
    toggle.focus();
  }
  body.classList.add('nav-ready');
  toggle.hidden = false;
  update();
  narrow.addEventListener('change', () => update());
  toggle.addEventListener('click', () => {
    if (narrow.matches) return update(true);
    compact = !compact;
    try { localStorage.setItem('classroom.compact', String(compact)); } catch {}
    update();
  });
  close.addEventListener('click', dismiss);
  backdrop.addEventListener('click', dismiss);
  nav.addEventListener('click', e => {
    if (narrow.matches && e.target.closest('a')) dismiss();
  });
  nav.addEventListener('keydown', e => {
    if (!narrow.matches) return;
    if (e.key === 'Escape') dismiss();
    if (e.key !== 'Tab') return;
    const items = nav.querySelectorAll('a,button');
    const first = items[0], last = items[items.length-1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  });

  const start = document.querySelector('#start-session');
  if (start && typeof HTMLDialogElement !== 'undefined') {
    const dialog = document.createElement('dialog');
    dialog.className = 'session-dialog';
    dialog.setAttribute('aria-labelledby', 'start-title');
    start.before(dialog);
    dialog.append(start);
    const title = start.querySelector('#title');
    document.querySelectorAll('[data-start]').forEach(button => {
      button.hidden = false;
      button.addEventListener('click', () => {
        dialog.showModal();
        title.focus();
      });
    });
    start.querySelectorAll('[data-dismiss]').forEach(button => {
      button.hidden = false;
      button.addEventListener('click', () => dialog.close());
    });
    title.addEventListener('input', () => title.setCustomValidity(
      title.value.trim() ? '' : 'Enter a class name.'));
    start.querySelector('form').addEventListener('submit', e => {
      const button = e.currentTarget.querySelector('[type=submit]');
      if (button.disabled) return e.preventDefault();
      button.disabled = true;
      button.textContent = 'Starting…';
    });
    window.addEventListener('pageshow', e => {
      if (e.persisted) window.location.reload();
    });
  }

  const finder = document.querySelector('.finder');
  if (!finder) return;
  const search = finder.querySelector('input');
  const state = finder.querySelector('select');
  const rows = document.querySelectorAll('[data-session]');
  const reset = document.getElementById('reset-search');
  function filterSessions() {
    const query = search.value.trim().toLowerCase();
    let count = 0;
    for (const row of rows) {
      const status = row.querySelector('.status').textContent.trim();
      row.hidden = !row.dataset.session.toLowerCase().includes(query)
        || (state.value !== '' && state.value !== status);
      if (!row.hidden) count++;
    }
    reset.hidden = !search.value && !state.value;
    for (const course of document.querySelectorAll('.course-card')) {
      course.hidden = !course.querySelector('[data-session]:not([hidden])');
    }
    document.querySelector('.course-directory .course-grid').hidden = !count;
    document.querySelector('#no-matches').hidden = Boolean(count);
    document.querySelector('#matches').textContent = count + ' of ' + rows.length + ' sessions shown';
  }
  finder.hidden = false;
  search.addEventListener('input', filterSessions);
  state.addEventListener('change', filterSessions);
  function clearFilters() {
    search.value = state.value = '';
    filterSessions();
    search.focus();
  }
  reset.addEventListener('click', clearFilters);
  document.getElementById('clear-filters').addEventListener('click', clearFilters);
  window.addEventListener('pageshow', filterSessions);
  filterSessions();
})();
