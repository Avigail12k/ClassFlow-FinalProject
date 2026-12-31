(() => {
  const input = document.querySelector('.join-form #code');
  if (input) {
    input.addEventListener('paste', event => {
      const code = event.clipboardData.getData('text').trim();
      if (/^[a-z0-9]{6}$/i.test(code)) {
        event.preventDefault();
        input.value = code.toUpperCase();
        input.setCustomValidity('');
      }
    });
    input.addEventListener('input', () => {
      input.value = input.value.toUpperCase();
      input.setCustomValidity(input.validity.patternMismatch ? 'Use six letters or numbers from your class code.' : '');
    });
  }
  document.querySelectorAll('form[data-pending]').forEach(form => {
    const button = form.querySelector('button:not([type]),button[type=submit]');
    const original = button.innerHTML;
    form.addEventListener('submit', event => {
      if (event.defaultPrevented) return;
      if (form.hasAttribute('aria-busy')) return event.preventDefault();
      form.setAttribute('aria-busy', 'true');
      button.disabled = true;
      button.textContent = form.dataset.pending;
    });
    window.addEventListener('pageshow', () => {
      if (!form.hasAttribute('aria-busy')) return;
      form.removeAttribute('aria-busy');
      button.disabled = false;
      button.innerHTML = original;
    });
  });
  const copy = document.querySelector('[data-copy]');
  if (copy && navigator.clipboard) {
    copy.hidden = false;
    copy.addEventListener('click', async () => {
      const status = document.getElementById('link-status');
      try {
        await navigator.clipboard.writeText(document.querySelector('.share-link').href);
        status.textContent = 'Class link copied.';
      } catch {
        status.textContent = 'Copy the link above manually.';
      }
    });
  }
  const refresh = document.querySelector('[data-refresh]');
  if (refresh) {
    refresh.hidden = false;
    let timer;
    const schedule = () => {
      timer = window.setTimeout(() => {
        if (document.hidden || document.activeElement !== document.body || window.getSelection().toString()) {
          schedule();
        } else {
          location.reload();
        }
      }, 10000);
    };
    refresh.addEventListener('click', () => {
      if (timer) {
        clearTimeout(timer);
        timer = null;
        refresh.textContent = 'Resume auto-refresh';
      } else {
        schedule();
        refresh.textContent = 'Pause auto-refresh';
        refresh.blur();
      }
    });
    schedule();
  }
  const tabs = document.querySelector('.course-tabs');
  if (tabs) {
    const initial = tabs.querySelector('[aria-current]');
    const select = () => {
      const active = [...tabs.querySelectorAll('a')].find(a => a.href === location.href) || initial;
      for (const link of tabs.querySelectorAll('a')) {
        link.classList.toggle('active', link === active);
        if (link === active) link.setAttribute('aria-current','page');
        else link.removeAttribute('aria-current');
      }
    };
    window.addEventListener('hashchange', select);
    select();
  }
})();
