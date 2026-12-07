// NCAA player card: opens over the college player stats page or a team page when a player's name is clicked
// (or from a #player-<ESPN id> link, as the site search makes). The same card as the EuroLeague one
// (assets/playercard.js, same CSS): season averages, percentile ranks against Division I players of the same
// position, a game-by-game trend, a shot chart and the game log.
// Season totals come from data/players.js (window.CB_PLAYERS; the team page loads it on first use, from
// main[data-players]); games and shots from each of his teams' data/teams/<id>.js (window.CB_TEAM).
(function () {
  'use strict';
  const X = window.CB_SHARED;
  const main = document.getElementById('cb-players') || document.getElementById('cb-team');
  if (!X || !main) return;
  const NS = 'http://www.w3.org/2000/svg';
  const POS = { G: 'Guard', F: 'Forward', C: 'Center' };
  const POS_PL = { G: 'guards', F: 'forwards', C: 'centers' };
  const div = function (a, b) { return b ? a / b : NaN; };
  const f1 = function (v, d) { return isNaN(v) ? '–' : v.toFixed(d === undefined ? 1 : d).replace('-', '−'); };
  const sgn = function (v, d) { return isNaN(v) ? '–' : (v > 0 ? '+' : '') + f1(v, d); };
  function clock(m) { if (isNaN(m)) return '–'; const s = Math.round(m * 60); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); }
  function h(tag, cls, txt) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt !== undefined) e.textContent = txt;
    return e;
  }
  function el(tag, attrs, txt) {
    const e = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (txt !== undefined) e.textContent = txt;
    return e;
  }
  function pos(p) {  // ESPN's positions (G, F, C, and a few PG, SF, ...) as guard / forward / center
    p = String(p || '').toUpperCase();
    if (p === 'C') return 'C';
    const last = p.slice(-1);
    return last === 'G' || last === 'F' ? last : last === 'C' && p.length === 2 ? 'C' : '';
  }

  // ---------------------------------------------------------------- data
  // one script at a time: each team file sets window.CB_TEAM
  let chain = Promise.resolve();
  function script(src) {
    return new Promise(function (ok, fail) {
      const s = document.createElement('script');
      s.src = src; s.onload = ok; s.onerror = fail;
      document.head.appendChild(s);
    });
  }
  function players() {
    if (window.CB_PLAYERS) return Promise.resolve(window.CB_PLAYERS);
    return (chain = chain.catch(function () {}).then(function () {
      return window.CB_PLAYERS || script(main.getAttribute('data-players') || 'data/players.js')
        .then(function () { return window.CB_PLAYERS; });
    }));
  }
  const teams = {};
  function team(id) {
    if (teams[id]) return Promise.resolve(teams[id]);
    return (chain = chain.catch(function () {}).then(function () {
      if (teams[id]) return teams[id];
      if (window.CB_TEAM && window.CB_TEAM.id === id) return (teams[id] = window.CB_TEAM);
      return script('data/teams/' + id + '.js').then(function () {
        if (!window.CB_TEAM || window.CB_TEAM.id !== id) throw new Error('no team ' + id);
        return (teams[id] = window.CB_TEAM);
      });
    }));
  }

  // season totals of a player over his rows (a transfer has one row per team)
  let CI = null;
  function total(D, rows) {
    if (!CI) { CI = {}; D.cols.forEach(function (c, i) { CI[c] = i + 4; }); }
    const S = {};
    D.cols.forEach(function (c) {
      let sum = 0, any = false;
      rows.forEach(function (r) { const v = r[CI[c]]; if (v != null) { sum += v; any = true; } });
      S[c] = any ? sum : NaN;
    });
    S.g = S.games; S.min = S.minutes;
    S.reb = S.oreb + S.dreb; S.fgm = S.fg2m + S.fg3m; S.fga = S.fg2a + S.fg3a;
    return S;
  }
  // [key, label, value(S), decimals, higher is better, needs]
  const STATS = [
    ['pts', 'Points', function (S) { return div(S.pts, S.g); }],
    ['reb', 'Rebounds', function (S) { return div(S.reb, S.g); }],
    ['oreb', 'Off. rebounds', function (S) { return div(S.oreb, S.g); }],
    ['ast', 'Assists', function (S) { return div(S.ast, S.g); }],
    ['stl', 'Steals', function (S) { return div(S.stl, S.g); }],
    ['blk', 'Blocks', function (S) { return div(S.blk, S.g); }],
    ['tov', 'Turnovers', function (S) { return div(S.tov, S.g); }, 1, false],
    ['pir', 'PIR', function (S) { return div(S.pir, S.g); }],
    ['ts', 'TS%', function (S) { return 100 * div(S.pts, 2 * (S.fga + 0.44 * S.fta)); }, 1, true, function (S) { return S.fga >= 2 * S.g; }],
    ['fg3p', '3P%', function (S) { return 100 * div(S.fg3m, S.fg3a); }, 1, true, function (S) { return S.fg3a >= S.g; }],
    ['ftp', 'FT%', function (S) { return 100 * div(S.ftm, S.fta); }, 1, true, function (S) { return S.fta >= 15; }],
    ['ufgp', 'Unassisted %', function (S) { return 100 * div(S.fgm - S.a2m - S.a3m, S.fgm); }, 0, true, function (S) { return !isNaN(S.a2m) && S.fgm >= S.g; }],
    ['usg', 'USG%', function (S) { return 100 * div(S.usage_poss, S.team_usage_poss_on); }],
    ['asttov', 'AST/TOV', function (S) { return div(S.ast, S.tov); }, 2, true, function (S) { return S.ast + S.tov >= 10; }],
    ['ws40', 'WS per 40', function (S) { return 40 * div(S.ows + S.dws, S.min); }, 3, true, function (S) { return !isNaN(S.ows); }],
  ];

  // the comparison pool: players with a regular role (40% of the most games, 10+ minutes a game)
  let poolCache = null;
  function pool(D) {
    if (poolCache) return poolCache;
    const by = {};
    D.rows.forEach(function (r) { (by[r[0]] = by[r[0]] || []).push(r); });
    const all = Object.keys(by).map(function (id) { const S = total(D, by[id]); S.id = id; S.pos = pos(by[id][0][3]); return S; });
    const most = all.reduce(function (m, S) { return Math.max(m, S.g); }, 0);
    const out = all.filter(function (S) { return S.g >= Math.ceil(0.4 * most) && S.min / S.g >= 10; });
    out.minGames = Math.ceil(0.4 * most);
    return (poolCache = out);
  }
  function percentile(v, values, higher) {
    if (isNaN(v) || !values.length) return NaN;
    let below = 0, equal = 0;
    values.forEach(function (x) { if (higher ? x < v : x > v) below++; else if (x === v) equal++; });
    return 100 * (below + 0.5 * equal) / values.length;
  }

  // ---------------------------------------------------------------- dialog
  let dlg, state;
  function build() {
    dlg = h('dialog', 'pc');
    dlg.setAttribute('aria-labelledby', 'pc-name');
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });  // click outside the card
    dlg.addEventListener('close', function () {
      if (location.hash.indexOf('#player-') === 0) history.replaceState(null, '', location.pathname + location.search);
    });
    document.body.appendChild(dlg);
  }
  function message(name, text) {
    dlg.textContent = '';
    const card = h('div', 'pc-card');
    const head = h('div', 'pc-head');
    const n = h('h2', 'pc-name', name); n.id = 'pc-name';
    head.appendChild(n);
    head.appendChild(closeBtn());
    card.appendChild(head);
    card.appendChild(h('p', 'muted', text));
    dlg.appendChild(card);
  }
  function closeBtn() {
    const close = h('button', 'pc-close', '×');
    close.type = 'button'; close.setAttribute('aria-label', 'Close player card');
    close.addEventListener('click', function () { dlg.close(); });
    return close;
  }

  let opening = 0;
  function open(id, name) {
    id = String(id);
    if (!dlg) build();
    const ticket = ++opening;
    message(name || 'Player card', 'Loading…');
    if (!dlg.open) dlg.showModal();
    history.replaceState(null, '', '#player-' + encodeURIComponent(id));
    players().then(function (D) {
      const rows = D.rows.filter(function (r) { return String(r[0]) === id; });
      if (!rows.length) { message(name || 'Player card', 'He has not played for a Division I team this season.'); return; }
      return Promise.all(rows.map(function (r) { return team(D.teams[r[2]][0]); })).then(function (Ts) {
        if (ticket !== opening) return;
        state = { id: id, D: D, rows: rows, Ts: Ts, trend: 'pts', shots: 'zones' };
        gather();
        render();
        dlg.scrollTop = 0;
      });
    }).catch(function () {
      if (ticket === opening) message(name || 'Player card', 'This player card could not be loaded.');
    });
  }

  // his games and shots, from each team's file, in date order
  function gather() {
    const games = [], shots = [];
    state.Ts.forEach(function (T) {
      const pi = T.players.findIndex(function (p) { return String(p[0]) === state.id; });
      if (pi < 0) return;
      T.box.forEach(function (b) {
        if (b[1] !== pi) return;
        const g = T.games[b[0]];
        games.push({ date: g[0], opp: g[1], oppName: g[2], ha: g[3], us: g[4], them: g[5], won: g[4] > g[5], d1: g[8],
          type: g[7] ? g[7] : g[6], team: T.short, start: b[2], min: b[3], pts: b[4], fg2m: b[5], fg2a: b[6], fg3m: b[7],
          fg3a: b[8], ftm: b[9], fta: b[10], oreb: b[11], dreb: b[12], reb: b[11] + b[12], ast: b[13], stl: b[14], blk: b[15],
          tov: b[16], pf: b[17], pir: b[18], pm: b[19] });
      });
      X.unpack(T.shots).forEach(function (s) { if (s.p === pi) shots.push(s); });
    });
    games.sort(function (a, b) { return a.date < b.date ? -1 : a.date > b.date ? 1 : 0; });
    state.games = games; state.shotList = shots;
    state.league = state.Ts[0].league;
    state.hasPm = games.some(function (g) { return g.pm != null; });
  }

  function render() {
    const D = state.D, rows = state.rows;
    const S = total(D, rows);
    const p = pos(rows[0][3]);
    const teamNames = rows.map(function (r) { return D.teams[r[2]][1]; });
    const confs = rows.map(function (r) { return D.confs[D.teams[r[2]][2]]; }).filter(function (c, i, a) { return a.indexOf(c) === i; });
    dlg.textContent = '';
    const card = h('div', 'pc-card');
    dlg.appendChild(card);

    // head
    const head = h('div', 'pc-head');
    const title = h('div');
    const name = h('h2', 'pc-name', rows[0][1]); name.id = 'pc-name';
    title.appendChild(name);
    const bits = [teamNames.join(' / '), confs.join(' / ')];
    if (p) bits.push(POS[p]);
    bits.push(D.label);
    title.appendChild(h('p', 'meta', bits.join(' · ')));
    head.appendChild(title);
    head.appendChild(closeBtn());
    card.appendChild(head);

    // averages
    const tiles = h('div', 'tiles pc-tiles');
    const t = [['Games', String(S.g), S.starts + ' started'], ['Minutes', clock(S.min / S.g), 'per game'],
      ['Points', f1(S.pts / S.g), f1(40 * div(S.pts, S.min)) + ' per 40'], ['Rebounds', f1(S.reb / S.g), f1(S.oreb / S.g) + ' offensive'],
      ['Assists', f1(S.ast / S.g), f1(S.tov / S.g) + ' turnovers'],
      ['PIR', f1(S.pir / S.g), isNaN(S.plus_minus) ? 'per game' : sgn(S.plus_minus / S.g) + ' plus-minus'],
      ['TS%', f1(100 * div(S.pts, 2 * (S.fga + 0.44 * S.fta))), 'FG ' + S.fgm + '/' + S.fga],
      ['3P%', f1(100 * div(S.fg3m, S.fg3a)), S.fg3m + '/' + S.fg3a]];
    if (!isNaN(S.ows)) t.push(['Win shares', f1(S.ows + S.dws), f1(S.ows) + ' off, ' + f1(S.dws) + ' def']);
    if (!isNaN(S.rapm)) t.push(['RAPM', sgn(S.rapm), sgn(S.orapm) + ' off, ' + sgn(S.drapm) + ' def']);
    t.forEach(function (x) {
      const d = h('div', 'tile');
      d.appendChild(h('div', 'tile-label', x[0])); d.appendChild(h('div', 'tile-value', x[1])); d.appendChild(h('div', 'tile-sub', x[2]));
      tiles.appendChild(d);
    });
    card.appendChild(tiles);

    const grid = h('div', 'pc-grid');
    card.appendChild(grid);
    grid.appendChild(ranks(S, p));
    grid.appendChild(shotsBox());
    if (state.games.length) {
      card.appendChild(trend());
      card.appendChild(gameLog());
    }
  }

  // ---------------------------------------------------------------- percentile ranks
  function ranks(S, p) {
    const box = h('section', 'pc-sec');
    const all = pool(state.D);
    let peers = p ? all.filter(function (x) { return x.pos === p; }) : all;
    if (peers.length < 10) peers = all;
    const vs = peers === all ? 'all players' : POS_PL[p];
    box.appendChild(h('h3', '', 'Percentile ranks vs ' + vs));
    const qualifies = S.g >= all.minGames && S.min / S.g >= 10;
    const note = 'Against ' + peers.length.toLocaleString() + ' Division I ' + vs + ' with ' + all.minGames +
      '+ games and 10+ minutes a game this season. Per game, except the percentages. 100 = best.' +
      (qualifies ? '' : ' He has not reached that playing time, so read his ranks with care.');
    const list = h('div', 'pc-ranks');
    STATS.forEach(function (st) {
      const higher = st[4] !== false, d = st[3] === undefined ? 1 : st[3];
      const v = st[2](S);
      if (st[0] === 'ws40' && isNaN(v)) return;
      const ok = !st[5] || st[5](S);
      const vals = peers.filter(function (x) { return !st[5] || st[5](x); }).map(st[2]).filter(function (x) { return !isNaN(x); });
      const pc = ok ? percentile(v, vals, higher) : NaN;
      const row = h('div', 'pc-rank');
      row.appendChild(h('span', 'pc-rank-label', st[1]));
      const bar = h('span', 'pc-bar');
      const fill = h('span', pc >= 67 ? 'good' : pc < 33 ? 'bad' : '');
      fill.style.width = (isNaN(pc) ? 0 : Math.max(2, pc)) + '%';
      bar.appendChild(fill);
      row.appendChild(bar);
      row.appendChild(h('span', 'pc-rank-num', isNaN(pc) ? '–' : String(Math.round(pc))));
      row.appendChild(h('span', 'pc-rank-val muted', f1(v, d)));
      row.title = ok ? st[1] + ': ' + f1(v, d) + ', better than ' + Math.round(pc) + '% of ' + vs : st[1] + ': too few attempts to rank';
      list.appendChild(row);
    });
    box.appendChild(list);
    box.appendChild(h('p', 'muted pc-note', note));
    return box;
  }

  // ---------------------------------------------------------------- shot chart
  function shotsBox() {
    const box = h('section', 'pc-sec');
    const top = h('div', 'pc-sec-head');
    top.appendChild(h('h3', '', 'Shot chart'));
    const seg = h('div', 'seg'); seg.setAttribute('role', 'group'); seg.setAttribute('aria-label', 'Shot chart view');
    [['zones', 'Zones'], ['dots', 'Every shot']].forEach(function (v) {
      const b = h('button', '', v[1]); b.type = 'button'; b.setAttribute('aria-pressed', String(state.shots === v[0]));
      b.addEventListener('click', function () { state.shots = v[0]; box.replaceWith(shotsBox()); });
      seg.appendChild(b);
    });
    top.appendChild(seg);
    box.appendChild(top);
    const body = h('div', 'pc-court');
    box.appendChild(body);
    const list = state.shotList;
    if (!list.length) { body.textContent = 'No shots with court positions.'; return box; }
    const z = X.ZONES.map(function () { return { a: 0, m: 0 }; });
    let m = 0;
    list.forEach(function (s) { z[s.z].a++; z[s.z].m += s.m; m += s.m; });
    const c = X.court(list, z, state.shots, state.league, 'off');
    body.appendChild(c.svg);
    const legend = h('div', 'legend');
    legend.innerHTML = c.legend;
    body.appendChild(legend);
    body.appendChild(h('p', 'muted pc-note', list.length + ' field goal attempts with a location, ' + f1(100 * m / list.length) +
      '% made. Free throws are not shown. ESPN charts the location of most, not all, shots.'));
    return box;
  }

  // ---------------------------------------------------------------- trend
  function trend() {
    const TREND = [['pts', 'Points'], ['pir', 'PIR'], ['reb', 'Rebounds'], ['ast', 'Assists'], ['min', 'Minutes']];
    if (state.hasPm) TREND.push(['pm', 'Plus-minus']);
    const rows = state.games;
    const box = h('section', 'pc-sec');
    const top = h('div', 'pc-sec-head');
    top.appendChild(h('h3', '', 'Game by game'));
    const sel = h('select'); sel.setAttribute('aria-label', 'Stat');
    TREND.forEach(function (t) { const o = h('option', '', t[1]); o.value = t[0]; o.selected = t[0] === state.trend; sel.appendChild(o); });
    sel.addEventListener('change', function () { state.trend = sel.value; box.replaceWith(trend()); });
    top.appendChild(sel);
    box.appendChild(top);
    const k = state.trend;
    const vs = rows.map(function (r) { return r[k] == null ? 0 : r[k]; });
    const n = vs.length;
    const w = 720, ht = 220, ml = 40, mr = 12, mt = 12, mb = 28;
    const lo = Math.min(0, Math.min.apply(null, vs)), hi = Math.max(1, Math.max.apply(null, vs));
    const sx = function (i) { return ml + (n === 1 ? 0.5 : (i + 0.5) / n) * (w - ml - mr); };
    const sy = function (v) { return ht - mb - (v - lo) / (hi - lo) * (ht - mt - mb); };
    const s = el('svg', { class: 'chart', viewBox: '0 0 ' + w + ' ' + ht, role: 'img', 'aria-label': TREND.find(function (t) { return t[0] === k; })[1] + ' by game' });
    const step = Math.max(1, Math.ceil((hi - lo) / 5 / 5) * 5);
    for (let t = Math.ceil(lo / step) * step; t <= hi; t += step) {
      s.appendChild(el('line', { class: t === 0 ? 'zero' : 'grid', x1: ml, x2: w - mr, y1: sy(t), y2: sy(t) }));
      s.appendChild(el('text', { x: ml - 6, y: sy(t), 'text-anchor': 'end', dy: '0.32em' }, String(t)));
    }
    const bw = Math.max(2, Math.min(18, (w - ml - mr) / n * 0.6));
    const every = Math.ceil(n / 10);
    rows.forEach(function (r, i) {
      const v = vs[i];
      const m = el('g', { class: 'mark', tabindex: '0', 'data-tip': r.date + ' ' + (r.ha === 'A' ? 'at ' : 'vs ') + r.oppName + ' (' +
        (r.won ? 'W' : 'L') + ' ' + r.us + '–' + r.them + '): ' + (k === 'min' ? clock(v) : (k === 'pm' ? sgn(v, 0) : String(v))) });
      m.appendChild(el('rect', { class: 'hit', x: sx(i) - bw, y: mt, width: 2 * bw, height: ht - mt - mb }));
      m.appendChild(el('rect', { class: 'pc-gbar ' + (r.won ? 'w' : 'l'), x: sx(i) - bw / 2, y: Math.min(sy(0), sy(v)), width: bw,
        height: Math.max(1, Math.abs(sy(v) - sy(0))), rx: 2 }));
      s.appendChild(m);
      if (i % every === 0) s.appendChild(el('text', { x: sx(i), y: ht - mb + 16, 'text-anchor': 'middle' }, r.date.slice(5)));
    });
    if (n >= 5) {  // rolling 5-game average
      let d = '';
      for (let i = 4; i < n; i++) {
        const a = vs.slice(i - 4, i + 1).reduce(function (x, y) { return x + y; }, 0) / 5;
        d += (d ? ' L ' : 'M ') + sx(i).toFixed(1) + ' ' + sy(a).toFixed(1);
      }
      s.appendChild(el('path', { class: 'pc-roll', d: d }));
    }
    const avg = vs.reduce(function (x, y) { return x + y; }, 0) / n;
    s.appendChild(el('line', { class: 'ref', x1: ml, x2: w - mr, y1: sy(avg), y2: sy(avg) }));
    const wrap = h('div', 'chart-wrap'); wrap.appendChild(s); box.appendChild(wrap);
    box.appendChild(h('p', 'muted pc-note', 'Bars are the games he played, in date order: blue a win, red a loss. The line is the ' +
      'average of the last 5 games' + (n < 5 ? ' (from 5 games on)' : '') + '; the dashed line is his average, ' +
      (k === 'min' ? clock(avg) : f1(avg)) + '.'));
    return box;
  }

  // ---------------------------------------------------------------- game log
  function gameLog() {
    const box = h('section', 'pc-sec');
    box.appendChild(h('h3', '', 'Game log'));
    const wrap = h('div', 'table-wrap');
    const t = h('table', 'pc-log');
    const many = state.Ts.length > 1;
    const cols = ['Date', 'Opponent', 'Result', 'MIN', 'PTS', 'REB', 'AST', 'STL', 'BLK', 'TOV', '2P', '3P', 'FT', 'PIR'];
    if (state.hasPm) cols.push('+/−');
    const hr = t.createTHead().insertRow();
    cols.forEach(function (c, i) { const th = h('th', i > 2 ? 'num' : '', c); th.scope = 'col'; hr.appendChild(th); });
    const body = t.createTBody();
    state.games.slice().reverse().forEach(function (r) {
      const tr = body.insertRow();
      const cells = [r.date.slice(5), (r.ha === 'A' ? 'at ' : 'vs ') + r.oppName + (many ? ' (' + r.team + ')' : ''),
        (r.won ? 'W ' : 'L ') + r.us + '–' + r.them, clock(r.min), r.pts, r.reb, r.ast, r.stl, r.blk,
        r.tov, r.fg2m + '/' + r.fg2a, r.fg3m + '/' + r.fg3a, r.ftm + '/' + r.fta, r.pir];
      if (state.hasPm) cells.push(r.pm == null ? '–' : sgn(r.pm, 0));
      cells.forEach(function (c, i) {
        const td = tr.insertCell(); td.textContent = String(c);
        if (i > 2) td.className = 'num';
        if (i === 2) td.className = r.won ? 'up' : 'down';
      });
      tr.cells[0].title = r.date + (r.type ? ' · ' + r.type : '') + (r.ha === 'N' ? ' · neutral court' : '');
      if (r.start) tr.cells[3].title = 'Started';
    });
    wrap.appendChild(t); box.appendChild(wrap);
    return box;
  }

  // ---------------------------------------------------------------- wiring
  document.addEventListener('click', function (e) {
    const t = e.target.closest ? e.target.closest('.plink[data-pid]') : null;
    if (!t) return;
    e.preventDefault();
    open(t.getAttribute('data-pid'), t.textContent);
  });
  // a shared link to a card (#player-<id>) opens it, also when the hash changes on an open page (site search)
  function fromHash() {
    if (location.hash.indexOf('#player-') !== 0) return;
    if (dlg && dlg.open && state && location.hash === '#player-' + encodeURIComponent(state.id)) return;
    open(decodeURIComponent(location.hash.slice(8)));
  }
  fromHash();
  window.addEventListener('hashchange', fromHash);
})();
