const modes = document.querySelectorAll('.aa [data-mode]');
for (const button of modes) {
  button.addEventListener('click', () => {
    for (const item of modes) item.setAttribute('aria-pressed', String(item === button));
    for (const panel of document.querySelectorAll('.aa [data-panel]')) {
      panel.hidden = panel.dataset.panel !== button.dataset.mode;
    }
  });
}
const pending = document.querySelector('#aa-loading');
for (const form of document.querySelectorAll('.aa form')) {
  form.addEventListener('submit', () => { pending.hidden = false; });
}
window.addEventListener('pageshow', () => { pending.hidden = true; });
