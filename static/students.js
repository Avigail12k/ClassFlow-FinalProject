const roster = document.querySelector('.roster');
roster.addEventListener('click', event => {
  const btn = event.target.closest('button');
  if (!btn) return;
  if (btn.hasAttribute('data-cancel')) {
    btn.closest('dialog').close();
    return;
  }
  if (!btn.dataset.open) return;
  const dialog = document.getElementById(btn.dataset.open);
  const form = dialog.querySelector('form');
  const row = btn.closest('tr');
  if (form) {
    form.reset();
    const fields = form.elements;
    fields.member.value = row?.dataset.member || '';
    if (dialog.id === 'student') {
      fields.namedItem('action').value = row ? 'edit' : 'add';
      dialog.querySelector('h2').textContent = row ? 'Edit student' : 'Add student';
      if (row) {
        fields.namedItem('name').value = row.querySelector('[data-name]').textContent;
        fields.student_id.value = row.querySelector('[data-id]').textContent;
        fields.email.value = row.querySelector('[data-email]').textContent;
      }
    } else if (dialog.id === 'remove') {
      dialog.querySelector('[data-target]').textContent = row.querySelector('[data-email]').textContent;
    }
  }
  dialog.showModal();
});

const search = document.querySelector('#student-search');
if (search) {
  const statusFilter = document.querySelector('#student-filter');
  const rows = roster.querySelectorAll('tr[data-member]');
  function filter() {
    const q = search.value.trim().toLowerCase();
    let shown = 0;
    for (const row of rows) {
      const identity = [row.cells[0],row.cells[1]].map(c => c.textContent).join(' ');
      row.hidden = !identity.toLowerCase().includes(q) ||
        (statusFilter.value !== '' && statusFilter.value !== row.dataset.here);
      if (!row.hidden) shown++;
    }
    document.querySelector('#no-results').hidden = shown !== 0;
    document.querySelector('.student-list').hidden = shown === 0;
    document.querySelector('#result-count').textContent = shown + ' of ' + rows.length + ' students';
  }
  search.addEventListener('input', filter);
  statusFilter.addEventListener('change', filter);
  document.querySelector('#clear-filter').addEventListener('click', () => {
    search.value = statusFilter.value = '';
    filter();
    search.focus();
  });
  window.addEventListener('pageshow', filter);
}
