"""College basketball section of the site: ``site/college/``.

    site/college/index.html                    the latest season's standings
    site/college/<season>/standings.html       every conference's table, conferences ordered by strength
    site/college/<season>/teams.html           team stats: adjusted ratings, four factors, filter by conference
    site/college/<season>/rankings.html        NET (ncaa.com), AP Top 25 and Coaches Poll (college_rankings.py);
                                               only for seasons with a rankings snapshot
    site/college/<season>/players.html         player stats: sortable, filterable table (data/players.js)
    site/college/<season>/team.html?t=<id>     one team: ratings, roster, games and shot chart (data/teams/<id>.js);
                                               without ?t= a list of every team by conference
    site/assets/college.js                     the player table, team page and shot chart
    site/assets/collegecard.js                 the player card: click a player's name (players.html, team.html)

Season codes are ``C<start year>`` (see college.py). Team ids are ESPN's.
"""
from __future__ import annotations

import json
import logging
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

from . import college as C
from . import college_rankings as CR
from . import report as R
from . import site as S

log = logging.getLogger("elstats")

ASSET = Path(__file__).parent / "assets" / "college.js"
PHASE_LABEL = {"RS": "Reg. season", "CT": "Conf. tourney", "NCAA": "NCAA", "POST": "Postseason"}


# --------------------------------------------------------------------------
# Shared bits
# --------------------------------------------------------------------------
def tabs(active: str, up: str, season: str, latest: str) -> str:
    """College tab bar. ``up`` is the path to site/college/ ("" for its index, "../" for season pages)."""
    items = [("Standings", f"{up}index.html" if season == latest else f"{up}{season}/standings.html")]
    rs = rankings_season(season)
    if rs:
        items.append(("Rankings", f"{up}{rs}/rankings.html"))
    items += [("Team stats", f"{up}{season}/teams.html"),
             ("Player stats", f"{up}{season}/players.html"),
             ("Teams", f"{up}{season}/team.html")]
    links = "".join(f'<a href="{h}"{' aria-current="page"' if t == active else ""}>{t}</a>' for t, h in items)
    leagues = [("EuroLeague", f"{up}../index.html"), ("NCAA", f"{up}index.html")]
    return (f'<div class="site-bar">{R.league_picker(leagues, "NCAA")}'
            f'<nav class="tabs" aria-label="Sections">{links}</nav>'
            f'{R.search_button(up + "../", college=up)}{R.THEME_SWITCH}</div>')


def has_rankings(season: str) -> bool:
    d = C.processed_dir(season)
    return (d / "net.parquet").exists() or (d / "polls.parquet").exists()


def rankings_season(season: str) -> str | None:
    """The season the Rankings tab opens: this one if it has rankings, else the latest that does."""
    if has_rankings(season):
        return season
    return next((s for s in reversed(C.available_seasons()) if has_rankings(s)), None)


def season_select(season: str, seasons: list[str], page: str, up: str) -> str:
    opts = "".join(f'<option value="{up}{s}/{page}"{" selected" if s == season else ""}>{C.season_label(s)}</option>'
                   for s in sorted(seasons, reverse=True))
    return f'<label>Season <select id="season-pick" onchange="location.href=this.value">{opts}</select></label>'


def logo(row, cls: str = "row-logo") -> str:
    """Light and dark versions of a team logo; the site's CSS shows the one for the theme."""
    if not isinstance(row.get("logo"), str):
        return ""
    return (f'<img class="{cls} crest crest-light" src="{escape(row["logo"])}" alt="" loading="lazy">'
            f'<img class="{cls} crest crest-dark" src="{escape(row["logo_dark"])}" alt="" loading="lazy">')


def page(title: str, body: str, depth: int) -> str:
    """``depth``: folders below site/ (1 for site/college/, 2 for site/college/<season>/)."""
    return R.page(title, body, depth=depth)


def _f(x, digits=1):
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{digits}f}"


def _pct(x, digits=1):
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * x:.{digits}f}"


def _signed(x, digits=1):
    return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{digits}f}".replace("-", "−")


FOOT = ("Built from ESPN's college basketball box scores and play-by-play by <code>python -m elstats college sync</code>. "
        "Ratings are points per 100 possessions. Adjusted ratings account for the strength of each opponent and "
        "home court (games between Division I teams only); margin = adjusted offence − adjusted defence.")


