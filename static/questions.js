(() => {
  const root = document.querySelector('.qa');
  const feed = document.querySelector('#qa-feed');
  const status = document.querySelector('#qa-status');
  const connection = document.querySelector('#connection');
  const dialog = root.querySelector('dialog');
  const ask = document.querySelector('#ask');
  const sort = document.querySelector('#sort');
  let busy = false, version = 0, previous = '';
  sort.onchange = () => sort.form.requestSubmit();

  async function refresh() {
    if (document.hidden || busy) return;
    const current = ++version;
    try {
      const response = await fetch(root.dataset.feed,{cache:'no-store', signal:AbortSignal.timeout(9000)});
      if (!response.ok || response.redirected) throw Error();
      const html = await response.text();
      if (version !== current) return;
      connection.textContent = 'Live updates';
      connection.classList.remove('off');
      if (html === previous) return;
      const active = document.activeElement;
      const id = active.closest('article')?.id;
      const index = id ? [...document.getElementById(id).querySelectorAll('button')].indexOf(active) : -1;
      feed.innerHTML = html;
      previous = html;
      if (index >= 0) document.getElementById(id)?.querySelectorAll('button')[index]?.focus({preventScroll:true});
      if (ask) ask.hidden = !!feed.querySelector('.notice');
    } catch {
      if (version !== current) return;
      connection.classList.add('off');
      connection.textContent = 'Updates paused · retrying';
    }
  }

  if (dialog) {
    document.querySelector('#cancel').onclick = () => dialog.close();
    feed.onclick = event => {
      const button = event.target.closest('[data-reply]');
      if (!button) return;
      const item = button.closest('article');
      dialog.querySelector('[name=question]').value = button.dataset.reply;
      dialog.querySelector('#reply-question').textContent = item.querySelector('.question-text').textContent;
      dialog.querySelector('textarea').value = item.querySelector('.response p')?.textContent || '';
      dialog.querySelector('[role=alert]').textContent = '';
      dialog.showModal();
      dialog.querySelector('textarea').focus();
    };
  }

  root.addEventListener('submit', async event => {
    const form = event.target;
    if (form === sort.form) return;
    event.preventDefault();
    if (busy) return;
    const data = new FormData(form);
    if (event.submitter?.name) data.set(event.submitter.name,event.submitter.value);
    const error = form.querySelector('[role=alert]') || status;
    if (data.has('body') && !data.get('body').trim()) {
      error.textContent = 'Enter a message first.';
      return;
    }
    busy = true;
    version++;
    status.textContent = 'Saving…';
    const field = form.querySelector('textarea');
    if (field) field.readOnly = true;
    try {
      const response = await fetch(location.href,{method:'POST',body:data,signal:AbortSignal.timeout(15000)});
      if (!response.ok || !response.redirected || new URL(response.url).pathname !== location.pathname) {
        throw Error();
      }
      if (form === ask) form.reset();
      if (dialog?.contains(form)) dialog.close();
      status.textContent = data.get('action') === 'ask' ? 'Question posted.' : 'Saved.';
    } catch {
      status.textContent = '';
      error.textContent = 'Could not confirm the change. Check your connection and session before retrying.';
    } finally {
      busy = false;
      if (field) field.readOnly = false;
      refresh();
    }
  });
  setInterval(refresh,3000);
  document.addEventListener('visibilitychange',refresh);
  refresh();
})();
