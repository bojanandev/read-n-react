// College basketball pages (elstats/college_site.py): the player stats table (data/players.js, window.CB_PLAYERS)
// and the team page (team.html?t=<ESPN team id> loads data/teams/<id>.js, window.CB_TEAM): tiles, roster,
// four factors, shot chart (zones or every shot, taken or allowed, by player) and the game log.
(function () {
  'use strict';
  const $ = function (id) { return document.getElementById(id); };
  const NS = 'http://www.w3.org/2000/svg';
  function el(tag, attrs, text) {
    const e = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text != null) e.textContent = text;
    return e;
  }
  function sv(tag, attrs, text) {
    const e = document.createElementNS(NS, tag);
    if (attrs) Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text != null) e.textContent = text;
    return e;
  }
  function fmt(v, d) { return v == null ? '–' : Number(v).toFixed(d == null ? 1 : d); }
  function signed(v, d) { return v == null ? '–' : (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(d == null ? 1 : d); }

  // Sortable table from column specs: {h: header, v: row -> sort value, f: row -> text or node, num: bool, tip}
  function table(tbl, cols, rows, opts) {
    opts = opts || {};
    let key = opts.sort != null ? opts.sort : -1, desc = opts.desc !== false, limit = opts.limit || 0;
    function draw() {
      tbl.textContent = '';
      const thead = el('thead'), tr = el('tr');
      cols.forEach(function (c, i) {
        const th = el('th', c.num ? { class: 'num' } : null, c.h);
        if (c.tip) th.title = c.tip;
        th.tabIndex = 0;
        if (i === key) th.setAttribute('aria-sort', desc ? 'descending' : 'ascending');
        function go() { if (key === i) desc = !desc; else { key = i; desc = c.num !== false && !c.text; } draw(); }
        th.addEventListener('click', go);
        th.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
        tr.appendChild(th);
      });
      thead.appendChild(tr); tbl.appendChild(thead);
      let list = rows.slice();
      if (key >= 0) {
        const v = cols[key].v;
        list.sort(function (a, b) {
          const x = v(a), y = v(b);
          if (x == null) return 1; if (y == null) return -1;
          const c = typeof x === 'number' ? x - y : String(x).localeCompare(String(y));
          return desc ? -c : c;
        });
      }
      if (limit) list = list.slice(0, limit);
      const tb = el('tbody');
      list.forEach(function (r) {
        const row = el('tr');
        if (opts.rowAttrs) opts.rowAttrs(row, r);
        cols.forEach(function (c) {
          const td = el('td', c.num ? { class: 'num' } : null);
          const out = c.f ? c.f(r) : c.v(r);
          if (out instanceof Node) td.appendChild(out); else td.textContent = out == null ? '–' : out;
          row.appendChild(td);
        });
        tb.appendChild(row);
      });
      tbl.appendChild(tb);
      if (opts.after) opts.after(list.length);
    }
    draw();
    return { redraw: function (newRows, newLimit) { if (newRows) rows = newRows; if (newLimit != null) limit = newLimit; draw(); } };
  }

  // ------------------------------------------------------------------ player stats page
  function playersPage() {
    const D = window.CB_PLAYERS;
    if (!D) return;
    const ci = {};
    D.cols.forEach(function (c, i) { ci[c] = i + 4; });
    const g = function (c) { return function (r) { return r[ci[c]]; }; };
    const team = function (r) { return D.teams[r[2]]; };
    const conf = $('f-conf'), tsel = $('f-team');
    D.confs.forEach(function (c, i) { conf.appendChild(el('option', { value: i }, c)); });
    function teamOptions() {
      const c = +conf.value;
      tsel.textContent = '';
      tsel.appendChild(el('option', { value: -1 }, 'All teams'));
      D.teams.forEach(function (t, i) { if (c < 0 || t[2] === c) tsel.appendChild(el('option', { value: i }, t[1])); });
    }
    teamOptions();
    const cols = [
      { h: 'Player', v: function (r) { return r[1]; }, text: true },
      { h: 'Team', v: function (r) { return team(r)[1]; }, text: true,
        f: function (r) { return el('a', { href: 'team.html?t=' + team(r)[0] }, team(r)[1]); } },
      { h: 'Conf', v: function (r) { return D.confs[team(r)[2]]; }, text: true },
      { h: 'Pos', v: function (r) { return r[3]; }, text: true },
      { h: 'G', v: g('games'), num: true, f: function (r) { return r[ci.games]; } },
      { h: 'MPG', v: g('minutes_pg'), num: true, f: function (r) { return fmt(r[ci.minutes_pg]); } },
      { h: 'PPG', v: g('pts_pg'), num: true, f: function (r) { return fmt(r[ci.pts_pg]); } },
      { h: 'RPG', v: g('reb_pg'), num: true, f: function (r) { return fmt(r[ci.reb_pg]); } },
      { h: 'APG', v: g('ast_pg'), num: true, f: function (r) { return fmt(r[ci.ast_pg]); } },
      { h: 'SPG', v: g('stl_pg'), num: true, f: function (r) { return fmt(r[ci.stl_pg]); } },
      { h: 'BPG', v: g('blk_pg'), num: true, f: function (r) { return fmt(r[ci.blk_pg]); } },
      { h: 'FG%', v: g('fg_pct'), num: true, f: function (r) { return fmt(r[ci.fg_pct]); } },
      { h: '3PM', v: g('fg3m'), num: true, f: function (r) { return fmt(r[ci.fg3m], 0); } },
      { h: '3P%', v: g('fg3_pct'), num: true, f: function (r) { return fmt(r[ci.fg3_pct]); } },
      { h: 'FT%', v: g('ft_pct'), num: true, f: function (r) { return fmt(r[ci.ft_pct]); } },
      { h: 'TS%', v: g('ts_pct'), num: true, f: function (r) { return fmt(r[ci.ts_pct]); }, tip: 'True shooting %' },
      { h: 'USG%', v: g('usg_pct'), num: true, f: function (r) { return fmt(r[ci.usg_pct]); }, tip: 'Usage rate' },
      { h: 'TOV%', v: g('tov_pct'), num: true, f: function (r) { return fmt(r[ci.tov_pct]); }, tip: 'Turnovers per possession used' },
      { h: 'Pts/40', v: g('pts_per40'), num: true, f: function (r) { return fmt(r[ci.pts_per40]); } },
      { h: 'Eff', v: g('pir_pg'), num: true, f: function (r) { return fmt(r[ci.pir_pg]); }, tip: 'Efficiency per game' },
      { h: '+/-', v: g('plus_minus_pg'), num: true, f: function (r) { return signed(r[ci.plus_minus_pg]); }, tip: 'On-court margin per game' },
    ];
    let limit = 100;
    function filtered() {
      const c = +conf.value, t = +tsel.value, mg = +$('f-games').value || 0, mm = +$('f-min').value || 0;
      const q = $('f-name').value.trim().toLowerCase();
      return D.rows.filter(function (r) {
        return (c < 0 || team(r)[2] === c) && (t < 0 || r[2] === t) && r[ci.games] >= mg && (r[ci.minutes_pg] || 0) >= mm
          && (!q || r[1].toLowerCase().indexOf(q) >= 0);
      });
    }
    let rows = filtered();
    const tbl = table($('player-table'), cols, rows, {
      sort: 6, limit: limit, after: function (shown) {
        $('count').textContent = rows.length.toLocaleString() + ' players' + (shown < rows.length ? ', showing ' + shown : '');
        $('more').hidden = shown >= rows.length;
      } });
    function run() { limit = 100; rows = filtered(); tbl.redraw(rows, limit); }
    conf.addEventListener('change', function () { teamOptions(); run(); });
    tsel.addEventListener('change', run);
    ['f-games', 'f-min', 'f-name'].forEach(function (id) { $(id).addEventListener('input', run); });
    $('more').addEventListener('click', function () { limit += 200; tbl.redraw(null, limit); });
  }

  // ------------------------------------------------------------------ team page
  const ZONES = ['Rim', 'Paint', 'Mid-range', 'Corner 3', 'Above the break 3'];
  const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
  function unpack(s) {
    const out = [];
    for (let i = 0; i + 3 < s.length; i += 4) {
      const fl = B64.indexOf(s[i + 2]);
      out.push({ x: B64.indexOf(s[i]), y: B64.indexOf(s[i + 1]) - 6, m: fl & 1, three: (fl >> 1) & 1, z: fl >> 2,
        p: B64.indexOf(s[i + 3]) });
    }
    return out;
  }

  function teamPage() {
    const id = new URLSearchParams(location.search).get('t');
    if (!id || !/^\d+$/.test(id)) return;
    const s = document.createElement('script');
    s.src = 'data/teams/' + id + '.js';
    s.onload = function () { if (window.CB_TEAM) drawTeam(window.CB_TEAM); };
    s.onerror = function () {
      $('team-head').querySelector('.meta').textContent = 'No data for this team in this season. Pick another team below.';
    };
    document.head.appendChild(s);
    // the season picker keeps the team
    const pick = $('season-pick');
    Array.prototype.forEach.call(pick.options, function (o) { o.value = o.value + '?t=' + id; });
  }

  function drawTeam(T) {
    document.title = T.short + ' · College basketball ' + T.label;
    const head = $('team-head');
    head.textContent = '';
    const h1 = el('h1', { class: 'team-title' });
    [['crest crest-light', T.logo[0]], ['crest crest-dark', T.logo[1]]].forEach(function (l) {
      if (l[1]) h1.appendChild(el('img', { class: l[0], src: l[1], alt: '' }));
    });
    h1.appendChild(document.createTextNode(T.name + ' ' + T.label));
    head.appendChild(h1);
    head.appendChild(el('p', { class: 'meta' }, T.conf + ' · ' + T.rec[0] + '–' + T.rec[1] + ' overall, '
      + T.rec[2] + '–' + T.rec[3] + ' in conference · adjusted rank ' + T.rank.adj_net + ' of ' + T.teams));
    $('team-list').hidden = true;
    $('team-body').hidden = false;

    // tiles
    const tiles = $('tiles');
    [['Adj margin', signed(T.rat.adj_net), 'adj_net'], ['Adj offence', fmt(T.rat.adj_ortg), 'adj_ortg'],
     ['Adj defence', fmt(T.rat.adj_drtg), 'adj_drtg'], ['Pace', fmt(T.rat.pace), 'pace'],
     ['Schedule', signed(T.rat.sos), 'sos']].forEach(function (t) {
      const d = el('div', { class: 'tile' });
      d.appendChild(el('div', { class: 'tile-label' }, t[0]));
      d.appendChild(el('div', { class: 'tile-value' }, t[1]));
      d.appendChild(el('div', { class: 'tile-sub' }, 'rank ' + T.rank[t[2]] + ' of ' + T.teams));
      tiles.appendChild(d);
    });

    // four factors after the tiles
    const ff = el('section', { id: 'factors' });
    ff.appendChild(el('h2', null, 'Four factors'));
    const wrap = el('div', { class: 'table-wrap' }), tf = el('table');
    tf.innerHTML = '<thead><tr><th></th><th class="num">Offence</th><th class="num">Rank</th><th class="num">Defence</th>'
      + '<th class="num">Rank</th></tr></thead>';
    const tb = el('tbody');
    [['Effective FG%', 'efg_pct', 'opp_efg_pct'], ['Turnover %', 'tov_pct', 'opp_tov_pct'],
     ['Offensive rebound %', 'oreb_pct', null], ['Defensive rebound %', null, 'dreb_pct'],
     ['Free-throw rate', 'ft_rate', 'opp_ft_rate'], ['Three-point attempt rate', 'fg3a_rate', null]].forEach(function (f) {
      const tr = el('tr');
      tr.appendChild(el('td', null, f[0]));
      [f[1], f[2]].forEach(function (k) {
        tr.appendChild(el('td', { class: 'num' }, k ? fmt(T.rat[k]) : ''));
        tr.appendChild(el('td', { class: 'num muted' }, k ? String(T.rank[k]) : ''));
      });
      tb.appendChild(tr);
    });
    tf.appendChild(tb); wrap.appendChild(tf); ff.appendChild(wrap);
    $('roster').parentNode.insertBefore(ff, $('roster'));

    // roster
    const P = T.players;
    const sel = { p: -1 };
    const rcols = [
      { h: 'Player', v: function (r) { return r[1]; }, text: true },
      { h: 'Pos', v: function (r) { return r[2]; }, text: true },
      { h: 'G', v: function (r) { return r[3]; }, num: true },
      { h: 'GS', v: function (r) { return r[4]; }, num: true },
      { h: 'MPG', v: function (r) { return r[5]; }, num: true, f: function (r) { return fmt(r[5]); } },
      { h: 'PPG', v: function (r) { return r[6]; }, num: true, f: function (r) { return fmt(r[6]); } },
      { h: 'RPG', v: function (r) { return r[7]; }, num: true, f: function (r) { return fmt(r[7]); } },
      { h: 'APG', v: function (r) { return r[8]; }, num: true, f: function (r) { return fmt(r[8]); } },
      { h: 'SPG', v: function (r) { return r[9]; }, num: true, f: function (r) { return fmt(r[9]); } },
      { h: 'BPG', v: function (r) { return r[10]; }, num: true, f: function (r) { return fmt(r[10]); } },
      { h: 'FG%', v: function (r) { return r[11]; }, num: true, f: function (r) { return fmt(r[11]); } },
      { h: '3PM–3PA', v: function (r) { return r[12]; }, num: true, f: function (r) { return r[12] + '–' + r[13]; } },
      { h: '3P%', v: function (r) { return r[14]; }, num: true, f: function (r) { return fmt(r[14]); } },
      { h: 'FT%', v: function (r) { return r[15]; }, num: true, f: function (r) { return fmt(r[15]); } },
      { h: 'TS%', v: function (r) { return r[16]; }, num: true, f: function (r) { return fmt(r[16]); } },
      { h: 'USG%', v: function (r) { return r[17]; }, num: true, f: function (r) { return fmt(r[17]); } },
      { h: '+/-', v: function (r) { return r[18]; }, num: true, f: function (r) { return signed(r[18]); }, tip: 'On-court margin per game' },
    ];
    const rtable = table($('roster-table'), rcols, P, {
      sort: 4,
      rowAttrs: function (tr, r) {
        const i = P.indexOf(r);
        tr.className = 'pick' + (sel.p === i ? ' sel' : '');
        tr.title = 'Show ' + r[1] + '’s shots';
        tr.addEventListener('click', function () {
          pickPlayer(sel.p === i ? -1 : i);
          $('shots').scrollIntoView({ behavior: 'smooth', block: 'start' });
        });
      } });

    // shot chart
    const own = unpack(T.shots), allowed = unpack(T.allowed);
    const fp = $('f-player');
    P.forEach(function (r, i) { fp.appendChild(el('option', { value: i }, r[1])); });
    const state = { side: 'off', view: 'zones' };
    function pickPlayer(i) {
      sel.p = i; fp.value = String(i);
      if (i >= 0 && state.side !== 'off') setSide('off');
      rtable.redraw(); chart();
    }
    fp.addEventListener('change', function () { pickPlayer(+fp.value); });
    function setSide(s) {
      state.side = s;
      $('side-seg').querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.side === s ? 'true' : 'false'); });
      $('player-wrap').hidden = s !== 'off';
    }
    $('side-seg').querySelectorAll('button').forEach(function (b) {
      b.addEventListener('click', function () { setSide(b.dataset.side); if (b.dataset.side === 'def') { sel.p = -1; fp.value = '-1'; rtable.redraw(); } chart(); });
    });
    $('view-seg').querySelectorAll('button').forEach(function (b) {
      b.addEventListener('click', function () {
        state.view = b.dataset.view;
        $('view-seg').querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
        chart();
      });
    });

    function chart() {
      let list = state.side === 'off' ? own : allowed;
      if (state.side === 'off' && sel.p >= 0) list = list.filter(function (s) { return s.p === sel.p; });
      const z = ZONES.map(function () { return { a: 0, m: 0, pts: 0 }; });
      list.forEach(function (s) { const q = z[s.z]; q.a++; q.m += s.m; q.pts += s.m * (s.three ? 3 : 2); });
      const n = list.length;
      const who = state.side === 'off' ? (sel.p >= 0 ? P[sel.p][1] : T.short) : 'Opponents vs ' + T.short;
      const made = list.reduce(function (a, s) { return a + s.m; }, 0);
      $('caption').textContent = who + ': ' + n.toLocaleString() + ' field-goal attempts with a location, '
        + (n ? (100 * made / n).toFixed(1) : '–') + '% made. ' + (state.view === 'zones'
        ? 'Colour: FG% against the Division I average in the zone.' : 'Filled: made, ring: missed.');
      if (T.fga && T.located < 0.9 * T.fga) {
        $('caption').textContent += ' ESPN has shot locations for ' + (100 * T.located / T.fga).toFixed(0)
          + '% of ' + T.short + '\u2019s attempts this season (only some games are charted), so this is a sample.';
      }
      drawCourt(list, z, n);
      zoneTable(z, n);
    }

    function heat(diff) {  // percentage points vs D-I average
      if (state.side === 'def') diff = -diff;  // for shots allowed, lower is better
      return diff <= -6 ? 'cm2' : diff <= -2 ? 'cm1' : diff < 2 ? 'c0' : diff < 6 ? 'cp1' : 'cp2';
    }

    const K = 30;  // svg units per foot
    const Y0 = 2;  // feet shown behind the baseline
    function px(x) { return x * K; }
    function py(y) { return (y + Y0) * K; }
    function drawCourt(list, z, n) {
      const svg = sv('svg', { class: 'chart court', viewBox: '0 0 ' + 50 * K + ' ' + 36 * K, role: 'img',
        'aria-label': 'Half-court shot chart' });
      const g = sv('g', { class: 'court-lines' });
      const hx = 25, hy = 5.25, r3 = 22.146, cx = 21.65, cy = hy + Math.sqrt(r3 * r3 - cx * cx);
      g.appendChild(sv('rect', { x: px(0), y: py(0), width: px(50), height: 34 * K }));
      g.appendChild(sv('rect', { x: px(19), y: py(0), width: px(12), height: 19 * K }));
      g.appendChild(sv('circle', { cx: px(25), cy: py(19), r: 6 * K }));
      g.appendChild(sv('circle', { cx: px(hx), cy: py(hy), r: 0.75 * K }));
      g.appendChild(sv('line', { x1: px(22), y1: py(4), x2: px(28), y2: py(4) }));
      g.appendChild(sv('path', { d: 'M' + px(hx - 4) + ' ' + py(hy) + ' A' + 4 * K + ' ' + 4 * K + ' 0 0 0 ' + px(hx + 4) + ' ' + py(hy) }));
      g.appendChild(sv('path', { d: 'M' + px(hx - cx) + ' ' + py(0) + ' L' + px(hx - cx) + ' ' + py(cy)
        + ' A' + r3 * K + ' ' + r3 * K + ' 0 0 0 ' + px(hx + cx) + ' ' + py(cy) + ' L' + px(hx + cx) + ' ' + py(0) }));
      svg.appendChild(g);
      const legend = $('legend');
      legend.textContent = '';
      if (state.view === 'dots') {
        list.forEach(function (s) {
          if (s.y > 33) return;
          svg.appendChild(sv('circle', { class: 'shot ' + (s.m ? 'made' : 'miss'), cx: px(s.x), cy: py(Math.max(0, s.y)), r: 9 }));
        });
        legend.innerHTML = '<span><i class="sw dotsw made"></i>Made</span><span><i class="sw dotsw miss"></i>Missed</span>';
      } else {
        const spots = [[0, 25, 8.5], [1, 25, 15.5], [2, 25, 23.2], [3, 3.4, 3.2], [3, 46.6, 3.2], [4, 25, 31]];
        spots.forEach(function (sp) {
          const q = z[sp[0]], lg = T.league[ZONES[sp[0]]];
          if (!q.a || !lg) return;
          const pct = 100 * q.m / q.a, diff = pct - 100 * lg[0];
          const w = sp[0] === 3 ? 165 : 220, h = 110;
          const grp = sv('g', { class: 'mark ' + heat(diff), tabindex: 0,
            'data-tip': ZONES[sp[0]] + ': ' + q.m + '/' + q.a + ' (' + pct.toFixed(1) + '%), Division I ' + (100 * lg[0]).toFixed(1) + '%' });
          grp.appendChild(sv('rect', { class: 'zone-badge', x: px(sp[1]) - w / 2, y: py(sp[2]) - h / 2, width: w, height: h, rx: 14 }));
          grp.appendChild(sv('text', { class: 'zone-pct', x: px(sp[1]), y: py(sp[2]) - 4, 'text-anchor': 'middle' }, pct.toFixed(0) + '%'));
          grp.appendChild(sv('text', { class: 'zone-n', x: px(sp[1]), y: py(sp[2]) + 36, 'text-anchor': 'middle' }, q.m + '/' + q.a));
          svg.appendChild(grp);
        });
        legend.innerHTML = (state.side === 'off' ? '' : '<span>Allowed: blue is better defence</span>')
          + '<span><i class="sw heat cm2"></i>6+ pts below D-I</span><span><i class="sw heat c0"></i>About average</span>'
          + '<span><i class="sw heat cp2"></i>6+ pts above</span>';
      }
      const box = $('court');
      box.textContent = '';
      box.appendChild(svg);
    }

    function zoneTable(z, n) {
      const t = $('zone-table');
      t.innerHTML = '<thead><tr><th>Zone</th><th class="num">FGM–FGA</th><th class="num">FG%</th><th class="num">D-I</th>'
        + '<th class="num">Share</th><th class="num">D-I</th></tr></thead>';
      const tb = el('tbody');
      ZONES.forEach(function (name, i) {
        const q = z[i], lg = T.league[name] || [null, null];
        const tr = el('tr');
        tr.appendChild(el('td', null, name));
        tr.appendChild(el('td', { class: 'num' }, q.m + '–' + q.a));
        const pct = q.a ? 100 * q.m / q.a : null;
        const td = el('td', { class: 'num' }, fmt(pct));
        if (pct != null && lg[0] != null) {
          const d = pct - 100 * lg[0];
          if (Math.abs(d) >= 2) td.className = 'num ' + ((state.side === 'off' ? d > 0 : d < 0) ? 'up' : 'down');
        }
        tr.appendChild(td);
        tr.appendChild(el('td', { class: 'num muted' }, lg[0] == null ? '–' : (100 * lg[0]).toFixed(1)));
        tr.appendChild(el('td', { class: 'num' }, n ? (100 * q.a / n).toFixed(1) + '%' : '–'));
        tr.appendChild(el('td', { class: 'num muted' }, lg[1] == null ? '–' : (100 * lg[1]).toFixed(1) + '%'));
        tb.appendChild(tr);
      });
      t.appendChild(tb);
    }
    setSide('off');
    chart();

    // games
    const gcols = [
      { h: 'Date', v: function (r) { return r[0]; }, text: true },
      { h: 'Opponent', v: function (r) { return r[2]; }, text: true,
        f: function (r) { return r[8] ? el('a', { href: '?t=' + r[1] }, r[2]) : r[2]; } },
      { h: '', v: function (r) { return r[3]; }, text: true, f: function (r) { return r[3] === 'H' ? 'Home' : r[3] === 'A' ? 'Away' : 'Neutral'; } },
      { h: 'Result', v: function (r) { return r[4] - r[5]; }, num: true, f: function (r) {
        const w = r[4] > r[5];
        const span = el('span');
        span.appendChild(el('i', { class: 'res ' + (w ? 'w' : 'l') }, w ? 'W' : 'L'));
        span.appendChild(document.createTextNode(' ' + r[4] + '–' + r[5]));
        return span; } },
      { h: 'Type', v: function (r) { return r[6]; }, text: true, f: function (r) { return r[7] ? r[6] + ': ' + r[7] : r[6]; } },
    ];
    table($('games-table'), gcols, T.games, { sort: 0, desc: false });
  }

  if ($('cb-players')) playersPage();
  if ($('cb-team')) teamPage();
})();
