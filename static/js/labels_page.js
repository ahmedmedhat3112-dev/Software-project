document.addEventListener('DOMContentLoaded', function () {
  const root = document.getElementById('labels-root');
  if (!root || !window.TH) return;
  const board = root.dataset.boardId, error = document.getElementById('label-error');
  const form = document.getElementById('label-form');
  if (form) form.addEventListener('submit', async e => {
    e.preventDefault();
    const r = await TH.api('/api/board/' + board + '/labels', { method: 'POST', body: JSON.stringify({
      name: document.getElementById('label-name').value, color: document.getElementById('label-color').value }) });
    if (r.ok) location.reload(); else error.textContent = r.data.error || 'Could not create label.';
  });
  root.addEventListener('click', async e => {
    if (!e.target.classList.contains('js-del-label')) return;
    const li = e.target.closest('li');
    const r = await TH.api('/api/label/' + li.dataset.id, { method: 'DELETE' });
    if (r.ok) li.remove(); else if (error) error.textContent = r.data.error || 'Could not delete.';
  });
});
