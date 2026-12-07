// College basketball pages (elstats/college_site.py): the player stats table (data/players.js, window.CB_PLAYERS)
// and the team page (team.html?t=<ESPN team id> loads data/teams/<id>.js, window.CB_TEAM): tiles, roster,
// four factors, shot chart (zones or every shot, taken or allowed, by player) and the game log.
(function () {
  'use strict';
  const $ = function (id) { return document.getElementById(id); };
  const NS = 'http://www.w3.org/2000/svg';
  // the one-line summary next to a collapsed Filters title (as on the EuroLeague pages)
  function filterSummary(bits) {
    const out = $('filter-summary');
    if (out) out.textContent = bits.length ? '\u00b7 ' + bits.join(' \u00b7 ') : '';
  }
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
  // a player's name: opens the player card (collegecard.js)
  function plink(id, name) {
    const b = el('button', { type: 'button', class: 'plink', 'data-pid': id }, name);
    b.title = 'Player card';
    return b;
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
  // Season totals per player (data/players.js); the same views, units and categories as the EuroLeague
  // player table: Basic, Shooting, Advanced (with on/off, win shares and RAPM) and Creation.
  function playersPage() {
    const D = window.CB_PLAYERS;
    if (!D) return;
    const ci = {};
    D.cols.forEach(function (c, i) { ci[c] = i + 4; });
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
    const state = { view: 'basic', unit: 'game' };
    const div = function (a, b) { return b ? a / b : NaN; };
    const n = function (r, k) { const v = r[ci[k]]; return v == null ? NaN : v; };
    const OFF_MIN = 25;  // fewest bench possessions for an off rating
    // derived totals and rates, from the season totals
    const X = {
      reb: function (r) { return n(r, 'oreb') + n(r, 'dreb'); },
      fgm: function (r) { return n(r, 'fg2m') + n(r, 'fg3m'); },
      fga: function (r) { return n(r, 'fg2a') + n(r, 'fg3a'); },
      afgm: function (r) { return n(r, 'a2m') + n(r, 'a3m'); },
      u2m: function (r) { return n(r, 'fg2m') - n(r, 'a2m'); },
      u3m: function (r) { return n(r, 'fg3m') - n(r, 'a3m'); },
      ufgm: function (r) { return X.fgm(r) - X.afgm(r); },
      ws: function (r) { return n(r, 'ows') + n(r, 'dws'); },
    };
    const M = {
      fgp: function (r) { return 100 * div(X.fgm(r), X.fga(r)); },
      fg2p: function (r) { return 100 * div(n(r, 'fg2m'), n(r, 'fg2a')); },
      fg3p: function (r) { return 100 * div(n(r, 'fg3m'), n(r, 'fg3a')); },
      ftp: function (r) { return 100 * div(n(r, 'ftm'), n(r, 'fta')); },
      efg: function (r) { return 100 * div(X.fgm(r) + 0.5 * n(r, 'fg3m'), X.fga(r)); },
      ts: function (r) { return 100 * div(n(r, 'pts'), 2 * (X.fga(r) + 0.44 * n(r, 'fta'))); },
      usg: function (r) { return 100 * div(n(r, 'usage_poss'), n(r, 'team_usage_poss_on')); },
      fg3ar: function (r) { return 100 * div(n(r, 'fg3a'), X.fga(r)); },
      ftr: function (r) { return 100 * div(n(r, 'fta'), X.fga(r)); },
      asttov: function (r) { return div(n(r, 'ast'), n(r, 'tov')); },
      pts40: function (r) { return 40 * div(n(r, 'pts'), n(r, 'minutes')); },
      reb40: function (r) { return 40 * div(X.reb(r), n(r, 'minutes')); },
      ast40: function (r) { return 40 * div(n(r, 'ast'), n(r, 'minutes')); },
      pir40: function (r) { return 40 * div(n(r, 'pir'), n(r, 'minutes')); },
      ufgp: function (r) { return 100 * div(X.ufgm(r), X.fgm(r)); },
      a2p: function (r) { return 100 * div(n(r, 'a2m'), n(r, 'fg2m')); },
      a3p: function (r) { return 100 * div(n(r, 'a3m'), n(r, 'fg3m')); },
      onnet: function (r) { return 100 * div(n(r, 'opts') - n(r, 'oopp'), n(r, 'oposs')); },
      offnet: function (r) {
        const p = n(r, 'tposs') - n(r, 'oposs');
        return p < OFF_MIN ? NaN : 100 * div(n(r, 'tpts') - n(r, 'opts') - (n(r, 'topp') - n(r, 'oopp')), p);
      },
      swing: function (r) { return M.onnet(r) - M.offnet(r); },
      ws40: function (r) { return 40 * div(X.ws(r), n(r, 'minutes')); },
      orapm: function (r) { return n(r, 'orapm'); },
      drapm: function (r) { return n(r, 'drapm'); },
      rapm: function (r) { return n(r, 'rapm'); },
    };
    // [key, label, kind, tip]; kind: count follows the unit, int/min fixed, pct/rate/ratio/signed computed
    const COMMON = [['games', 'GP', 'int', 'Games played'], ['starts', 'GS', 'int', 'Games started'], ['minutes', 'MIN', 'min', 'Minutes']];
    const has = function (c) { return D.rows.some(function (r) { return r[ci[c]] != null; }); };
    const VIEWS = {
      basic: COMMON.concat([['pts', 'PTS', 'count'], ['reb', 'REB', 'count'], ['oreb', 'OREB', 'count'],
        ['dreb', 'DREB', 'count'], ['ast', 'AST', 'count'], ['stl', 'STL', 'count'], ['blk', 'BLK', 'count'],
        ['tov', 'TOV', 'count'], ['pf', 'PF', 'count', 'Fouls committed'],
        ['pir', 'PIR', 'count', 'Performance index rating (without fouls drawn and shots blocked, which ESPN doesn’t give)'],
        ['plus_minus', '+/−', 'csigned', 'Plus-minus: on-court point margin']]),
      shooting: COMMON.concat([['fgm', 'FGM', 'count'], ['fga', 'FGA', 'count'], ['fgp', 'FG%', 'pct'],
        ['fg2m', '2PM', 'count'], ['fg2a', '2PA', 'count'], ['fg2p', '2P%', 'pct'],
        ['fg3m', '3PM', 'count'], ['fg3a', '3PA', 'count'], ['fg3p', '3P%', 'pct'],
        ['ftm', 'FTM', 'count'], ['fta', 'FTA', 'count'], ['ftp', 'FT%', 'pct'],
        ['efg', 'eFG%', 'pct'], ['ts', 'TS%', 'pct']]),
      advanced: COMMON.concat([['usg', 'USG%', 'pct', 'Share of team possessions used while on court'],
        ['ts', 'TS%', 'pct'], ['efg', 'eFG%', 'pct'], ['fg3ar', '3PA RATE', 'pct', 'Share of shots from three, %'],
        ['ftr', 'FT RATE', 'pct', 'FTA per 100 FGA'], ['asttov', 'AST/TOV', 'ratio'],
        ['pts40', 'PTS/40', 'pct', 'Points per 40 minutes'], ['reb40', 'REB/40', 'pct'], ['ast40', 'AST/40', 'pct'],
        ['pir40', 'PIR/40', 'pct', 'PIR per 40 minutes']]),
      creation: COMMON.concat([['fgm', 'FGM', 'count'], ['afgm', 'AST’D', 'count', 'Assisted field goals made'],
        ['ufgm', 'UNAST', 'count', 'Unassisted field goals made: he created the shot himself'],
        ['ufgp', 'UNAST%', 'pct', 'Share of his field goals made that were unassisted'],
        ['fg2m', '2PM', 'count'], ['u2m', 'UNAST 2PM', 'count', 'Unassisted 2-pointers made'],
        ['a2p', 'AST’D 2PM%', 'pct', 'Share of his 2-pointers made that were assisted'],
        ['fg3m', '3PM', 'count'], ['u3m', 'UNAST 3PM', 'count', 'Unassisted 3-pointers made'],
        ['a3p', 'AST’D 3PM%', 'pct', 'Share of his 3-pointers made that were assisted'],
        ['ast', 'AST', 'count', 'Assists he gave']]),
    };
    if (has('oposs')) VIEWS.advanced = VIEWS.advanced.concat([
      ['onnet', 'ON NET', 'signed', 'Team net rating per 100 possessions with him on the court'],
      ['offnet', 'OFF NET', 'signed', 'Team net rating per 100 possessions with him on the bench, in the games he played'],
      ['swing', 'ON/OFF', 'signed', 'On/off swing: ON NET − OFF NET. How much better his team is with him on the court']]);
    if (has('ows')) VIEWS.advanced = VIEWS.advanced.concat([
      ['ws', 'WS', 'ws', 'Win shares: wins he produced, offense plus defense (OWS + DWS), season total'],
      ['ws40', 'WS/40', 'ws40', 'Win shares per 40 minutes; 0.090 is about average']]);
    if (has('rapm')) VIEWS.advanced = VIEWS.advanced.concat([
      ['orapm', 'O-RAPM', 'signed', 'Points per 100 possessions he adds on offense, adjusted for teammates and opponents'],
      ['drapm', 'D-RAPM', 'signed', 'Points per 100 possessions he saves on defense, adjusted for teammates and opponents'],
      ['rapm', 'RAPM', 'signed', 'O-RAPM + D-RAPM: his effect on the scoring margin per 100 possessions']]);
    if (!has('a2m')) delete VIEWS.creation;
    if (!has('plus_minus')) VIEWS.basic = VIEWS.basic.filter(function (c) { return c[0] !== 'plus_minus'; });
    Array.prototype.forEach.call(document.querySelectorAll('#view-seg button'), function (b) {
      if (!VIEWS[b.getAttribute('data-view')]) b.hidden = true;
    });
    function value(r, c) {
      const k = c[0], kind = c[2];
      if (M[k]) return M[k](r);
      const v = X[k] ? X[k](r) : n(r, k);
      if (kind === 'int' || kind === 'ws') return v;
      if (kind === 'min') return state.unit === 'total' ? v : state.unit === 'per40' ? v : div(v, n(r, 'games'));
      if (state.unit === 'total') return v;
      if (state.unit === 'per40') return 40 * div(v, n(r, 'minutes'));
      return div(v, n(r, 'games'));
    }
    function show(v, kind) {
      if (v == null || isNaN(v)) return '–';
      if (kind === 'int') return String(v);
      if (kind === 'ratio') return v.toFixed(2);
      if (kind === 'ws') return v.toFixed(1);
      if (kind === 'ws40') return v.toFixed(3);
      if (kind === 'signed' || kind === 'csigned') return signed(v);
      if (kind === 'min' && state.unit === 'total') return Math.round(v).toLocaleString();
      if (kind === 'count' && state.unit === 'total') return Math.round(v).toLocaleString();
      return fmt(v);
    }
    const LEAD = [
      { h: 'Player', v: function (r) { return r[1]; }, text: true, f: function (r) { return plink(r[0], r[1]); } },
      { h: 'Team', v: function (r) { return team(r)[1]; }, text: true,
        f: function (r) { return el('a', { href: 'team.html?t=' + team(r)[0] }, team(r)[1]); } },
      { h: 'Conf', v: function (r) { return D.confs[team(r)[2]]; }, text: true },
      { h: 'Pos', v: function (r) { return r[3]; }, text: true },
    ];
    function columns() {
      return LEAD.concat(VIEWS[state.view].map(function (c) {
        return { h: c[1], tip: c[3], num: true, key: c[0], kind: c[2],
          v: function (r) { const x = value(r, c); return isNaN(x) ? null : x; },
          f: function (r) { return show(value(r, c), c[2]); } };
      }));
    }
    const SORT = { basic: 'pts', shooting: 'fgm', advanced: 'usg', creation: 'ufgm' };
    function sortIndex(cols) { for (let i = 0; i < cols.length; i++) if (cols[i].key === SORT[state.view]) return i; return 4; }
    let limit = 100;
    function filtered() {
      const c = +conf.value, t = +tsel.value, mg = +$('f-games').value || 0, mm = +$('f-min').value || 0;
      const q = $('f-name').value.trim().toLowerCase();
      return D.rows.filter(function (r) {
        return (c < 0 || team(r)[2] === c) && (t < 0 || r[2] === t) && r[ci.games] >= mg
          && div(r[ci.minutes] || 0, r[ci.games]) >= mm && (!q || r[1].toLowerCase().indexOf(q) >= 0);
      });
    }
    let rows = filtered(), cols = columns(), tbl = null;
    // one-line summary of the active filters, shown next to the collapsed Filters title
    function summarise() {
      const bits = [D.label];
      if (+conf.value >= 0) bits.push(conf.options[conf.selectedIndex].text);
      if (+tsel.value >= 0) bits.push(tsel.options[tsel.selectedIndex].text);
      bits.push((+$('f-games').value || 0) + '+ games', (+$('f-min').value || 0) + '+ min');
      const q = $('f-name').value.trim();
      if (q) bits.push('\u201c' + q + '\u201d');
      filterSummary(bits);
    }
    function after(shown) {
      summarise();
      $('count').textContent = rows.length.toLocaleString() + ' players' + (shown < rows.length ? ', showing ' + shown : '');
      $('more').hidden = shown >= rows.length;
    }
    function rebuild() {
      cols = columns();
      $('unit-seg').hidden = state.view === 'advanced';
      tbl = table($('player-table'), cols, rows, { sort: sortIndex(cols), limit: limit, after: after });
    }
    rebuild();
    function run() { limit = 100; rows = filtered(); tbl.redraw(rows, limit); }
    conf.addEventListener('change', function () { teamOptions(); run(); });
    tsel.addEventListener('change', run);
    ['f-games', 'f-min', 'f-name'].forEach(function (id) { $(id).addEventListener('input', run); });
    $('more').addEventListener('click', function () { limit += 200; tbl.redraw(null, limit); });
    function seg(id, key) {
      Array.prototype.forEach.call(document.querySelectorAll('#' + id + ' button'), function (b) {
        b.addEventListener('click', function () {
          state[key] = b.getAttribute('data-' + key);
          Array.prototype.forEach.call(document.querySelectorAll('#' + id + ' button'), function (o) {
            o.setAttribute('aria-pressed', String(o === b));
          });
          if (key === 'view') rebuild(); else tbl.redraw();
        });
      });
    }
    seg('view-seg', 'view'); seg('unit-seg', 'unit');
    // #player-<id> (from the site search): show that player, whatever the filters were
    function fromHash() {
      if (location.hash.indexOf('#player-') !== 0) return;
      const id = decodeURIComponent(location.hash.slice(8));
      const r = D.rows.find(function (x) { return String(x[0]) === id; });
      if (!r) return;
      conf.value = '-1'; teamOptions(); tsel.value = '-1';
      $('f-games').value = '0'; $('f-min').value = '0'; $('f-name').value = r[1];
      run();
    }
    fromHash();
    window.addEventListener('hashchange', fromHash);
    $('csv').addEventListener('click', function () {
      const q = function (s) { s = String(s); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
      const lines = [cols.map(function (c) { return q(c.h); }).join(',')];
      rows.forEach(function (r) {
        lines.push(cols.map(function (c) { const o = c.f ? c.f(r) : c.v(r); return q(o instanceof Node ? o.textContent : o == null ? '' : o); }).join(','));
      });
      const a = el('a', { href: URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/csv' })),
        download: 'ncaa-' + D.label + '-players-' + state.view + (state.view === 'advanced' ? '' : '-' + state.unit) + '.csv' });
      document.body.appendChild(a); a.click(); a.remove();
    });
  }

  // ------------------------------------------------------------------ team stats page
  // Advanced (the server-drawn ratings table) and Basic (box score totals of the team or its opponents,
  // per game or for the season, from window.CB_TEAMS), with the conference and name filters on both.
  function teamsPage() {
    const D = window.CB_TEAMS || { cols: [], opp: [], rows: [], confs: [] };
    const conf = $('f-conf'), name = $('f-name');
    const state = { view: 'ratings', side: 'team', unit: 'game' };
    const ci = {}, oi = {};
    D.cols.forEach(function (c, i) { ci[c] = i + 3; });
    D.opp.forEach(function (c, i) { oi[c] = i + 3 + D.cols.length; });
    const div = function (a, b) { return b ? a / b : NaN; };
    function raw(r, k) {  // the selected side's total
      if (k === 'games' || k === 'wins' || k === 'losses' || k === 'minutes') return r[ci[k]];
      if (k === 'opp_pts') return state.side === 'team' ? r[oi.pts] : r[ci.pts];
      return state.side === 'team' ? r[ci[k]] : r[oi[k]];
    }
    const pct = function (m, a) { return function (r) { return 100 * div(raw(r, m), raw(r, a)); }; };
    const COLS = [['games', 'GP', 'int'], ['wins', 'W', 'int'], ['losses', 'L', 'int'], ['minutes', 'MIN', 'count'],
      ['pts', 'PTS', 'count'], ['opp_pts', 'OPP PTS', 'count', 'Points by the other side'],
      ['diff', '+/−', 'signed', 'Point difference'],
      ['fg2m', '2PM', 'count'], ['fg2a', '2PA', 'count'], ['fg2p', '2P%', 'pct', null, pct('fg2m', 'fg2a')],
      ['fg3m', '3PM', 'count'], ['fg3a', '3PA', 'count'], ['fg3p', '3P%', 'pct', null, pct('fg3m', 'fg3a')],
      ['ftm', 'FTM', 'count'], ['fta', 'FTA', 'count'], ['ftp', 'FT%', 'pct', null, pct('ftm', 'fta')],
      ['oreb', 'OREB', 'count'], ['dreb', 'DREB', 'count'], ['reb', 'REB', 'count'],
      ['ast', 'AST', 'count'], ['tov', 'TOV', 'count'], ['stl', 'STL', 'count'], ['blk', 'BLK', 'count'],
      ['pf', 'PF', 'count', 'Fouls committed']];
    function value(r, c) {
      if (c[4]) return c[4](r);
      let v = c[0] === 'diff' ? raw(r, 'pts') - raw(r, 'opp_pts') : raw(r, c[0]);
      if (c[2] === 'int') return v;
      return state.unit === 'total' ? v : div(v, r[ci.games]);
    }
    function show(v, c) {
      if (v == null || isNaN(v)) return '–';
      if (c[2] === 'int') return String(v);
      if (c[2] === 'signed') return state.unit === 'total' ? signed(v, 0) : signed(v);
      if (c[2] === 'count' && state.unit === 'total') return Math.round(v).toLocaleString();
      return fmt(v);
    }
    const cols = [{ h: 'Team', text: true, v: function (r) { return r[1]; },
      f: function (r) { return el('a', { href: 'team.html?t=' + r[0] }, r[1]); } }].concat(COLS.map(function (c) {
      return { h: c[1], tip: c[3], num: true, v: function (r) { const x = value(r, c); return isNaN(x) ? null : x; },
        f: function (r) { return show(value(r, c), c); } };
    }));
    function rows() {
      const c = conf.value, q = name.value.trim().toLowerCase();
      return D.rows.filter(function (r) { return (!c || D.confs[r[2]] === c) && (!q || r[1].toLowerCase().indexOf(q) >= 0); });
    }
    let tbl = null;
    function run() {
      const c = conf.value, q = name.value.trim().toLowerCase();
      document.querySelectorAll('#team-table tbody tr').forEach(function (tr) {
        tr.hidden = (c && tr.getAttribute('data-conf') !== c) || (q && tr.cells[1].textContent.toLowerCase().indexOf(q) < 0);
      });
      if (tbl) tbl.redraw(rows());
      const pick = $('season-pick'), bits = pick ? [pick.options[pick.selectedIndex].text] : [];
      if (c) bits.push(conf.options[conf.selectedIndex].text);
      if (q) bits.push('\u201c' + name.value.trim() + '\u201d');
      filterSummary(bits);
    }
    function setView() {
      const basic = state.view === 'basic';
      $('basic-wrap').hidden = !basic; $('ratings-wrap').hidden = basic;
      $('side-seg').hidden = $('unit-seg').hidden = !basic;
      if (basic && !tbl) tbl = table($('basic-table'), cols, rows(), { sort: 5 });
    }
    function seg(id, key) {
      Array.prototype.forEach.call(document.querySelectorAll('#' + id + ' button'), function (b) {
        b.addEventListener('click', function () {
          state[key] = b.getAttribute('data-' + key);
          Array.prototype.forEach.call(document.querySelectorAll('#' + id + ' button'), function (o) {
            o.setAttribute('aria-pressed', String(o === b));
          });
          if (key === 'view') setView(); else if (tbl) tbl.redraw();
        });
      });
    }
    if (!D.rows.length) $('view-seg').hidden = true;
    seg('view-seg', 'view'); seg('side-seg', 'side'); seg('unit-seg', 'unit');
    conf.addEventListener('change', run); name.addEventListener('input', run);
    run();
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

  // Half-court shot chart (NCAA dimensions, feet): every shot (view 'dots') or FG% by zone against the
  // Division I average (league: zone -> [FG%, share]). side 'def' = shots allowed, where lower is better.
  // Returns the svg and the legend's HTML. Used by the team page and the player card.
  function court(list, z, view, league, side) {
    function heat(diff) {  // percentage points vs D-I average
      if (side === 'def') diff = -diff;
      return diff <= -6 ? 'cm2' : diff <= -2 ? 'cm1' : diff < 2 ? 'c0' : diff < 6 ? 'cp1' : 'cp2';
    }
    const K = 30;  // svg units per foot
    const Y0 = 2;  // feet shown behind the baseline
    function px(x) { return x * K; }
    function py(y) { return (y + Y0) * K; }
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
    let legend;
    if (view === 'dots') {
      list.forEach(function (s) {
        if (s.y > 33) return;
        svg.appendChild(sv('circle', { class: 'shot ' + (s.m ? 'made' : 'miss'), cx: px(s.x), cy: py(Math.max(0, s.y)), r: 9 }));
      });
      legend = '<span><i class="sw dotsw made"></i>Made</span><span><i class="sw dotsw miss"></i>Missed</span>';
    } else {
      const spots = [[0, 25, 8.5], [1, 25, 15.5], [2, 25, 23.2], [3, 3.4, 3.2], [3, 46.6, 3.2], [4, 25, 31]];
      spots.forEach(function (sp) {
        const q = z[sp[0]], lg = league[ZONES[sp[0]]];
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
      legend = (side === 'def' ? '<span>Allowed: blue is better defence</span>' : '')
        + '<span><i class="sw heat cm2"></i>6+ pts below D-I</span><span><i class="sw heat c0"></i>About average</span>'
        + '<span><i class="sw heat cp2"></i>6+ pts above</span>';
    }
    return { svg: svg, legend: legend };
  }
  // for the player card (collegecard.js)
  window.CB_SHARED = { ZONES: ZONES, unpack: unpack, court: court };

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
      { h: 'Player', v: function (r) { return r[1]; }, text: true, f: function (r) { return plink(r[0], r[1]); } },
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
        tr.addEventListener('click', function (e) {
          if (e.target.closest('.plink')) return;  // the name opens the player card (collegecard.js)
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
      drawCourt(list, z);
      zoneTable(z, n);
    }

    function drawCourt(list, z) {
      const c = court(list, z, state.view, T.league, state.side);
      $('legend').innerHTML = c.legend;
      const box = $('court');
      box.textContent = '';
      box.appendChild(c.svg);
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
  if ($('cb-teams')) teamsPage();
  if ($('cb-team')) teamPage();
})();