# --------------------------------------------------------------------------
# Standings
# --------------------------------------------------------------------------
def render_standings(season: str, seasons: list[str], up: str) -> str:
    ts = C.load("team_season", season)
    latest = seasons[-1]
    confs = (ts.groupby(["conf_id", "conf_name", "conf_abbr"])["adj_net"].mean().reset_index()
             .sort_values("adj_net", ascending=False))
    team_href = f"{season}/team.html" if up == "" else "team.html"
    toc = "".join(f'<a href="#conf-{escape(str(c.conf_id))}">{escape(_conf_short(c.conf_name))}</a>'
                  for c in confs.itertuples())
    blocks = []
    for c in confs.itertuples():
        t = ts[ts["conf_id"] == c.conf_id].copy()
        t["conf_pct"] = t["conf_wins"] / t["conf_games"].where(t["conf_games"] > 0)
        t = t.sort_values(["conf_pct", "conf_wins", "adj_net"], ascending=[False, False, False])
        rows = []
        for i, r in enumerate(t.to_dict("records"), 1):
            rows.append(
                f'<tr><td class="num">{i}</td><td><a class="team-cell" href="{team_href}?t={r["team_code"]}">'
                f'{logo(r)}{escape(r["short_name"] or r["name"])}</a></td>'
                f'<td class="num">{r["conf_wins"]}–{r["conf_losses"]}</td>'
                f'<td class="num">{int(r["wins"])}–{int(r["losses"])}</td>'
                f'<td class="num">{_signed(r["adj_net"])}</td><td class="num">{r["adj_rank"]}</td>'
                f'<td class="num">{_f(r["adj_ortg"])}</td><td class="num">{_f(r["adj_drtg"])}</td>'
                f'<td class="num">{_f(r["pace"])}</td></tr>')
        blocks.append(
            f'<section id="conf-{escape(str(c.conf_id))}"><h2>{escape(c.conf_name)}</h2>'
            f'<p class="muted">Average adjusted margin {_signed(c.adj_net)}</p>'
            '<div class="table-wrap"><table class="sortable"><thead><tr><th class="num">#</th><th>Team</th>'
            '<th class="num">Conf</th><th class="num">Overall</th><th class="num" title="Adjusted margin per 100 '
            'possessions">Adj margin</th><th class="num">Rank</th><th class="num">Adj Off</th>'
            '<th class="num">Adj Def</th><th class="num">Pace</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></section>')
    n_games = len(C.load("games", season))
    sel = season_select(season, seasons, "standings.html", up if up else "")
    body = f"""
{tabs("Standings", up=up, season=season, latest=latest)}
<header class="page-head">
  <h1>College basketball {C.season_label(season)} standings</h1>
  <p class="meta">NCAA Division I men · {len(ts)} teams in {len(confs)} conferences · {n_games:,} games.
  Conference record is regular-season conference games; conferences are ordered by their teams' average
  adjusted margin.</p>
</header>
<main>
<div class="controls">{sel}</div>
<nav class="toc" aria-label="Conferences">{toc}</nav>
{"".join(blocks)}
</main>
<footer><p>{FOOT}</p></footer>"""
    return page(f"College basketball {C.season_label(season)} standings", body, depth=1 if up == "" else 2)


def _conf_short(name: str) -> str:
    for a, b in (("Conference", ""), ("Athletic Association", "Athletic"), ("Atlantic Coast", "ACC"),
                 ("Southeastern", "SEC")):
        name = name.replace(a, b)
    return name.strip()


# --------------------------------------------------------------------------
# Team stats
# --------------------------------------------------------------------------
TEAM_COLS = [
    # header, column, format, tooltip
    ("Adj margin", "adj_net", "signed", "Adjusted offence minus adjusted defence, per 100 possessions"),
    ("Adj Off", "adj_ortg", "f", "Points scored per 100 possessions, adjusted for opponents and venue"),
    ("Adj Def", "adj_drtg", "f", "Points allowed per 100 possessions, adjusted (lower is better)"),
    ("SOS", "sos", "signed", "Strength of schedule: average adjusted margin of the opponents"),
    ("Poss", "poss_pg", "f", "Possessions per game"),
    ("Pace", "pace", "f", "Possessions per 40 minutes"),
    ("Off", "ortg", "f", "Points scored per 100 possessions"),
    ("Def", "drtg", "f", "Points allowed per 100 possessions"),
    ("Net", "net_rtg", "signed", "Off − Def, not adjusted"),
    ("eFG%", "efg_pct", "pct", "Effective field goal %: (FGM + 0.5 × 3PM) ÷ FGA"),
    ("TS%", "ts_pct", "pct", "True shooting %: PTS ÷ (2 × (FGA + 0.44 × FTA))"),
    ("TOV%", "tov_pct", "pct", "Turnovers per possession"),
    ("OREB%", "oreb_pct", "pct", "Share of own misses rebounded"),
    ("FT rate", "ft_rate", "pct", "Free-throw attempts per field-goal attempt"),
    ("Opp eFG%", "opp_efg_pct", "pct", "Opponents' effective field goal %"),
    ("Opp TOV%", "opp_tov_pct", "pct", "Opponents' turnovers per possession"),
    ("DREB%", "dreb_pct", "pct", "Share of opponents' misses rebounded"),
    ("Opp FT rate", "opp_ft_rate", "pct", "Opponents' free-throw attempts per field-goal attempt"),
    ("3PA rate", "fg3a_rate", "pct", "Share of field-goal attempts that are threes"),
    ("3P%", "fg3_pct", "pct", "Three-point %"),
    ("2P%", "fg2_pct", "pct", "Two-point %"),
    ("FT%", "ft_pct", "pct", "Free-throw %"),
    ("AST%", "ast_rate", "pct", "Share of made field goals assisted"),
    ("AST/100", "ast100", "f", "Assists per 100 possessions"),
    ("Stocks", "stocks", "f", "Steals + blocks per game"),
]
# the Basic view: season totals for the team and its opponents; college.js shows them per game or in total
BASIC_COLS = ["games", "wins", "losses", "minutes", "pts", "fg2m", "fg2a", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb",
              "reb", "ast", "tov", "stl", "blk", "pf"]


