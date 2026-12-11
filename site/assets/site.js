// Tooltips for chart marks (hover, keyboard focus, tap), click-to-sort tables and the light / dark switch.
(function () {
  const root = document.documentElement;
  const dark = window.matchMedia('(prefers-color-scheme: dark)');
  function isDark() {
    const t = root.getAttribute('data-theme');
    return t ? t === 'dark' : dark.matches;
  }
  const switches = document.querySelectorAll('.theme-switch');
  function sync() { switches.forEach(function (b) { b.setAttribute('aria-checked', isDark() ? 'true' : 'false'); }); }
  switches.forEach(function (b) {
    b.addEventListener('click', function () {
      const next = isDark() ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('elstats-theme', next); } catch (e) {}
      sync();
    });
  });
  if (dark.addEventListener) dark.addEventListener('change', sync);
  sync();

  // league picker (site name): go to the picked league's home page; coming back via the back
  // button, show this page's league again rather than the one picked before leaving
  document.querySelectorAll('.league-select').forEach(function (sel) {
    sel.addEventListener('change', function () { location.href = sel.value; });
    window.addEventListener('pageshow', function () {
      Array.from(sel.options).forEach(function (o) { if (o.defaultSelected) sel.value = o.value; });
    });
  });

  const tip = document.getElementById('tip');
  function show(el, x, y) {
    tip.textContent = el.getAttribute('data-tip');
    tip.hidden = false;
    const r = tip.getBoundingClientRect();
    let left = x + 14, top = y + 14;
    if (left + r.width > window.innerWidth - 8) left = x - r.width - 14;
    if (left < 8) left = 8;
    if (top + r.height > window.innerHeight - 8) top = y - r.height - 14;
    tip.style.left = left + 'px'; tip.style.top = top + 'px';
  }
  function hide() { if (tip) tip.hidden = true; }
  if (tip) {
    // delegated, so marks drawn later by page scripts get tooltips too
    const target = function (e) { return e.target.closest ? e.target.closest('[data-tip]') : null; };
    document.addEventListener('pointermove', function (e) {
      const el = target(e);
      if (el) show(el, e.clientX, e.clientY); else hide();
    });
    document.addEventListener('focusin', function (e) {
      const el = target(e);
      if (!el) return;
      const b = el.getBoundingClientRect(); show(el, b.left + b.width / 2, b.top + b.height / 2);
    });
    document.addEventListener('focusout', hide);
    window.addEventListener('scroll', hide, { passive: true });
  }

  function value(td) {
    const t = td.textContent.trim().replace('\u2212', '-').replace('%', '');
    if (t === '' || t === '\u2013') return null;
    const m = t.match(/^[-+]?\d+(\.\d+)?/);
    return m && /^[-+]?[\d.]+(\u2013\d+)?$/.test(t.split(' ')[0]) ? parseFloat(m[0]) : t.toLowerCase();
  }
  document.querySelectorAll('table.sortable').forEach(function (table) {
    const ths = table.querySelectorAll('th');
    ths.forEach(function (th, i) {
      th.tabIndex = 0;
      function sort() {
        const desc = th.getAttribute('aria-sort') !== 'descending';
        ths.forEach(function (h) { h.removeAttribute('aria-sort'); });
        th.setAttribute('aria-sort', desc ? 'descending' : 'ascending');
        const body = table.tBodies[0];
        const rows = Array.from(body.rows);
        rows.sort(function (a, b) {
          const x = value(a.cells[i]), y = value(b.cells[i]);
          if (x === null) return 1; if (y === null) return -1;
          const c = (typeof x === 'number' && typeof y === 'number') ? x - y : String(x).localeCompare(String(y));
          return desc ? -c : c;
        });
        rows.forEach(function (r) { body.appendChild(r); });
      }
      th.addEventListener('click', sort);
      th.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); sort(); } });
    });
  });
})();
// Site-wide search: the button in the site bar (or the / key) opens a dialog; the index of every
// team and player (assets/search-index.js, see elstats/search.py) loads the first time it opens.
(function () {
  const btn = document.querySelector('.search-btn');
  if (!btn) return;
  const root = btn.getAttribute('data-root') || '';
  const label = btn.getAttribute('data-label') || 'Search players and teams';
  let dlg, input, list, status, hits = [], active = -1, loading = false;
  function fold(s) { return s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function build() {
    dlg = el('dialog', 'search-dlg');
    dlg.setAttribute('aria-label', label);
    const box = el('div', 'search-box');
    input = el('input');
    input.type = 'search'; input.placeholder = label; input.autocomplete = 'off';
    input.setAttribute('role', 'combobox'); input.setAttribute('aria-controls', 'search-results');
    input.setAttribute('aria-expanded', 'true'); input.setAttribute('aria-label', label);
    const close = el('button', 'search-close', 'Esc'); close.type = 'button'; close.setAttribute('aria-label', 'Close search');
    close.addEventListener('click', function () { dlg.close(); });
    box.appendChild(input); box.appendChild(close);
    list = el('ul', 'search-results'); list.id = 'search-results'; list.setAttribute('role', 'listbox');
    status = el('p', 'search-status muted'); status.setAttribute('aria-live', 'polite');
    dlg.appendChild(box); dlg.appendChild(list); dlg.appendChild(status);
    document.body.appendChild(dlg);
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });  // click on the backdrop
    input.addEventListener('input', run);
    input.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (hits.length) mark((active + (e.key === 'ArrowDown' ? 1 : hits.length - 1)) % hits.length);
      } else if (e.key === 'Enter' && hits.length) {
        e.preventDefault();
        location.href = hits[Math.max(active, 0)].href;
      }
    });
  }
  function load(done) {
    if (window.EL_SEARCH) { done(); return; }
    if (loading) return;
    loading = true;
    status.textContent = 'Loading\u2026';
    const s = document.createElement('script');
    s.src = btn.getAttribute('data-index');
    s.onload = function () { loading = false; done(); };
    s.onerror = function () { loading = false; status.textContent = 'Search is not available right now.'; };
    document.head.appendChild(s);
  }
  let items = null;
  function index() {
    if (items) return items;
    const X = window.EL_SEARCH, seasons = X.seasons;
    // where results link to, from data-root: EuroLeague pages by default, the NCAA index brings its own
    const U = X.urls || { team: '{s}/team-{c}.html', player: '{s}/players.html#player-{p}' };
    const url = function (tpl, s, k, v) { return root + tpl.replace('{s}', s).replace('{' + k + '}', encodeURIComponent(v)); };
    items = [];
    X.teams.forEach(function (t) {
      const s = seasons[t[3]];
      items.push({ kind: 'Team', name: t[2] === t[1] ? t[1] : t[1] + ' \u00b7 ' + t[2], key: fold(t[1] + ' ' + t[2] + ' ' + t[0]),
        meta: t[3] ? 'Last in ' + s[1] : s[1], href: url(U.team, s[0], 'c', t[0]), rank: 0, season: t[3] });
    });
    X.players.forEach(function (p) {
      const s = seasons[p[2]];
      items.push({ kind: 'Player', name: p[0], key: fold(p[0]), meta: p[3] + ' \u00b7 ' + s[1] + (p[4] > 1 ? ' \u00b7 ' + p[4] + ' seasons' : ''),
        href: url(U.player, s[0], 'p', p[1]), rank: 1, season: p[2] });
    });
    return items;
  }
  function score(it, q, words) {
    // every typed word must start a word of the name; the whole query starting the name ranks first
    const parts = it.key.split(/[^a-z0-9]+/);
    for (let i = 0; i < words.length; i++) {
      if (!parts.some(function (w) { return w.indexOf(words[i]) === 0; })) return -1;
    }
    return (it.key.indexOf(q) === 0 ? 0 : 10) + it.rank * 2 + it.season;
  }
  function run() {
    if (!window.EL_SEARCH) { load(run); return; }
    const q = fold(input.value.trim());
    list.textContent = '';
    hits = []; active = -1;
    if (!q) { status.textContent = 'Type a player or team name.'; return; }
    const words = q.split(/[^a-z0-9]+/).filter(Boolean);
    const found = [];
    index().forEach(function (it) { const s = score(it, q, words); if (s >= 0) found.push([s, it]); });
    found.sort(function (a, b) { return a[0] - b[0] || a[1].name.localeCompare(b[1].name); });
    found.slice(0, 12).forEach(function (f, i) {
      const it = f[1];
      const li = el('li'); li.setAttribute('role', 'option'); li.id = 'search-hit-' + i;
      const a = el('a'); a.href = it.href; a.tabIndex = -1;
      a.appendChild(el('span', 'search-kind', it.kind));
      a.appendChild(el('span', 'search-name', it.name));
      a.appendChild(el('span', 'search-meta', it.meta));
      a.addEventListener('mousemove', function () { mark(i); });
      a.addEventListener('click', function () { if (a.pathname === location.pathname) dlg.close(); });
      li.appendChild(a); list.appendChild(li);
      hits.push(a);
    });
    status.textContent = found.length ? (found.length > 12 ? 'Top 12 of ' + found.length + ' matches' : '') : 'No players or teams match.';
    if (hits.length) mark(0);
  }
  function mark(i) {
    if (active >= 0 && hits[active]) hits[active].parentNode.removeAttribute('aria-selected');
    active = i;
    hits[i].parentNode.setAttribute('aria-selected', 'true');
    input.setAttribute('aria-activedescendant', hits[i].parentNode.id);
    hits[i].scrollIntoView({ block: 'nearest' });
  }
  function open() {
    if (!dlg) build();
    if (!dlg.open) dlg.showModal();
    input.select();
    run();
  }
  btn.addEventListener('click', open);
  document.addEventListener('keydown', function (e) {
    const t = e.target, typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
    if (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); open(); }
  });
})();

