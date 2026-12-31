const menu = document.querySelector('.profile-menu');
if (menu) {
  document.addEventListener('click', event => {
    if (!menu.contains(event.target)) menu.open = false;
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.open) {
      menu.open = false;
      menu.querySelector('summary').focus();
    }
  });
}
const reveal = document.querySelector('#reveal-password');
if (reveal) {
  reveal.parentElement.hidden = false;
  reveal.addEventListener('change', () => {
    document.querySelector('#password').type = reveal.checked ? 'text' : 'password';
  });
}
const form = document.querySelector('form[data-busy]');
if (form) {
  const submit = form.querySelector('button[type=submit]');
  const label = submit.querySelector('span');
  const original = label.textContent;
  const status = form.querySelector('[role=status]');
  function mark(field, message) {
    field.setAttribute('aria-invalid', String(Boolean(message)));
    document.getElementById(field.id + '-error').textContent = message;
  }
  form.querySelector('[aria-invalid=true]')?.focus();
  form.addEventListener('input', event => {
    if (event.target.hasAttribute('aria-invalid')) mark(event.target, '');
  });
  form.addEventListener('submit', event => {
    if (submit.disabled) return event.preventDefault();
    for (const field of form.querySelectorAll('[aria-invalid]')) {
      let message = '';
      if (field.id === 'password' && !field.value) message = 'Enter your lecturer password.';
      if (field.id === 'name' && !field.value.trim()) message = 'Enter a display name.';
      if (field.id === 'email' && field.validity.typeMismatch) message = 'Enter a valid email such as name@university.edu.';
      mark(field, message);
    }
    const invalid = form.querySelector('[aria-invalid=true]');
    if (invalid) {
      event.preventDefault();
      invalid.focus();
      return;
    }
    form.setAttribute('aria-busy','true');
    submit.disabled = true;
    status.textContent = label.textContent = form.dataset.busy;
  });
  window.addEventListener('pageshow', () => {
    submit.disabled = false;
    label.textContent = original;
    status.textContent = '';
    form.removeAttribute('aria-busy');
    if (reveal) {
      reveal.checked = false;
      document.querySelector('#password').type = 'password';
    }
  });
}