def teams_basic(ts: pd.DataFrame, confs: list) -> dict:
    """[team id, short name, conference index, own totals..., opponents' totals...] per team, for college.js."""
    ci = {c: i for i, (c, _) in enumerate(confs)}
    opp = [c for c in BASIC_COLS if c not in ("games", "wins", "losses", "minutes")]
    rows = []
    for r in ts.to_dict("records"):
        if any(c not in r or pd.isna(r[c]) for c in BASIC_COLS + [f"opp_{c}" for c in opp]):
            continue  # a table built before the Basic view existed
        rows.append([r["team_code"], r["short_name"] or r["name"], ci[r["conf_id"]]]
                    + [int(round(float(r[c]))) for c in BASIC_COLS] + [int(r[f"opp_{c}"]) for c in opp])
    return {"cols": BASIC_COLS, "opp": opp, "rows": rows}


def render_teams(season: str, seasons: list[str]) -> str:
    ts = C.load("team_season", season)
    confs = sorted(set(zip(ts["conf_id"], ts["conf_name"])), key=lambda x: x[1])
    fmt = {"f": _f, "pct": _pct, "signed": _signed}
    head = "".join(f'<th class="num" title="{escape(tip)}">{escape(h)}</th>' for h, _, _, tip in TEAM_COLS)
    rows = []
    for r in ts.to_dict("records"):
        cells = "".join(f'<td class="num">{fmt[f](r.get(c))}</td>' for _, c, f, _ in TEAM_COLS)
        rows.append(f'<tr data-conf="{escape(str(r["conf_id"]))}"><td class="num">{r["adj_rank"]}</td>'
                    f'<td><a class="team-cell" href="team.html?t={r["team_code"]}">{logo(r)}'
                    f'{escape(r["short_name"] or r["name"])}</a></td><td>{escape(_conf_short(r["conf_name"]))}</td>'
                    f'<td class="num">{int(r["wins"])}–{int(r["losses"])}</td>{cells}</tr>')
    opts = "".join(f'<option value="{escape(str(i))}">{escape(n)}</option>' for i, n in confs)
    basic = json.dumps(teams_basic(ts, confs) | {"confs": [str(c) for c, _ in confs]},
                       separators=(",", ":")).replace("</", "<\\/")
    body = f"""
{tabs("Team stats", up="../", season=season, latest=seasons[-1])}
<header class="page-head">
  <h1>College basketball {C.season_label(season)} team stats</h1>
  <p class="meta">All {len(ts)} Division I teams, every game of the season (postseason included), ranked by adjusted
  margin. Click a column to sort.</p>
</header>
<main id="cb-teams">
<details class="filters" id="filters">
<summary><span class="filters-title">Filters</span> <span class="muted" id="filter-summary"></span></summary>
<div class="controls">
  {season_select(season, seasons, "teams.html", "../")}
  <label>Conference <select id="f-conf"><option value="">All conferences</option>{opts}</select></label>
  <label>Team <input type="search" id="f-name" placeholder="Name"></label>
</div>
</details>
<div class="controls">
  <div class="seg" role="group" aria-label="Table view" id="view-seg">
    <button type="button" data-view="ratings" aria-pressed="true">Advanced</button>
    <button type="button" data-view="basic" aria-pressed="false">Basic</button>
  </div>
  <div class="seg" role="group" aria-label="Whose numbers" id="side-seg" hidden>
    <button type="button" data-side="team" aria-pressed="true">Team</button>
    <button type="button" data-side="opp" aria-pressed="false">Opponents</button>
  </div>
  <div class="seg" role="group" aria-label="Units" id="unit-seg" hidden>
    <button type="button" data-unit="game" aria-pressed="true">Per game</button>
    <button type="button" data-unit="total" aria-pressed="false">Totals</button>
  </div>
</div>
<div class="table-wrap" id="basic-wrap" hidden><table class="tsort" id="basic-table"></table></div>
<div class="table-wrap" id="ratings-wrap"><table class="sortable" id="team-table"><thead><tr><th class="num">Rank</th><th>Team</th>
<th>Conference</th><th class="num">W–L</th>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>
</main>
<footer><p>{FOOT} Four factors: shooting (eFG%), turnovers (TOV%), offensive rebounds (OREB%) and free throws
(FT rate), for the team and its opponents. Basic: the box score totals of the team, or of its opponents, per game or
for the season. Same categories as the EuroLeague team stats, without fouls drawn (ESPN doesn't record them).</p></footer>
<script>window.CB_TEAMS = {basic};</script>
<script defer src="../../assets/college.js"></script>"""
    return page(f"College basketball {C.season_label(season)} team stats", body, depth=2)


# --------------------------------------------------------------------------
# Rankings
# --------------------------------------------------------------------------
def _wl(x) -> str:
    """"8-1" -> "8–1" (the site sorts W–L cells by wins)."""
    return escape(str(x)).replace("-", "–") if isinstance(x, str) and x else "–"


def _team_cell(code, name: str, info: dict) -> str:
    r = info.get(code)
    if r is None:
        return f"<td>{escape(name)}</td>"
    return (f'<td><a class="team-cell" href="team.html?t={escape(str(code))}">{logo(r)}'
            f'{escape(r["short_name"] or r["name"])}</a></td>')


def _change(rank, prev) -> str:
    if pd.isna(rank):
        return "<td></td>"
    if pd.isna(prev):
        return '<td class="num rk-new" title="Not ranked last week">New</td>'
    d = int(prev) - int(rank)
    if d == 0:
        return '<td class="num muted">–</td>'
    cls, arrow = ("rk-up", "▲") if d > 0 else ("rk-down", "▼")
    return f'<td class="num {cls}" title="Last week {int(prev)}">{arrow}{abs(d)}</td>'


