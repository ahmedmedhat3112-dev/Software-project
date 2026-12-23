document.addEventListener('DOMContentLoaded', function () {
  if (!window.TH) return;
  const list = document.getElementById('notification-list');
  list.addEventListener('click', async e => {
    if (!e.target.classList.contains('js-read')) return;
    const li = e.target.closest('li');
    const r = await TH.api('/api/notifications/' + li.dataset.id + '/read', { method: 'POST' });
    if (r.ok) { li.classList.remove('list-group-item-primary'); e.target.remove(); }
  });
  document.getElementById('read-all').addEventListener('click', async () => {
    const r = await TH.api('/api/notifications/read-all', { method: 'POST' });
    if (r.ok) location.reload();
  });
});
