(() => {
  const card = document.querySelector('.understanding');
  if (!card) return;
  const status = card.querySelector('[role=status]');
  const levels = [...card.querySelectorAll('[data-level]')];

  async function vote(choice) {
    levels.forEach(button => button.disabled = true);
    let closed = false;
    try {
      const options = choice ? {method:'POST', body:new URLSearchParams({choice, csrf:card.dataset.csrf})} : {};
      const response = await fetch(card.dataset.vote, {...options, signal:AbortSignal.timeout(8000)});
      if (response.status === 409) {
        closed = true;
        status.textContent = 'This session has closed.';
        return;
      }
      if (!response.ok) throw Error();
      const data = await response.json();
      levels.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.level === data.choice)));
      if (data.choice) status.textContent = 'Response saved. Choose again to update it.';
    } catch {
      status.textContent = 'Could not confirm your response. Try again or refresh the page.';
    } finally {
      levels.forEach(button => button.disabled = closed);
    }
  }

  async function refresh() {
    try {
      if (document.hidden) return;
      const response = await fetch(card.dataset.results, {signal:AbortSignal.timeout(8000)});
      if (!response.ok) throw Error();
      const {counts, total} = await response.json();
      const summary = total ? total + (total === 1 ? ' response' : ' responses') + ' · Latest answer per student' : 'No responses yet';
      if (status.textContent !== summary) status.textContent = summary;
      for (const row of levels) {
        const value = total ? (counts[row.dataset.level] || 0) * 100 / total : 0;
        row.querySelector('progress').value = value;
        row.querySelector('strong').textContent = Math.round(value * 10) / 10 + '%';
      }
    } catch {
      status.textContent = 'Results may be out of date. Reconnecting…';
    } finally {
      setTimeout(refresh, 3000);
    }
  }

  if (card.dataset.results) refresh();
  else {
    levels.forEach(button => button.addEventListener('click', () => vote(button.dataset.level)));
    vote();
  }
})();
