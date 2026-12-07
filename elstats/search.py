"""Site-wide search: one small index of every team and player, ``site/assets/search-index.js``.

The search box in the site bar (see ``report.tabs`` and ``site.JS``) loads the index the first
time it opens, so pages pay nothing until someone searches. A team links to its page in the
latest season it played; a player to the player stats page of their latest season, with their
player card open (``players.html#player-<id>``).

    window.EL_SEARCH = {
      "seasons": [["E2026", "2026-27"], ...],                  # newest first
      "teams":   [[code, short name, full name, season index], ...],
      "players": [[name, player id, season index, team short name(s), seasons played], ...],
    }

The NCAA pages (college_site.py) have their own index, ``site/assets/college-search-index.js``, in the same
shape plus ``"urls"``: where a team or player links to, from site/college/ (``{s}`` season, ``{c}`` team id,
``{p}`` player id). A team links to its team page in its latest season; a player to the player stats page of
their latest season with ``#player-<id>``.
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache

from . import report as R

FILE = "search-index.js"
COLLEGE_FILE = "college-search-index.js"


@lru_cache(maxsize=1)
def index_js() -> str:
    seasons = sorted(R.available_seasons(), reverse=True)
    si = {s: i for i, s in enumerate(seasons)}
    teams: dict[str, list] = {}
    players: dict[str, list] = {}
    for s in reversed(seasons):  # oldest first, so the latest season wins
        g = R.load("games", s)
        names = dict(zip(g["home_code"], g["home_name"])) | dict(zip(g["away_code"], g["away_name"]))
        for code in sorted(set(g["home_code"]) | set(g["away_code"])):
            teams[code] = [code, R.team_label(code, names), names.get(code, code), si[s]]
        pb = R.load("player_boxscores", s)
        pb = pb[pb["minutes"] > 0].sort_values("game_code")
        for pid, grp in pb.groupby("player_id", sort=False):
            codes = list(dict.fromkeys(grp["team_code"]))
            prev = players.get(pid)
            players[pid] = [R.player_label(grp["player_name"].iloc[-1]), pid, si[s],
                            " / ".join(R.team_label(c, names) for c in codes), (prev[4] if prev else 0) + 1]
    data = {"seasons": [[s, R.season_label(s)] for s in seasons],
            "teams": sorted(teams.values(), key=lambda t: (t[3], t[1])),
            "players": sorted(players.values(), key=lambda p: (p[2], p[0]))}
    return "window.EL_SEARCH = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"


def index_src(up: str = "") -> str:
    """The index's URL from a page ``up`` levels below the site root, with a content hash so browsers refetch it when it changes."""
    try:
        v = hashlib.sha256(index_js().encode()).hexdigest()[:10]
    except Exception:  # no data on disk (some tests): the box still opens, with nothing to find
        return f"{up}assets/{FILE}"
    return f"{up}assets/{FILE}?v={v}"


@lru_cache(maxsize=1)
def college_index_js() -> str:
    from . import college as C
    seasons = sorted(C.available_seasons(), reverse=True)
    si = {s: i for i, s in enumerate(seasons)}
    teams: dict[str, list] = {}
    players: dict[str, list] = {}
    for s in reversed(seasons):  # oldest first, so the latest season wins
        ts = C.load("team_season", s)  # Division I teams only
        short = dict(zip(ts["team_code"], ts["short_name"]))
        for r in ts.itertuples():
            teams[r.team_code] = [r.team_code, r.short_name or r.name, r.name, si[s]]
        ps = C.load("player_season", s)
        ps = ps[(ps["minutes"] > 0) & ps["team_code"].isin(short)].sort_values("minutes")
        for pid, grp in ps.groupby("player_id", sort=False):  # a transfer mid-season has a row per team
            prev = players.get(pid)
            players[pid] = [grp["player_name"].iloc[-1], str(pid), si[s],
                            " / ".join(short[t] for t in dict.fromkeys(grp["team_code"].iloc[::-1])),
                            (prev[4] if prev else 0) + 1]
    data = {"seasons": [[s, C.season_label(s)] for s in seasons],
            "urls": {"team": "{s}/team.html?t={c}", "player": "{s}/players.html#player-{p}"},
            "teams": sorted(teams.values(), key=lambda t: (t[3], t[1])),
            "players": sorted(players.values(), key=lambda p: (p[2], p[0]))}
    return "window.EL_SEARCH = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"


def college_index_src(up: str = "") -> str:
    """The NCAA index's URL from a page ``up`` levels below the site root (see index_src)."""
    try:
        v = hashlib.sha256(college_index_js().encode()).hexdigest()[:10]
    except Exception:
        return f"{up}assets/{COLLEGE_FILE}"
    return f"{up}assets/{COLLEGE_FILE}?v={v}"