def _rank_or_dash(x) -> str:
    return "–" if x is None or pd.isna(x) else str(int(x))


def poll_section(p: pd.DataFrame, info: dict, net_rank: dict) -> str:
    ranked = p[p["status"] == "ranked"].sort_values("rank")
    rows = []
    for r in ranked.to_dict("records"):
        t = info.get(r["team_code"], {})
        rec = r.get("record") or (f'{int(t["wins"])}-{int(t["losses"])}' if t else None)
        fpv = f' <span class="muted">({r["first_place"]})</span>' if r["first_place"] else ""
        rows.append(f'<tr><td class="num">{r["rank"]}</td>{_team_cell(r["team_code"], r["team_name"], info)}'
                    f'<td class="num">{_wl(rec)}</td><td class="num">{r["points"]:,.0f}{fpv}</td>'
                    f'<td class="num">{_rank_or_dash(r["prev"])}</td>{_change(r["rank"], r["prev"])}'
                    f'<td class="num">{_rank_or_dash(net_rank.get(r["team_code"]))}</td>'
                    f'<td class="num">{_rank_or_dash(t.get("adj_rank"))}</td></tr>')
    others = p[p["status"] == "others"].sort_values("points", ascending=False)
    dropped = p[p["status"] == "dropped"].sort_values("prev")
    notes = ""
    if len(others):
        notes += ('<p><strong>Others receiving votes:</strong> '
                  + ", ".join(f'{escape(n)} {v:,.0f}' for n, v in zip(others["team_name"], others["points"])) + "</p>")
    if len(dropped):
        notes += ('<p><strong>Dropped out:</strong> '
                  + ", ".join(f'{escape(n)} ({_rank_or_dash(v)})' for n, v in zip(dropped["team_name"], dropped["prev"]))
                  + "</p>")
    first = p.iloc[0]
    return (f'<p class="meta">{escape(first["poll_name"])}, {escape(str(first["week"] or ""))} · released '
            f'{escape(str(first["date"]))}. Points: first-place votes in brackets.</p>'
            '<div class="table-wrap"><table class="sortable"><thead><tr><th class="num">Rank</th><th>Team</th>'
            '<th class="num">Record</th><th class="num">Points</th><th class="num">Prev</th>'
            '<th class="num" title="Places up or down since last week">Change</th>'
            '<th class="num" title="NCAA NET rank">NET</th>'
            '<th class="num" title="Our rank by adjusted margin (Team stats)">Adj rank</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div><div class="poll-notes">{notes}</div>')


NET_SHOW = [("q1", "Quad 1", "Wins and losses against Quad 1 opponents: home vs NET 1-30, neutral 1-50, away 1-75"),
            ("q2", "Quad 2", "Home 31-75, neutral 51-100, away 76-135"),
            ("q3", "Quad 3", "Home 76-160, neutral 101-200, away 136-240"),
            ("q4", "Quad 4", "Home 161+, neutral 201+, away 241+"),
            ("road", "Road", "Record in away games"), ("neutral", "Neutral", "Record at neutral sites"),
            ("home", "Home", "Record in home games"),
            ("non_d1", "Non-D1", "Record against teams outside Division I (not counted in the NET)")]


