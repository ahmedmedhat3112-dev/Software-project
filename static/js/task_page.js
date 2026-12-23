/* Card detail page: FR-11 subtasks, FR-12 attachments, FR-13 comments, FR-17 labels */
document.addEventListener('DOMContentLoaded', function () {
  'use strict';
  const root = document.getElementById('task-root');
  if (!root || !window.TH) return;
  const TH = window.TH, taskId = root.dataset.taskId;
  const $ = (s, r) => (r || document).querySelector(s);

  function setProgress(p) {
    $('#progress-text').textContent = p.done + '/' + p.total;
    const bar = $('#progress-bar');
    bar.style.width = (p.percent || 0) + '%';
    bar.textContent = (p.percent || 0) + '%';
    bar.parentElement.setAttribute('aria-valuenow', p.percent || 0);
  }

  /* ---- edit / delete the card ---- */
  const version = () => parseInt(root.dataset.version, 10);
  const editForm = $('#edit-task-form');
  if (editForm) editForm.addEventListener('submit', async e => {
    e.preventDefault();
    const r = await TH.api('/api/task/' + taskId, { method: 'PATCH', body: JSON.stringify({
      version: version(), title: $('#edit-title').value, priority: $('#edit-priority').value,
      due_date: $('#edit-due').value, description: $('#edit-description').value }) });
    if (!r.ok) return TH.flash(r.data.error || 'Could not save the task.', true);
    location.reload();
  });
  const deleteButton = $('#delete-task');
  if (deleteButton) deleteButton.addEventListener('click', async () => {
    if (!window.confirm('Delete this task with its subtasks, comments and files?')) return;
    const r = await TH.api('/api/task/' + taskId, { method: 'DELETE', body: JSON.stringify({ version: version() }) });
    if (!r.ok) return TH.flash(r.data.error || 'Could not delete the task.', true);
    location.href = '/board/' + root.dataset.boardId;
  });

  /* ---- subtasks ---- */
  function subtaskRow(s) {
    const li = document.createElement('li');
    li.className = 'd-flex align-items-center gap-2 mb-1';
    li.dataset.subtaskId = s.subtask_id;
    li.innerHTML = '<input type="checkbox" class="form-check-input"><label class="flex-grow-1"></label>' +
      '<button class="btn btn-sm btn-outline-danger js-del-subtask">&times;</button>';
    $('label', li).textContent = s.title;
    $('input', li).id = 'st-' + s.subtask_id;
    $('label', li).htmlFor = 'st-' + s.subtask_id;
    return li;
  }
  $('#subtask-form').addEventListener('submit', async e => {
    e.preventDefault();
    const input = $('#subtask-title');
    const r = await TH.api('/api/task/' + taskId + '/subtasks', { method: 'POST', body: JSON.stringify({ title: input.value }) });
    if (!r.ok) return TH.flash(r.data.error || 'Could not add subtask.', true);
    $('#subtask-list').appendChild(subtaskRow(r.data.subtask));
    setProgress(r.data.progress);
    input.value = '';
  });
  $('#subtask-list').addEventListener('change', async e => {
    const li = e.target.closest('li');
    if (!li || e.target.type !== 'checkbox') return;
    const r = await TH.api('/api/subtask/' + li.dataset.subtaskId + '/toggle', { method: 'POST', body: JSON.stringify({ completed: e.target.checked }) });
    if (r.ok) setProgress(r.data.progress); else e.target.checked = !e.target.checked;
  });
  $('#subtask-list').addEventListener('click', async e => {
    if (!e.target.classList.contains('js-del-subtask')) return;
    const li = e.target.closest('li');
    const r = await TH.api('/api/subtask/' + li.dataset.subtaskId, { method: 'DELETE' });
    if (r.ok) { li.remove(); setProgress(r.data.progress); }
  });

  /* ---- labels ---- */
  document.querySelectorAll('.js-label').forEach(cb => cb.addEventListener('change', async () => {
    const ids = Array.from(document.querySelectorAll('.js-label:checked')).map(x => parseInt(x.value, 10));
    const r = await TH.api('/api/task/' + taskId + '/labels', { method: 'PUT', body: JSON.stringify({ label_ids: ids }) });
    TH.flash(r.ok ? 'Labels saved.' : (r.data.error || 'Could not save labels.'), !r.ok);
  }));

  /* ---- attachments ---- */
  const zone = $('#dropzone'), input = $('#file-input'), status = $('#upload-status');
  async function upload(files) {
    if (!files.length) return;
    const form = new FormData();
    Array.from(files).forEach(f => form.append('files', f));
    status.textContent = 'Uploading ' + files.length + ' file(s)…';
    const res = await fetch('/api/task/' + taskId + '/attachments', {
      method: 'POST', body: form, credentials: 'same-origin', headers: { 'X-Client-Id': TH.clientId } });
    let data = {};
    try { data = await res.json(); } catch (e) { /* ignore */ }
    const lines = (data.results || []).map(r => r.ok ? r.file_name + ' uploaded' : r.file_name + ': ' + r.error);
    if (!data.results) lines.push(data.error || 'Upload failed.');
    status.textContent = lines.join(' | ');
    if ((data.results || []).some(r => r.ok)) setTimeout(() => location.reload(), 900);
  }
  zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('drag'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('drag'));
  zone.addEventListener('drop', e => { e.preventDefault(); zone.classList.remove('drag'); upload(e.dataTransfer.files); });
  input.addEventListener('change', () => upload(input.files));
  $('#attachment-list').addEventListener('click', async e => {
    if (!e.target.classList.contains('js-del-att')) return;
    const li = e.target.closest('li');
    const r = await TH.api('/api/attachment/' + li.dataset.id, { method: 'DELETE' });
    if (r.ok) li.remove(); else TH.flash(r.data.error || 'Could not delete.', true);
  });

  /* ---- comments + @mention typeahead ---- */
  const body = $('#comment-body'), menu = $('#mention-menu'), parent = $('#parent-id');
  document.getElementById('comment-list').addEventListener('click', e => {
    if (!e.target.classList.contains('js-reply')) return;
    parent.value = e.target.dataset.id;
    $('#cancel-reply').classList.remove('d-none');
    body.focus();
  });
  $('#cancel-reply').addEventListener('click', () => { parent.value = ''; $('#cancel-reply').classList.add('d-none'); });
  $('#comment-form').addEventListener('submit', async e => {
    e.preventDefault();
    const r = await TH.api('/api/task/' + taskId + '/comments', { method: 'POST',
      body: JSON.stringify({ body: body.value, parent_id: parent.value ? parseInt(parent.value, 10) : null }) });
    if (!r.ok) return TH.flash(r.data.error || 'Could not post comment.', true);
    $('#comment-warnings').textContent = (r.data.warnings || []).join(' ');
    location.hash = 'comment-' + r.data.comment_id;
    setTimeout(() => location.reload(), (r.data.warnings || []).length ? 1800 : 100);
  });
  let timer = null;
  body.addEventListener('input', () => {
    clearTimeout(timer);
    const upto = body.value.slice(0, body.selectionStart);
    const m = upto.match(/(?:^|\s)@([\w.\-]{0,40})$/);
    if (!m) { menu.classList.add('d-none'); return; }
    timer = setTimeout(async () => {
      const r = await TH.api('/api/board/' + root.dataset.boardId + '/members?q=' + encodeURIComponent(m[1]));
      menu.innerHTML = '';
      (r.data.members || []).forEach(u => {
        const li = document.createElement('li');
        li.className = 'list-group-item list-group-item-action';
        li.setAttribute('role', 'option');
        li.tabIndex = 0;
        li.textContent = u.name + ' (@' + u.handle + ')';
        const pick = () => {
          body.value = upto.slice(0, upto.length - m[1].length) + u.handle + ' ' + body.value.slice(body.selectionStart);
          menu.classList.add('d-none');
          body.focus();
        };
        li.addEventListener('click', pick);
        li.addEventListener('keydown', ev => { if (ev.key === 'Enter') pick(); });
        menu.appendChild(li);
      });
      menu.classList.toggle('d-none', !menu.children.length);
    }, 150);
  });

  /* ---- presence + live refresh ---- */
  if (TH.socket) {
    const id = parseInt(taskId, 10);
    TH.socket.on('connect', () => TH.socket.emit('view_task', { task_id: id }));
    window.addEventListener('beforeunload', () => TH.socket.emit('leave_task', { task_id: id }));
    TH.socket.on('card_updated', d => {
      if (d.task_id === id && d.origin !== TH.clientId) TH.flash('This card was updated by a teammate. Reload to see the changes.');
    });
  }
});