// Narrow screens: the tab row scrolls sideways. Fade its cut edge and bring the current tab into view.
(function () {
  const tabs = document.querySelector('.tabs');
  if (!tabs) return;
  const cur = tabs.querySelector('a[aria-current="page"]');
  function fit() {
    const over = tabs.scrollWidth > tabs.clientWidth + 1;
    tabs.classList.toggle('overflow', over);
    tabs.classList.toggle('at-end', tabs.scrollLeft + tabs.clientWidth >= tabs.scrollWidth - 2);
    return over;
  }
  if (fit() && cur) {
    const t = tabs.getBoundingClientRect(), c = cur.getBoundingClientRect();
    if (c.left < t.left || c.right > t.right - 28) tabs.scrollLeft += c.left - t.left - (t.width - c.width) / 2;
  }
  fit();
  tabs.addEventListener('scroll', fit, { passive: true });
  window.addEventListener('resize', fit);
})();

// Two-handle range slider (the rounds filter on the team and player stats pages):
// ELRange(box, onChange, fmt) fills the box; .bounds(min, max) sets the ends and selects them all,
// .lo / .hi give the picked range, .full() says whether it covers every value.
window.ELRange = function (box, onChange, fmt) {
  fmt = fmt || String;
  box.classList.add('range');
  box.innerHTML = '<span class="range-name">Rounds</span><span class="range-val"></span>' +
    '<span class="range-track"><span class="range-fill"></span>' +
    '<input type="range" step="1" aria-label="From round"><input type="range" step="1" aria-label="To round"></span>';
  const val = box.querySelector('.range-val'), fill = box.querySelector('.range-fill');
  const ins = box.querySelectorAll('input'), lo = ins[0], hi = ins[1];
  const R = { min: 1, max: 1, lo: 1, hi: 1 };
  function draw() {
    const span = R.max - R.min || 1;
    fill.style.left = 'calc(8px + ' + (R.lo - R.min) / span + ' * (100% - 16px))';
    fill.style.right = 'calc(8px + ' + (R.max - R.hi) / span + ' * (100% - 16px))';
    val.textContent = R.lo === R.hi ? fmt(R.lo) : fmt(R.lo) + '–' + fmt(R.hi);
    lo.style.zIndex = R.lo > R.min + (R.max - R.min) / 2 ? 3 : 1;  // the low thumb stays reachable at the far end
    lo.setAttribute('aria-valuetext', 'Round ' + fmt(R.lo));
    hi.setAttribute('aria-valuetext', 'Round ' + fmt(R.hi));
  }
  function pick(e) {
    let a = +lo.value, b = +hi.value;
    if (a > b) { if (e.target === lo) a = b; else b = a; lo.value = a; hi.value = b; }
    if (a === R.lo && b === R.hi) return;
    R.lo = a; R.hi = b; draw(); onChange();
  }
  lo.addEventListener('input', pick); hi.addEventListener('input', pick);
  R.bounds = function (min, max) {
    R.min = R.lo = min; R.max = R.hi = max;
    [lo, hi].forEach(function (i) { i.min = min; i.max = max; });
    lo.value = min; hi.value = max;
    box.hidden = max <= min;  // nothing to pick from a single round
    draw();
  };
  R.full = function () { return R.lo === R.min && R.hi === R.max; };
  R.text = function () { return 'Rounds ' + val.textContent; };
  return R;
};
// Tour video (assets/tour.mp4): opens by itself on the first visit to any page, with a Skip button;
// the Tour button in the site bar plays it again. "Seen" is kept in localStorage.
(function () {
  const bar = document.querySelector('.site-bar');
  const css = document.querySelector('link[href*="assets/site.css"]');
  if (!bar || !css) return;
  const base = css.href.replace(/site\.css.*$/, '');
  const KEY = 'rnr-tour-seen';
  let dlg, video, skip;
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function build() {
    dlg = el('dialog', 'tour-dlg');
    dlg.setAttribute('aria-labelledby', 'tour-title');
    const head = el('div', 'tour-head');
    const h = el('h2', null, 'Welcome to Read n React'); h.id = 'tour-title';
    head.appendChild(h);
    head.appendChild(el('p', null, 'A 3-minute tour of the site'));
    video = el('video');
    video.src = base + 'tour.mp4';
    video.poster = base + 'tour.jpg';
    video.controls = true; video.muted = true; video.playsInline = true; video.preload = 'metadata';
    video.setAttribute('playsinline', '');
    const foot = el('div', 'tour-foot');
    skip = el('button', null, 'Skip'); skip.type = 'button';
    foot.appendChild(skip);
    dlg.appendChild(head); dlg.appendChild(video); dlg.appendChild(foot);
    document.body.appendChild(dlg);
    skip.addEventListener('click', function () { dlg.close(); });
    video.addEventListener('ended', function () { skip.textContent = 'Start exploring'; });
    dlg.addEventListener('close', function () { video.pause(); });
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });  // click on the backdrop
  }
  function open() {
    if (!dlg) build();
    skip.textContent = 'Skip';
    try { video.currentTime = 0; } catch (e) {}
    dlg.showModal();
    const p = video.play(); if (p && p.catch) p.catch(function () {});
    skip.focus();
    try { localStorage.setItem(KEY, '1'); } catch (e) {}
  }
  const btn = el('button', 'tour-btn');
  btn.type = 'button'; btn.title = 'Watch the site tour'; btn.setAttribute('aria-label', 'Watch the site tour');
  btn.innerHTML = '<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path d="M4 2.5v11l9-5.5z" fill="currentColor"/></svg><span class="tour-label">Tour</span>';
  btn.addEventListener('click', open);
  bar.insertBefore(btn, bar.querySelector('.search-btn') || bar.querySelector('.theme-switch'));
  let seen = true;
  try { seen = localStorage.getItem(KEY) === '1'; } catch (e) {}  // no storage: never pop up on its own
  if (!seen && !navigator.webdriver) open();
})();