def net_section(net: pd.DataFrame, info: dict, ap_rank: dict) -> str:
    rows = []
    for r in net.sort_values("rank").to_dict("records"):
        code = r["team_code"]
        t = info.get(code, {})
        cells = "".join(f'<td class="num{" q1" if c == "q1" else ""}">{_wl(r[c])}</td>' for c, _, _ in NET_SHOW)
        rows.append(f'<tr data-conf="{escape(r["conf"])}" data-name="{escape(r["school"].lower())}">'
                    f'<td class="num">{r["rank"]}</td>{_team_cell(code, r["school"], info)}'
                    f'<td>{escape(r["conf"])}</td><td class="num">{_wl(r["record"])}</td>'
                    f'<td class="num">{_rank_or_dash(r["prev"])}</td>{_change(r["rank"], r["prev"]) if pd.notna(r["prev"]) else "<td></td>"}'
                    f'{cells}<td class="num">{_rank_or_dash(ap_rank.get(code))}</td>'
                    f'<td class="num">{_rank_or_dash(t.get("adj_rank"))}</td></tr>')
    head = "".join(f'<th class="num" title="{escape(tip)}">{h}</th>' for _, h, tip in NET_SHOW)
    confs = sorted(net["conf"].unique())
    opts = "".join(f'<option value="{escape(c)}">{escape(c)}</option>' for c in confs)
    through = net["through"].iloc[0]
    return (f'<p class="meta">NCAA Evaluation Tool{f", through games of {escape(str(through))}" if through else ""}. '
            'The selection committee\'s main sorting tool: it rates results and efficiency, adjusted for opponent and '
            'venue. Quadrants sort each game by the opponent\'s NET rank and where it was played.</p>'
            '<div class="controls">'
            f'<label>Conference <select id="net-conf"><option value="">All conferences</option>{opts}</select></label>'
            '<label>Team <input type="search" id="net-name" placeholder="Name"></label></div>'
            '<div class="table-wrap"><table class="sortable" id="net-table"><thead><tr><th class="num">NET</th>'
            '<th>Team</th><th>Conference</th><th class="num">Record</th><th class="num">Prev</th>'
            '<th class="num" title="Places up or down since the previous NET">Change</th>'
            f'{head}<th class="num" title="AP Top 25 rank">AP</th>'
            '<th class="num" title="Our rank by adjusted margin (Team stats)">Adj rank</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


RANKINGS_JS = """<script>
(function () {
  var seg = document.getElementById('rank-seg');
  function show(v) {
    seg.querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.view === v); });
    document.querySelectorAll('section[data-view]').forEach(function (s) { s.hidden = s.dataset.view !== v; });
  }
  seg.addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    show(b.dataset.view); history.replaceState(null, '', '#' + b.dataset.view);
  });
  var first = seg.querySelector('button').dataset.view, want = location.hash.slice(1);
  show(seg.querySelector('button[data-view="' + want + '"]') ? want : first);
  var conf = document.getElementById('net-conf'), name = document.getElementById('net-name');
  function filter() {
    var c = conf.value, q = name.value.trim().toLowerCase();
    document.querySelectorAll('#net-table tbody tr').forEach(function (tr) {
      tr.hidden = (c && tr.dataset.conf !== c) || (q && tr.dataset.name.indexOf(q) < 0
        && tr.cells[1].textContent.toLowerCase().indexOf(q) < 0);
    });
  }
  if (conf) { conf.addEventListener('change', filter); name.addEventListener('input', filter); }
})();
</script>"""


def render_rankings(season: str, seasons: list[str]) -> str:
    net, polls = CR.load(season, "net"), CR.load(season, "polls")
    ts = C.load("team_season", season)
    info = {r["team_code"]: r for r in ts.to_dict("records")}
    net_rank = dict(zip(net["team_code"], net["rank"])) if net is not None else {}
    ap_rank = {}
    if polls is not None:
        ap = polls[(polls["poll"] == "ap") & (polls["status"] == "ranked")]
        ap_rank = dict(zip(ap["team_code"], ap["rank"]))
    views = []  # (key, label, html)
    if polls is not None:
        for key in ("ap", "usa"):
            p = polls[polls["poll"] == key]
            if len(p):
                views.append((key, "AP Top 25" if key == "ap" else "Coaches Poll", poll_section(p, info, net_rank)))
    if net is not None:
        views.append(("net", "NET", net_section(net, info, ap_rank)))
    seg = "".join(f'<button type="button" data-view="{k}" aria-pressed="false">{lbl}</button>' for k, lbl, _ in views)
    sections = "".join(f'<section data-view="{k}">{h}</section>' for k, _, h in views)
    with_rk = [s for s in seasons if has_rankings(s)]
    sel = season_select(season, with_rk, "rankings.html", "../") if len(with_rk) > 1 else ""
    body = f"""
{tabs("Rankings", up="../", season=season, latest=seasons[-1])}
<header class="page-head">
  <h1>College basketball {C.season_label(season)} rankings</h1>
  <p class="meta">NCAA Division I men. The AP Top 25 and the Coaches Poll come out every Monday; the NET is
  updated every day of the season. Click a column to sort.</p>
</header>
<main id="cb-rankings">
<div class="controls">{sel}
  <div class="seg" role="group" aria-label="Ranking" id="rank-seg">{seg}</div>
</div>
{sections}
</main>
<footer><p>Polls from ESPN; the NET from ncaa.com, refreshed with the daily data run. Each run keeps the latest
version, so a finished season shows its final NET and last polls. Adj rank is this site's own ranking by adjusted
margin (see Team stats).</p></footer>
{RANKINGS_JS}"""
    return page(f"College basketball {C.season_label(season)} rankings", body, depth=2)


# --------------------------------------------------------------------------
# Players
# --------------------------------------------------------------------------
# season totals per player; players.js works out every per-game, per-40 and rate column from them
PLAYER_COLS = ["games", "starts", "minutes", "pts", "fg2m", "fg2a", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast",
               "stl", "blk", "tov", "pf", "pir", "plus_minus", "usage_poss", "team_usage_poss_on"] + C.VALUE_COLS
DECIMALS = {"minutes": 1, "usage_poss": 1, "team_usage_poss_on": 1, "ows": 3, "dws": 3, "oposs": 1, "tposs": 1,
            "orapm": 2, "drapm": 2, "rapm": 2, "rposs": 0}


def players_data(season: str) -> dict:
    ps = C.load("player_season", season)
    ts = C.load("team_season", season)[["team_code", "short_name", "conf_id", "conf_name"]]
    ps = ps.merge(ts, on="team_code", how="inner", suffixes=("", "_t"))  # Division I teams only
    ps = ps[ps["minutes"] > 0].sort_values("pts", ascending=False)
    for c in C.VALUE_COLS:  # tables built before these categories existed
        if c not in ps:
            ps[c] = np.nan
    teams = sorted(set(ps["team_code"]), key=lambda t: ts.set_index("team_code").loc[t, "short_name"])
    tidx = {t: i for i, t in enumerate(teams)}
    tinfo = ts.set_index("team_code")
    confs = sorted(set(ps["conf_id"]), key=lambda c: ts[ts.conf_id == c]["conf_name"].iloc[0])
    cidx = {c: i for i, c in enumerate(confs)}
    rows = []
    for r in ps.to_dict("records"):
        vals = []
        for c in PLAYER_COLS:
            v = r.get(c)
            if v is None or pd.isna(v):
                vals.append(None)
            elif c in DECIMALS and DECIMALS[c]:
                vals.append(round(float(v), DECIMALS[c]))
            else:
                vals.append(int(round(float(v))))
        rows.append([r["player_id"], r["player_name"], tidx[r["team_code"]], r.get("position") or ""] + vals)
    return {"season": season, "label": C.season_label(season), "cols": PLAYER_COLS, "rows": rows,
            "teams": [[t, tinfo.loc[t, "short_name"], cidx[tinfo.loc[t, "conf_id"]]] for t in teams],
            "confs": [_conf_short(ts[ts.conf_id == c]["conf_name"].iloc[0]) for c in confs]}


def render_players(season: str, seasons: list[str], data_src: str) -> str:
    body = f"""
{tabs("Player stats", up="../", season=season, latest=seasons[-1])}
<header class="page-head">
  <h1>College basketball {C.season_label(season)} player stats</h1>
  <p class="meta">Division I players, the whole season. Click a column to sort; per-game numbers unless noted.</p>
</header>
<main id="cb-players">
<details class="filters" id="filters">
<summary><span class="filters-title">Filters</span> <span class="muted" id="filter-summary"></span></summary>
<div class="controls">
  {season_select(season, seasons, "players.html", "../")}
  <label>Conference <select id="f-conf"><option value="-1">All conferences</option></select></label>
  <label>Team <select id="f-team"><option value="-1">All teams</option></select></label>
</div>
<div class="controls">
  <label>Min. games <input type="number" id="f-games" min="0" value="10"></label>
  <label>Min. minutes per game <input type="number" id="f-min" min="0" value="10"></label>
  <label>Player <input type="search" id="f-name" placeholder="Name"></label>
</div>
</details>
<div class="controls">
  <div class="seg" role="group" aria-label="Table view" id="view-seg">
    <button type="button" data-view="basic" aria-pressed="true">Basic</button>
    <button type="button" data-view="shooting" aria-pressed="false">Shooting</button>
    <button type="button" data-view="advanced" aria-pressed="false">Advanced</button>
    <button type="button" data-view="creation" aria-pressed="false" title="Assisted and unassisted makes: who creates his own shot">Creation</button>
  </div>
  <div class="seg" role="group" aria-label="Units" id="unit-seg">
    <button type="button" data-unit="game" aria-pressed="true">Per game</button>
    <button type="button" data-unit="total" aria-pressed="false">Totals</button>
    <button type="button" data-unit="per40" aria-pressed="false">Per 40 min.</button>
  </div>
  <span class="muted" id="count"></span>
  <button type="button" class="link-btn" id="csv">Download CSV</button>
</div>
<div class="table-wrap"><table class="tsort" id="player-table"></table></div>
<div class="controls"><button type="button" class="link-btn" id="more">Show more</button></div>
<noscript><p>This page needs JavaScript to show the table.</p></noscript>
</main>
<footer><p>Same categories as the EuroLeague player table, without clutch stats. PIR = points + rebounds + assists +
steals + blocks − missed shots − turnovers − fouls (ESPN doesn't record fouls drawn or shots blocked against a
player, which the EuroLeague's PIR also counts). USG% = share of team possessions a player used while on court:
(FGA + 0.44 × FTA + TOV) ÷ the team's total while he played. TS% = PTS ÷ (2 × (FGA + 0.44 × FTA)).
eFG% = (FGM + 0.5 × 3PM) ÷ FGA. FT rate = FTA per 100 FGA. +/− is the on-court point margin, from the
play-by-play substitutions. A make is assisted when ESPN's play-by-play names a passer on it. On/off: the team's
points scored and allowed per 100 possessions with him on the court (ON) and on the bench (OFF), in the games he
played, from the five-man stints in the play-by-play; ON/OFF = ON NET − OFF NET. Win shares (WS) follow
Basketball-Reference's method with Division I averages, game by game. RAPM is his effect on the scoring margin per
100 possessions adjusted for teammates and opponents, a ridge regression over every stint of the season. +/−, on/off
and RAPM need ESPN's substitution log, which starts with the 2025-26 season, so earlier seasons leave them out.
Click a player's name for his player card: game log, trend, shot chart and percentile ranks. {FOOT}</p></footer>
<script defer src="{data_src}"></script>
<script defer src="../../assets/college.js"></script>
<script defer src="../../assets/collegecard.js"></script>"""
    return page(f"College basketball {C.season_label(season)} player stats", body, depth=2)


# --------------------------------------------------------------------------
# Team pages
# --------------------------------------------------------------------------
B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def zone_averages(shots: pd.DataFrame) -> dict:
    s = shots[shots["zone"].notna()]
    g = s.groupby("zone").agg(fga=("made", "size"), fgm=("made", "sum"))
    total = g["fga"].sum()
    return {z: [round(float(g.loc[z, "fgm"] / g.loc[z, "fga"]), 4), round(float(g.loc[z, "fga"] / total), 4)]
            for z in C.ZONES if z in g.index}


def team_files(season: str) -> dict[str, dict]:
    ts = C.load("team_season", season)
    games = C.load("games", season)
    ps = C.load("player_season", season)
    pb = C.load("player_boxscores", season)
    pb = pb[pb["did_play"]]
    box_by_team = {t: d for t, d in pb.groupby("team_code")}
    shots = C.load("shots", season)
    located = shots.groupby("team_code")["x"].agg(lambda v: v.notna().sum()).to_dict()
    attempts = shots.groupby("team_code").size().to_dict()
    shots = shots[shots["x"].notna() & shots["y"].notna()]
    tb = C.load("team_boxscores", season)[["game_code", "team_code", "opp_code"]]
    shots = shots.merge(tb, on=["game_code", "team_code"], how="left")
    league = zone_averages(shots[shots["team_code"].isin(set(ts["team_code"]))])
    names = dict(zip(games["home_code"], games["home_name"])) | dict(zip(games["away_code"], games["away_name"]))
    info = ts.set_index("team_code")
    short = info["short_name"].to_dict()
    ranks = {c: info[c].rank(ascending=asc, method="min") for c, asc in
             (("adj_ortg", False), ("adj_drtg", True), ("pace", False), ("sos", False), ("efg_pct", False),
              ("opp_efg_pct", True), ("tov_pct", True), ("opp_tov_pct", False), ("oreb_pct", False),
              ("dreb_pct", False), ("ft_rate", False), ("opp_ft_rate", True), ("fg3a_rate", False))}
    by_team_shots = {t: d for t, d in shots.groupby("team_code")}
    by_opp_shots = {t: d for t, d in shots.groupby("opp_code")}
    out = {}
    for t, r in info.iterrows():
        roster = ps[ps["team_code"] == t].sort_values("minutes", ascending=False)
        pidx = {p: i for i, p in enumerate(roster["player_id"])}
        players = [[p.player_id, p.player_name, p.position or "", int(p.games), int(p.starts), _r(p.minutes_pg),
                    _r(p.pts_pg), _r(p.reb_pg), _r(p.ast_pg), _r(p.stl_pg), _r(p.blk_pg), _r100(p.fg_pct),
                    int(p.fg3m), int(p.fg3a), _r100(p.fg3_pct), _r100(p.ft_pct), _r100(p.ts_pct), _r(p.usg_pct),
                    _r(p.plus_minus_pg)] for p in roster.itertuples()]
        g = games[(games["home_code"] == t) | (games["away_code"] == t)]
        gidx = {code: i for i, code in enumerate(g["game_code"])}
        glog = []
        for x in g.itertuples():
            home = x.home_code == t
            opp = x.away_code if home else x.home_code
            us, them = (x.home_score, x.away_score) if home else (x.away_score, x.home_score)
            glog.append([f"{pd.Timestamp(x.utc_date):%Y-%m-%d}", opp, short.get(opp) or names.get(opp, opp),
                         "N" if x.is_neutral_venue else ("H" if home else "A"), int(us), int(them),
                         PHASE_LABEL.get(x.phase, x.phase), x.phase_name if x.phase != "RS" else "",
                         1 if opp in info.index else 0])
        own = by_team_shots.get(t, shots.iloc[:0])
        allowed = by_opp_shots.get(t, shots.iloc[:0])
        out[t] = {
            "id": t, "name": r["name"], "short": r["short_name"], "abbr": r["abbr"], "conf": r["conf_name"],
            "logo": [r["logo"], r["logo_dark"]], "season": season, "label": C.season_label(season),
            "teams": len(info),
            "rec": [int(r["wins"]), int(r["losses"]), int(r["conf_wins"]), int(r["conf_losses"])],
            "rat": {c: _r(r[c]) for c in ("adj_net", "adj_ortg", "adj_drtg", "sos", "pace", "ortg", "drtg")}
            | {c: _r100(r[c]) for c in ("efg_pct", "opp_efg_pct", "tov_pct", "opp_tov_pct", "oreb_pct", "dreb_pct",
                                         "ft_rate", "opp_ft_rate", "fg3a_rate")},
            "rank": {"adj_net": int(r["adj_rank"])} | {c: int(v[t]) for c, v in ranks.items()},
            "players": players, "games": glog, "box": box_rows(box_by_team.get(t), gidx, pidx), "league": league,
            "fga": int(attempts.get(t, 0)), "located": int(located.get(t, 0)),
            "shots": pack_shots(own, pidx), "allowed": pack_shots(allowed, {}),
        }
    return out


# one row per player per game, for the player card (collegecard.js): [game index in "games", roster index] + these
BOX_COLS = ["is_starter", "minutes", "pts", "fg2m", "fg2a", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "stl", "blk",
            "tov", "pf", "pir", "plus_minus"]


def box_rows(pb: pd.DataFrame | None, gidx: dict, pidx: dict) -> list[list]:
    if pb is None or pb.empty:
        return []
    pb = pb[pb["game_code"].isin(gidx) & pb["player_id"].isin(pidx)]
    out = []
    for r in pb[["game_code", "player_id"] + BOX_COLS].itertuples(index=False):
        row = [gidx[r[0]], pidx[r[1]]]
        for v in r[2:]:
            row.append(None if v is None or pd.isna(v) else int(round(float(v))))
        out.append(row)
    return out


def _r(x, d=1):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), d)


