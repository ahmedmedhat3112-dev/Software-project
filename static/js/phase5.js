/* TaskHarbor Phase 5 front-end: notification bell (FR-19), live board sync
 * (FR-18), subtask progress / labels (FR-11, FR-17), drag-and-drop (FR-14)
 * and the filter panel (FR-16). Loaded on every page by services/hooks.py. */
(function () {
  'use strict';
  const CLIENT_ID = Math.random().toString(36).slice(2);
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  async function api(url, options) {
    options = options || {};
    const res = await fetch(url, Object.assign({ credentials: 'same-origin' }, options, {
      headers: Object.assign({ 'Content-Type': 'application/json', 'X-Client-Id': CLIENT_ID },
                             options.headers || {})
    }));
    let data = {};
    try { data = await res.json(); } catch (e) { /* not JSON */ }
    return { status: res.status, ok: res.ok && data.ok !== false, data: data };
  }

  function flash(message, warn) {
    const el = document.createElement('div');
    el.className = 'p5-flash' + (warn ? ' warn' : '');
    el.setAttribute('role', 'status');
    el.textContent = message;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 4500);
  }

  let socket = null;
  if (window.io) {
    try { socket = window.io({ transports: ['websocket', 'polling'] }); } catch (e) { socket = null; }
  }
  window.TH = { api: api, flash: flash, clientId: CLIENT_ID, socket: socket };

  /* ---------------- FR-19: notification bell ---------------- */
  function initBell() {
    const topActions = document.querySelector('.top-actions');
if (!topActions) return;
    const wrap = document.createElement('div');
    wrap.className = 'p5-bell';
   

if (topActions) {
    topActions.insertBefore(wrap, topActions.querySelector('.avatar'));
}
    wrap.innerHTML = '<button class="btn btn-light btn-sm border" aria-haspopup="true" ' +
      'aria-expanded="false" aria-label="Notifications">&#128276;' +
      '<span class="badge rounded-pill text-bg-danger d-none">0</span></button>' +
      '<ul class="p5-menu d-none" role="menu"></ul>';
    
    const button = $('button', wrap), badge = $('.badge', wrap), menu = $('.p5-menu', wrap);

    function setCount(n) {
      badge.textContent = n;
      badge.classList.toggle('d-none', !n);
    }
    async function refreshCount() {
      const r = await api('/api/notifications/unread-count');
      if (r.ok) setCount(r.data.unread);
    }
    async function openMenu() {
      const r = await api('/api/notifications');
      menu.innerHTML = '';
      (r.data.notifications || []).slice(0, 8).forEach(n => {
        const li = document.createElement('li');
        li.className = n.is_read ? '' : 'unread';
        li.setAttribute('role', 'menuitem');
        const a = document.createElement('a');
        a.href = n.link_url || '/notifications';
        a.textContent = n.message;
        a.addEventListener('click', () => api('/api/notifications/' + n.notification_id + '/read',
                                              { method: 'POST' }));
        li.appendChild(a);
        menu.appendChild(li);
      });
      if (!menu.children.length) menu.innerHTML = '<li>You are all caught up.</li>';
      const all = document.createElement('li');
      all.innerHTML = '<a href="/notifications">See all notifications</a>';
      menu.appendChild(all);
    }
    button.addEventListener('click', () => {
      const open = menu.classList.toggle('d-none') === false;
      button.setAttribute('aria-expanded', String(open));
      if (open) openMenu();
    });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') { menu.classList.add('d-none'); button.setAttribute('aria-expanded', 'false'); }
    });
    refreshCount();
    if (socket) {
      socket.on('notification', data => {
        setCount((parseInt(badge.textContent, 10) || 0) + 1);
        flash(data.message);
      });
    }
    setInterval(refreshCount, 60000);
  }

  /* ---------------- board enhancements ---------------- */
  const match = location.pathname.match(/^\/board\/(\d+)\/?$/);
  const boardId = match ? parseInt(match[1], 10) : null;
  const state = { cards: [], byCode: {}, facets: {}, isManager: false, canWrite: false };

  function cardCode(el) {
    const tag = $('small.text-primary', el);
    return tag ? tag.textContent.trim() : null;
  }

  function priorityRank(p) { return { Critical: 1, High: 2, Medium: 3 }[p] || 4; }

  function decorate(el, data) {
    $$('.p5-deco', el).forEach(n => n.remove());
    el.draggable = state.canWrite;
    el.dataset.taskId = data.task_id;
    el.dataset.version = data.version;
    const deco = document.createElement('div');
    deco.className = 'p5-deco mt-2';
    const st = data.subtasks;
    if (st && st.total) {
      deco.innerHTML += '<div class="progress mb-1" style="height:8px" role="progressbar" ' +
        'aria-label="Subtask progress" aria-valuenow="' + st.percent + '" aria-valuemin="0" ' +
        'aria-valuemax="100"><div class="progress-bar" style="width:' + st.percent + '%"></div></div>' +
        '<small class="text-muted">' + st.done + '/' + st.total + ' subtasks (' + st.percent + '%)</small> ';
    }
    (data.labels || []).forEach(l => {
      const b = document.createElement('span');
      b.className = 'badge me-1';
      b.style.background = l.color;
      b.textContent = l.name;
      deco.appendChild(b);
    });
    const meta = document.createElement('div');
    meta.className = 'small mt-1';
    const parts = [];
    if (data.comment_count) parts.push(data.comment_count + ' comments');
    if (data.attachment_count) parts.push(data.attachment_count + ' files');
    meta.textContent = parts.join(' · ');
    const link = document.createElement('a');
    link.href = '/board/' + boardId + '/task/' + data.task_id;
    link.className = 'btn btn-sm btn-outline-primary ms-2';
    link.textContent = 'Details';
    meta.appendChild(link);
    deco.appendChild(meta);

    // Keyboard-accessible alternative to dragging
    const select = document.createElement('select');
    select.className = 'form-select form-select-sm mt-2';
    select.setAttribute('aria-label', 'Move ' + data.task_code + ' to column');
    select.innerHTML = '<option value="">Move to…</option>';
    $$('.column-item').forEach(col => {
      const o = document.createElement('option');
      o.value = col.dataset.columnId;
      o.textContent = $('.card-header strong', col).textContent.trim();
      select.appendChild(o);
    });
    select.addEventListener('change', () => { if (select.value) moveCard(el, select.value); select.value = ''; });
    if (state.canWrite) deco.appendChild(select);
    $('.card-body', el).appendChild(deco);
  }

  async function loadCards() {
    const r = await api('/api/board/' + boardId + '/cards');
    if (!r.ok) return;
    state.cards = r.data.cards;
    state.facets = r.data.facets;
    state.isManager = r.data.is_manager;
    state.canWrite = r.data.can_write;
    state.byCode = {};
    state.cards.forEach(c => { state.byCode[c.task_code] = c; });
    $$('.task-card').forEach(el => {
      const data = state.byCode[cardCode(el)];
      if (data) decorate(el, data);
    });
    applyFilters();
  }

  /* ---- FR-14: moving cards ---- */
  function placeCard(el, columnEl) {
    const body = $('.card-body', columnEl);
    const empty = $$('.text-center.text-muted', body).find(n => /No tasks yet/.test(n.textContent));
    const cards = $$('.task-card', body);
    if (empty) { body.insertBefore(el, empty); empty.remove(); }
    else if (cards.length) cards[cards.length - 1].after(el);
    else body.appendChild(el);
    el.classList.add('border-success');
    setTimeout(() => el.classList.remove('border-success'), 1200);
  }

  async function moveCard(el, columnId, override) {
    const columnEl = $('.column-item[data-column-id="' + columnId + '"]');
    if (!columnEl || columnEl.contains(el) && !override) return;
    const r = await api('/api/task/' + el.dataset.taskId + '/move', {
      method: 'PATCH',
      body: JSON.stringify({ column_id: parseInt(columnId, 10),
                             version: parseInt(el.dataset.version, 10), override: !!override })
    });
    if (r.ok) {
      el.dataset.version = r.data.version;
      placeCard(el, columnEl);
      columnEl.classList.remove('p5-full');
      return;
    }
    if (r.data.code === 'wip_full') {
      columnEl.classList.add('p5-full');
      flash(r.data.error, true);
      if (r.data.can_override &&
          window.confirm(r.data.error + '. Override as a manager and move anyway?')) {
        return moveCard(el, columnId, true);
      }
      return;
    }
    flash(r.data.error || 'Move failed.', true);
    if (r.data.code === 'conflict') loadCards();
  }

  function initDragDrop() {
    let dragging = null;
    document.addEventListener('dragstart', e => {
      const el = e.target.closest && e.target.closest('.task-card');
      if (!el) return;
      dragging = el;
      el.classList.add('p5-dragging');
      e.dataTransfer.effectAllowed = 'move';
      e.dataTransfer.setData('text/plain', el.dataset.taskId || '');
    });
    document.addEventListener('dragend', () => {
      if (dragging) dragging.classList.remove('p5-dragging');
      $$('.p5-over').forEach(c => c.classList.remove('p5-over'));
      dragging = null;
    });
    $$('.column-item').forEach(col => {
      col.addEventListener('dragover', e => { if (dragging) { e.preventDefault(); col.classList.add('p5-over'); } });
      col.addEventListener('dragleave', () => col.classList.remove('p5-over'));
      col.addEventListener('drop', e => {
        e.preventDefault();
        col.classList.remove('p5-over');
        if (dragging) moveCard(dragging, col.dataset.columnId);
      });
    });
  }

  /* ---- FR-16: filters (same rules as services/filter_service.py) ---- */
  const filters = { q: '', priorities: new Set(), assignee: '', label: '', from: '', to: '' };

  function cardMatches(c) {
    const q = filters.q.trim().toLowerCase();
    if (q) {
      const hay = [c.title, c.task_code, c.description || '']
        .concat(c.assignees.map(a => a.name), c.labels.map(l => l.name)).join(' ').toLowerCase();
      if (hay.indexOf(q) === -1) return false;
    }
    if (filters.priorities.size && !filters.priorities.has(c.priority)) return false;
    if (filters.assignee && !c.assignees.some(a => String(a.id) === filters.assignee)) return false;
    if (filters.label && !c.labels.some(l => String(l.id) === filters.label)) return false;
    if (filters.from || filters.to) {
      if (!c.due_date) return false;
      const due = c.due_date.slice(0, 10);
      if (filters.from && due < filters.from) return false;
      if (filters.to && due > filters.to) return false;
    }
    return true;
  }

  function applyFilters() {
    let shown = 0;
    $$('.task-card').forEach(el => {
      const data = state.byCode[cardCode(el)];
      const ok = !data || cardMatches(data);
      el.style.display = ok ? '' : 'none';
      if (ok) shown++;
    });
    const counter = $('#p5-count');
    if (counter) counter.textContent = 'Showing ' + shown + ' of ' + $$('.task-card').length + ' cards';
  }

  function buildToolbar() {
    const old = $('#task-search');
    if (old && old.parentElement) old.parentElement.style.display = 'none'; // replaced by the panel
    const bar = document.createElement('section');
    bar.className = 'p5-toolbar';
    bar.setAttribute('aria-label', 'Search and filters');
    const opts = (items, label) => '<option value="">' + label + '</option>' +
      items.map(i => '<option value="' + i.id + '">' + i.name.replace(/</g, '&lt;') + '</option>').join('');
    bar.innerHTML =
      '<div class="row g-2 align-items-end">' +
      '<div class="col-md-3"><label class="form-label small mb-0" for="p5-q">Search</label>' +
      '<input id="p5-q" type="search" class="form-control form-control-sm" placeholder="Title, code, assignee…"></div>' +
      '<div class="col-md-3"><span class="form-label small d-block mb-0">Priority</span>' +
      ['Low', 'Medium', 'High', 'Critical'].map(p => '<label class="me-2 small"><input type="checkbox" class="p5-pri" value="' +
        p + '"> ' + p + '</label>').join('') + '</div>' +
      '<div class="col-md-2"><label class="form-label small mb-0" for="p5-as">Assignee</label>' +
      '<select id="p5-as" class="form-select form-select-sm">' + opts(state.facets.members || [], 'Anyone') + '</select></div>' +
      '<div class="col-md-2"><label class="form-label small mb-0" for="p5-lb">Label</label>' +
      '<select id="p5-lb" class="form-select form-select-sm">' + opts(state.facets.labels || [], 'Any label') + '</select></div>' +
      '<div class="col-md-2"><label class="form-label small mb-0" for="p5-from">Due from / to</label>' +
      '<div class="d-flex gap-1"><input id="p5-from" type="date" class="form-control form-control-sm">' +
      '<input id="p5-to" type="date" class="form-control form-control-sm" aria-label="Due to"></div></div></div>' +
      '<div class="d-flex flex-wrap gap-2 align-items-center mt-2">' +
      '<button type="button" class="btn btn-sm btn-outline-secondary" id="p5-clear">Clear filters</button>' +
      '<span class="small text-muted" id="p5-count" role="status"></span>' +
      '<span class="ms-auto d-flex gap-2">' +
      '<a class="btn btn-sm btn-outline-primary" href="/board/' + boardId + '/labels">Labels</a>' +
      (state.isManager ? '<a class="btn btn-sm btn-outline-primary" href="/board/' + boardId + '/activity">Activity</a>' +
        '<a class="btn btn-sm btn-outline-primary" href="/board/' + boardId + '/reports">Reports</a>' : '') +
      '<a class="btn btn-sm btn-outline-secondary" href="/notifications">Notifications</a></span></div>';
    const anchor = $('#columns-container');
    anchor.parentElement.insertBefore(bar, anchor);

    const bind = (sel, evt, fn) => $(sel, bar).addEventListener(evt, fn);
    bind('#p5-q', 'input', e => { filters.q = e.target.value; applyFilters(); });
    $$('.p5-pri', bar).forEach(cb => cb.addEventListener('change', () => {
      cb.checked ? filters.priorities.add(cb.value) : filters.priorities.delete(cb.value);
      applyFilters();
    }));
    bind('#p5-as', 'change', e => { filters.assignee = e.target.value; applyFilters(); });
    bind('#p5-lb', 'change', e => { filters.label = e.target.value; applyFilters(); });
    bind('#p5-from', 'change', e => { filters.from = e.target.value; applyFilters(); });
    bind('#p5-to', 'change', e => { filters.to = e.target.value; applyFilters(); });
    bind('#p5-clear', 'click', () => {
      Object.assign(filters, { q: '', assignee: '', label: '', from: '', to: '' });
      filters.priorities.clear();
      $$('input,select', bar).forEach(i => { if (i.type === 'checkbox') i.checked = false; else i.value = ''; });
      applyFilters();
    });
  }

  /* ---- FR-18: live sync ---- */
  async function softReload() {
    const res = await fetch(location.href, { credentials: 'same-origin' });
    if (!res.ok) return;
    const doc = new DOMParser().parseFromString(await res.text(), 'text/html');
    const fresh = $('#columns-container', doc);
    if (!fresh) return;
    $('#columns-container').innerHTML = fresh.innerHTML;
    $$('[data-column-color]').forEach(e => { e.style.borderTop = '4px solid ' + e.dataset.columnColor; });
    initDragDrop();
    await loadCards();
  }

  function initRealtime() {
    if (!socket) return;
    socket.on('connect', () => socket.emit('join_board', { board_id: boardId }));
    socket.on('card_moved', data => {
      if (data.origin === CLIENT_ID) return;
      const el = $$('.task-card').find(c => c.dataset.taskId === String(data.task_id));
      const col = $('.column-item[data-column-id="' + data.to_column_id + '"]');
      if (el && col) { el.dataset.version = data.version; placeCard(el, col); }
      else softReload();
    });
    socket.on('card_updated', data => { if (data.origin !== CLIENT_ID) loadCards(); });
    socket.on('board_changed', data => { if (data.origin !== CLIENT_ID) softReload(); });
  }

  let started = false; // declared before init() can run
  if (boardId !== null) {
    document.addEventListener('DOMContentLoaded', init, { once: true });
    if (document.readyState !== 'loading') init();
  }
  async function init() {
    if (started) return;
    started = true;
    if (!$('#columns-container')) return;
    await loadCards();
    buildToolbar();
    initDragDrop();
    applyFilters();
    initRealtime();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initBell);
  else initBell();
})();