def _r100(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(100 * float(x), 1)


def pack_shots(s: pd.DataFrame, pidx: dict) -> str:
    """Four characters per shot: x (feet, 0-63), y (feet from the baseline + 6, 0-63; see college.BASELINE_Y), flags
    (made + 2 × three + 4 × zone index) and the shooter's index in the roster (63 = not on the roster)."""
    zi = {z: i for i, z in enumerate(C.ZONES)}
    out = []
    for x, y, m, t, z, p in zip(s["x"], s["y"], s["made"], s["shot_type"], s["zone"], s["player_id"]):
        xi = int(min(63, max(0, round(x))))
        yi = int(min(63, max(0, round(y - C.BASELINE_Y) + 6)))
        fl = int(m) + 2 * (t == "3PT") + 4 * zi.get(z, 0)
        out.append(B64[xi] + B64[yi] + B64[fl] + B64[min(63, pidx.get(p, 63))])
    return "".join(out)


def render_team_page(season: str, seasons: list[str], ts: pd.DataFrame, players_src: str = "data/players.js") -> str:
    """One page for every team: the script reads ?t=<id> and loads data/teams/<id>.js. Without it, a team list."""
    confs = ts.groupby(["conf_id", "conf_name"])["adj_net"].mean().reset_index().sort_values("conf_name")
    lists = []
    for c in confs.itertuples():
        t = ts[ts["conf_id"] == c.conf_id].sort_values("short_name")
        items = "".join(f'<li><a class="team-cell" href="?t={r["team_code"]}">{logo(r)}{escape(r["short_name"])}</a></li>'
                        for r in t.to_dict("records"))
        lists.append(f'<div><h3>{escape(_conf_short(c.conf_name))}</h3><ul class="team-list">{items}</ul></div>')
    body = f"""
{tabs("Teams", up="../", season=season, latest=seasons[-1])}
<header class="page-head" id="team-head">
  <h1>College basketball {C.season_label(season)} teams</h1>
  <p class="meta">Pick a team for its ratings, roster, games and shot chart.</p>
</header>
<main id="cb-team" data-players="{players_src}">
<div class="controls">{season_select(season, seasons, "team.html", "../")}</div>
<div id="team-list" class="team-grid">{"".join(lists)}</div>
<div id="team-body" hidden>
  <div class="tiles" id="tiles"></div>
  <section id="roster"><h2>Players</h2><div class="table-wrap"><table class="tsort" id="roster-table"></table></div></section>
  <section id="shots"><h2>Shot chart</h2>
    <div class="controls">
      <div class="seg" role="group" aria-label="Whose shots" id="side-seg">
        <button type="button" data-side="off" aria-pressed="true">Shots taken</button>
        <button type="button" data-side="def" aria-pressed="false">Shots allowed</button>
      </div>
      <label id="player-wrap">Player <select id="f-player"><option value="-1">All players</option></select></label>
      <div class="seg" role="group" aria-label="Chart view" id="view-seg">
        <button type="button" data-view="zones" aria-pressed="true">Zones</button>
        <button type="button" data-view="dots" aria-pressed="false">Every shot</button>
      </div>
    </div>
    <div class="court-layout">
      <figure class="court-fig"><div class="legend" id="legend"></div><div id="court"></div>
        <figcaption id="caption"></figcaption></figure>
      <aside class="zone-panel"><h3>By zone</h3><div class="table-wrap"><table id="zone-table"></table></div></aside>
    </div>
  </section>
  <section id="games"><h2>Games</h2><div class="table-wrap"><table class="tsort" id="games-table"></table></div></section>
</div>
<noscript><p>This page needs JavaScript to show a team.</p></noscript>
</main>
<footer><p>Ranks are among all {len(ts)} Division I teams. Shot zones: rim (within 4 ft of the basket), rest of
the paint, mid-range, corner threes and above-the-break threes; Division I average is every D-I team's shots in
that zone. Court drawn to NCAA men's dimensions (three-point line 22 ft 1¾ in). Click a player's name for
his player card. {FOOT}</p></footer>
<script defer src="../../assets/college.js"></script>
<script defer src="../../assets/collegecard.js"></script>"""
    return page(f"College basketball {C.season_label(season)} teams", body, depth=2)


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------


def build(seasons: list[str] | None = None, site_dir: Path | None = None) -> list[Path]:
    site_dir = site_dir or S.SITE_DIR
    on_disk = C.available_seasons()
    if not on_disk:
        log.warning("no college seasons on disk (data/college/)")
        return []
    root = site_dir / "college"
    written = []
    for season in seasons or on_disk:
        out = root / season
        (out / "data" / "teams").mkdir(parents=True, exist_ok=True)
        ts = C.load("team_season", season)
        pages = {"standings.html": render_standings(season, on_disk, up="../"),
                 "teams.html": render_teams(season, on_disk)}
        if has_rankings(season):
            pages["rankings.html"] = render_rankings(season, on_disk)
        pdata = players_data(season)
        blob = "window.CB_PLAYERS = " + json.dumps(pdata, separators=(",", ":")).replace("</", "<\\/") + ";\n"
        R.write_data_script("college-" + season, "players", out / "data" / "players.js", blob)
        pages["players.html"] = render_players(season, on_disk, R.data_src("college-" + season, "players"))
        pages["team.html"] = render_team_page(season, on_disk, ts, R.data_src("college-" + season, "players"))
        files = team_files(season)
        old = {p.name for p in (out / "data" / "teams").glob("*.js")}
        for t, d in files.items():
            (out / "data" / "teams" / f"{t}.js").write_text(
                "window.CB_TEAM = " + json.dumps(d, separators=(",", ":")).replace("</", "<\\/") + ";\n")
            old.discard(f"{t}.js")
        for name in old:
            (out / "data" / "teams" / name).unlink()
        for name, html in pages.items():
            (out / name).write_text(html)
            written.append(out / name)
        log.info("college %s: %d team files", season, len(files))
    (root / "index.html").write_text(render_standings(on_disk[-1], on_disk, up=""))
    written.append(root / "index.html")
    S.write_assets(site_dir)
    return written
