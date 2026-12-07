"""NCAA men's college basketball (Division I) from ESPN's free API (site.api.espn.com, no key).

Writes the same base tables as the EuroLeague pipeline (games, team_boxscores, player_boxscores, shots),
so ``advanced.py`` computes possessions, ratings and four factors for college games unchanged. Plus:

    teams        one row per Division I team: name, abbreviation, conference, logo, colour
    team_season  one row per Division I team: record, raw and opponent-adjusted ratings, four factors
    player_season  one row per player per team: totals, averages and advanced rates for the season, plus the
                   EuroLeague player table's other categories: assisted makes, win shares, on/off and RAPM
                   (on/off and RAPM from five-man stints in the play-by-play; see add_player_value)

Season codes are ``C<start year>``: ``C2024`` is 2024-25 (ESPN calls it season 2025). By default the last
three full seasons and the current one are kept; the current one is refreshed daily (.github/workflows/college.yml).

Layout on disk::

    data/raw/college/<season>/days/<YYYYMMDD>.json   that day's finished games (from the scoreboard)
    data/raw/college/<season>/games/<id>.json.gz      one game's box score, shots and plays, already trimmed
    data/college/<season>/<table>.parquet             the tables (committed)

Calls: one scoreboard per game day (about 150 a season), then one summary per game (about 6,000 a season).
A finished game never changes, so it is downloaded once. The raw cache is git-ignored.
"""
from __future__ import annotations

import gzip
import json
import logging
import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from . import advanced as A

log = logging.getLogger("elstats")

SITE_API = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball"
STANDINGS_API = "https://site.api.espn.com/apis/v2/sports/basketball/mens-college-basketball/standings"
D1_GROUP = 50  # ESPN's group id for all of Division I

DATA_DIR = Path(os.environ.get("ELSTATS_DATA_DIR", "data"))
TABLES = ["teams", "games", "team_boxscores", "player_boxscores", "shots", "team_advanced", "team_season",
          "player_season"]

# ESPN shot coordinates are feet: x across the court (0-50), y along it. Tip-ins sit at y = 1 and the shortest
# top-of-the-key threes at y = 24 (22.15 ft line), so the basket is at about y = 1.75, not 5.25 (its distance
# from the baseline): ESPN's y = 0 is about 3.5 ft in front of the baseline.
HOOP = (25.0, 1.75)
BASELINE_Y = HOOP[1] - 5.25  # the baseline in ESPN's y
REG_MINUTES = 200.0  # team minutes in a 40-minute game
OT_MINUTES = 25.0    # 5-minute overtime x 5 players
HOME_EDGE = 3.0      # home-court advantage in points per 100 possessions, split between offence and defence


# --------------------------------------------------------------------------
# Seasons
# --------------------------------------------------------------------------
def season_code(spec: str | int) -> str:
    s = str(spec).upper()
    return s if s.startswith("C") else f"C{s}"


def espn_year(season: str) -> int:
    """ESPN names a season by the year it ends: C2024 (2024-25) is 2025."""
    return int(season[1:]) + 1


def season_label(season: str) -> str:
    y = int(season[1:])
    return f"{y}-{str(y + 1)[2:]}"


def last_full_seasons(n: int = 3, today: date | None = None) -> list[str]:
    """The last ``n`` finished seasons. A season ends with the Final Four in early April."""
    today = today or datetime.now(timezone.utc).date()
    last_start = today.year - 1 if today.month >= 5 else today.year - 2
    return [f"C{y}" for y in range(last_start - n + 1, last_start + 1)]


def current_season(today: date | None = None) -> str:
    """The season under way (or the one just finished, until October): it starts in early November."""
    today = today or datetime.now(timezone.utc).date()
    return f"C{today.year if today.month >= 10 else today.year - 1}"


def default_seasons(today: date | None = None) -> list[str]:
    """The last 3 full seasons plus the current one."""
    out = last_full_seasons(3, today)
    cur = current_season(today)
    return out + [cur] if cur not in out else out


def raw_dir(season: str) -> Path:
    return DATA_DIR / "raw" / "college" / season


def processed_dir(season: str) -> Path:
    return DATA_DIR / "college" / season


def available_seasons() -> list[str]:
    root = DATA_DIR / "college"
    if not root.exists():
        return []
    return sorted(p.name for p in root.iterdir() if (p / "team_season.parquet").exists())


def load(table: str, season: str) -> pd.DataFrame:
    return pd.read_parquet(processed_dir(season) / f"{table}.parquet")


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------
class Client:
    """ESPN client with retries and a shared throttle (default: at most 5 requests a second)."""

    def __init__(self, min_interval: float = 0.2, timeout: float = 30.0):
        s = requests.Session()
        retry = Retry(total=6, backoff_factor=2.0, backoff_max=60, status_forcelist=(429, 500, 502, 503, 504),
                      allowed_methods=("GET",))
        s.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
        s.headers.update({"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) read-n-react stats",
                          "Accept": "application/json"})
        self.http, self.timeout, self.min_interval = s, timeout, min_interval
        self._lock, self._next_at = threading.Lock(), 0.0

    def get(self, url: str, **params) -> dict:
        with self._lock:
            wait = self._next_at - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._next_at = time.monotonic() + self.min_interval
        r = self.http.get(url, params=params, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def scoreboard(self, day: str) -> dict:
        return self.get(f"{SITE_API}/scoreboard", dates=day, groups=D1_GROUP, limit=500)

    def summary(self, game_id: str) -> dict:
        return self.get(f"{SITE_API}/summary", event=game_id)

    def standings(self, year: int) -> dict:
        return self.get(STANDINGS_API, season=year)


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".gz":
        with gzip.open(path, "wt") as f:
            json.dump(data, f, separators=(",", ":"))
    else:
        path.write_text(json.dumps(data, separators=(",", ":")))


def _read_json(path: Path):
    if path.suffix == ".gz":
        with gzip.open(path, "rt") as f:
            return json.load(f)
    return json.loads(path.read_text())


# --------------------------------------------------------------------------
# Parsing (pure functions of ESPN JSON, tested with fixtures)
# --------------------------------------------------------------------------
def _int(x, default=0):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return default


def _made_att(s: str) -> tuple[int, int]:
    if not s or "-" not in str(s):
        return 0, 0
    m, a = str(s).split("-", 1)
    return _int(m), _int(a)


def phase_of(event_season_type: int, comp_type: str, note: str) -> str:
    """RS regular season, CT conference tournament, NCAA the NCAA tournament (First Four on), POST other
    postseason events (NIT, CBI, ...)."""
    if event_season_type == 3:
        return "NCAA" if "men's basketball championship" in note.lower() else "POST"
    return "CT" if comp_type == "TRNMNT" else "RS"


PHASE_NAMES = {"RS": "Regular season", "CT": "Conference tournaments", "NCAA": "NCAA tournament",
               "POST": "Other postseason"}


def scoreboard_games(sb: dict) -> list[dict]:
    """Finished games on one scoreboard, as compact dicts (what the days/ cache holds)."""
    out = []
    for e in sb.get("events", []):
        c = e["competitions"][0]
        if not c.get("status", {}).get("type", {}).get("completed"):
            continue
        note = " / ".join(n.get("headline", "") for n in c.get("notes", []) if n.get("headline"))
        g = {"id": e["id"], "date": c.get("date") or e.get("date"),
             "season_type": _int(e.get("season", {}).get("type"), 2),
             "comp_type": c.get("type", {}).get("abbreviation", ""), "note": note,
             "conference_game": bool(c.get("conferenceCompetition")), "neutral": bool(c.get("neutralSite")),
             "venue": (c.get("venue") or {}).get("fullName"), "attendance": c.get("attendance"),
             "period": c.get("status", {}).get("period")}
        for t in c["competitors"]:
            side = "home" if t.get("homeAway") == "home" else "away"
            tm = t["team"]
            g[side] = {"id": tm["id"], "abbr": tm.get("abbreviation"), "name": tm.get("displayName"),
                       "short": tm.get("shortDisplayName") or tm.get("location"), "conf": tm.get("conferenceId"),
                       "score": _int(t.get("score")), "lines": [_int(x.get("value")) for x in t.get("linescores", [])]}
        if "home" in g and "away" in g:
            out.append(g)
    return out


def trim_summary(s: dict) -> dict:
    """Keep the parts of a summary the tables use: box score, plays (compact) and officials."""
    box = s.get("boxscore", {})
    teams = []
    for t in box.get("teams", []):
        teams.append({"id": t["team"]["id"],
                      "stats": {x["name"]: x.get("displayValue") for x in t.get("statistics", [])}})
    players = []
    for t in box.get("players", []):
        st = (t.get("statistics") or [{}])[0]
        names = st.get("names") or st.get("labels") or []
        for a in st.get("athletes", []):
            ath = a.get("athlete", {})
            players.append({"team": t["team"]["id"], "id": ath.get("id"), "name": ath.get("displayName"),
                            "jersey": ath.get("jersey"), "pos": (ath.get("position") or {}).get("abbreviation"),
                            "starter": bool(a.get("starter")), "dnp": bool(a.get("didNotPlay")),
                            "stats": dict(zip(names, a.get("stats") or []))})
    plays = []
    for p in s.get("plays", []):
        co = p.get("coordinate") or {}
        plays.append([p.get("sequenceNumber"), (p.get("period") or {}).get("number"),
                      (p.get("clock") or {}).get("displayValue"), (p.get("type") or {}).get("text"),
                      (p.get("team") or {}).get("id"),
                      [x.get("athlete", {}).get("id") for x in p.get("participants", [])],
                      1 if p.get("shootingPlay") else 0, 1 if p.get("scoringPlay") else 0, p.get("scoreValue"),
                      co.get("x"), co.get("y"), p.get("homeScore"), p.get("awayScore"), p.get("text")])
    officials = [o.get("displayName") or o.get("fullName") for o in (s.get("gameInfo") or {}).get("officials", [])]
    return {"teams": teams, "players": players, "plays": plays, "officials": [o for o in officials if o]}


PLAY_COLS = ["seq", "period", "clock", "type", "team", "athletes", "shooting", "scoring", "value", "x", "y",
             "home_score", "away_score", "text"]


def _clock_seconds(period: int, clock: str) -> int:
    """Seconds since tip-off: two 20-minute halves, then 5-minute overtimes."""
    try:
        m, s = str(clock).split(":")
        left = int(m) * 60 + int(float(s))
    except ValueError:
        left = 0
    if period <= 2:
        return (period - 1) * 1200 + 1200 - left
    return 2400 + (period - 3) * 300 + 300 - left


def game_tables(season: str, g: dict, s: dict, phase: str, rnd: int) -> tuple[list[dict], list[dict], list[dict]]:
    """Team box score rows, player box score rows and shot rows of one game (from a trimmed summary)."""
    code = int(g["id"])
    home, away = g["home"]["id"], g["away"]["id"]
    ot = max(0, len(g["home"]["lines"]) - 2)
    base = {"season": season, "game_code": code, "phase": phase, "round": rnd}
    team_rows = []
    for t in s["teams"]:
        st = t["stats"]
        tid = t["id"]
        fgm, fga = _made_att(st.get("fieldGoalsMade-fieldGoalsAttempted"))
        f3m, f3a = _made_att(st.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted"))
        ftm, fta = _made_att(st.get("freeThrowsMade-freeThrowsAttempted"))
        side, other = (g["home"], g["away"]) if tid == home else (g["away"], g["home"])
        row = {**base, "team_code": tid, "team_name": side["name"], "opp_code": other["id"], "is_home": tid == home,
               "minutes": REG_MINUTES + OT_MINUTES * ot, "pts": side["score"],
               "fg2m": fgm - f3m, "fg2a": fga - f3a, "fg3m": f3m, "fg3a": f3a, "ftm": ftm, "fta": fta,
               "oreb": _int(st.get("offensiveRebounds")), "dreb": _int(st.get("defensiveRebounds")),
               "reb": _int(st.get("totalRebounds")), "ast": _int(st.get("assists")), "stl": _int(st.get("steals")),
               "tov": _int(st.get("totalTurnovers", st.get("turnovers"))), "blk": _int(st.get("blocks")),
               "pf": _int(st.get("fouls")), "team_tov": _int(st.get("teamTurnovers")),
               "pts_h1": side["lines"][0] if side["lines"] else None,
               "pts_h2": side["lines"][1] if len(side["lines"]) > 1 else None,
               "pts_ot": sum(side["lines"][2:]), "opp_pts": other["score"], "won": side["score"] > other["score"]}
        row["pir"] = _pir(row)
        team_rows.append(row)

    player_rows = []
    for p in s["players"]:
        st = p["stats"]
        fgm, fga = _made_att(st.get("FG"))
        f3m, f3a = _made_att(st.get("3PT"))
        ftm, fta = _made_att(st.get("FT"))
        mins = _int(st.get("MIN"), None) if st else None
        tid = p["team"]
        row = {**base, "team_code": tid, "opp_code": away if tid == home else home, "is_home": tid == home,
               "player_id": p["id"], "player_name": p["name"], "position": p.get("pos"), "dorsal": p.get("jersey"),
               "is_starter": p["starter"], "minutes": float(mins) if mins else np.nan,
               "did_play": bool(mins) or (not p["dnp"] and bool(st)),
               "pts": _int(st.get("PTS")), "fg2m": fgm - f3m, "fg2a": fga - f3a, "fg3m": f3m, "fg3a": f3a,
               "ftm": ftm, "fta": fta, "oreb": _int(st.get("OREB")), "dreb": _int(st.get("DREB")),
               "reb": _int(st.get("REB")), "ast": _int(st.get("AST")), "stl": _int(st.get("STL")),
               "tov": _int(st.get("TO")), "blk": _int(st.get("BLK")), "pf": _int(st.get("PF"))}
        row["pir"] = _pir(row)
        player_rows.append(row)

    pm = plus_minus(s, home)
    for r in player_rows:
        r["plus_minus"] = pm.get(r["player_id"], 0) if r["did_play"] else 0

    shot_rows = []
    for pl in s["plays"]:
        p = dict(zip(PLAY_COLS, pl))
        if not p["shooting"] or "FreeThrow" in (p["type"] or "") or p["team"] is None:
            continue
        x, y = p["x"], p["y"]
        if x is None or y is None or abs(x) > 100 or abs(y) > 100:  # ESPN marks unknown spots with huge numbers
            x = y = None
        value = _int(p["value"], 2)
        athletes = p["athletes"] or []
        shot_rows.append({**base, "team_code": p["team"], "is_home": p["team"] == home,
                          "player_id": athletes[0] if athletes else None,
                          "assist_id": athletes[1] if p["scoring"] and len(athletes) > 1 else None,
                          "action": p["type"], "shot_type": "3PT" if value == 3 else "2PT", "made": bool(p["scoring"]),
                          "points": value if p["scoring"] else 0, "x": x, "y": y,
                          "dist": round(math.hypot(x - HOOP[0], y - HOOP[1]), 1) if x is not None else None,
                          "period": p["period"], "clock": p["clock"],
                          "seconds_elapsed": _clock_seconds(p["period"] or 1, p["clock"])})
    return team_rows, player_rows, shot_rows


def plus_minus(s: dict, home: str) -> dict[str, int]:
    """On-court point differential per player, following the substitutions in the play-by-play
    (starters from the box score; "X subbing in / out" plays). Score changes are read from the running score."""
    on = {}
    for p in s["players"]:
        if p["starter"]:
            on.setdefault(p["team"], set()).add(p["id"])
    pm: dict[str, int] = {}
    last_h = last_a = 0
    for pl in s["plays"]:
        p = dict(zip(PLAY_COLS, pl))
        if p["type"] == "Substitution" and p["athletes"] and p["team"]:
            who, txt = p["athletes"][0], p["text"] or ""
            if "subbing in" in txt:
                on.setdefault(p["team"], set()).add(who)
            elif "subbing out" in txt:
                on.setdefault(p["team"], set()).discard(who)
            continue
        h, a = _int(p["home_score"], last_h), _int(p["away_score"], last_a)
        dh, da = h - last_h, a - last_a
        if dh or da:
            for team, players in on.items():
                diff = (dh - da) if team == home else (da - dh)
                for pid in players:
                    pm[pid] = pm.get(pid, 0) + diff
        last_h, last_a = h, a
    return pm


def game_stints(g: dict, s: dict) -> list[dict]:
    """Stints of one game, in the shape of lineups.stints: one row per team per stretch with the same ten players
    on the court (game_code, team_code, opp_code, p1-p5, secs, pts, opp_pts, poss, opp_poss, stint).

    The fives start from the box score's starters and follow the "subbing in / out" plays, as for the plus-minus.
    Possessions per side are FGA + 0.44 × FTA − OREB + TOV counted from the plays. Stretches where either side
    doesn't have exactly five players (a substitution the scorer missed) are left out."""
    code = int(g["id"])
    home, away = g["home"]["id"], g["away"]["id"]
    subs = {pl[4] for pl in s["plays"] if pl[3] == "Substitution" and pl[5] and pl[5][0]}
    if not {home, away} <= subs:
        return []  # ESPN didn't log this game's substitutions: no stints (most games before 2025-26)
    on = {home: set(), away: set()}
    for p in s["players"]:
        if p["starter"] and p["team"] in on and p["id"]:
            on[p["team"]].add(p["id"])
    rows: list[dict] = []
    cur = {"t0": 0, "pts": {home: 0, away: 0}, "poss": {home: 0.0, away: 0.0}}
    n = [0]
    last_h = last_a = 0
    t_now = 0

    def close(t1):
        if all(len(on[x]) == 5 for x in (home, away)) and (t1 > cur["t0"] or any(cur["pts"].values())
                                                             or any(cur["poss"].values())):
            n[0] += 1
            for team, opp in ((home, away), (away, home)):
                five = sorted(on[team])
                rows.append({"game_code": code, "team_code": team, "opp_code": opp,
                             **{f"p{i + 1}": five[i] for i in range(5)}, "secs": max(0, t1 - cur["t0"]),
                             "pts": cur["pts"][team], "opp_pts": cur["pts"][opp], "poss": cur["poss"][team],
                             "opp_poss": cur["poss"][opp], "stint": n[0]})
        cur.update(t0=t1, pts={home: 0, away: 0}, poss={home: 0.0, away: 0.0})

    for pl in s["plays"]:
        p = dict(zip(PLAY_COLS, pl))
        t_now = _clock_seconds(p["period"] or 1, p["clock"])
        team, kind = p["team"], p["type"] or ""
        if kind == "Substitution" and p["athletes"] and team in on:
            who, txt = p["athletes"][0], p["text"] or ""
            if not who:
                continue
            if ("subbing in" in txt and who not in on[team]) or ("subbing out" in txt and who in on[team]):
                close(t_now)
                (on[team].add if "subbing in" in txt else on[team].discard)(who)
            continue
        h, a = _int(p["home_score"], last_h), _int(p["away_score"], last_a)
        if h > last_h:
            cur["pts"][home] += h - last_h
        if a > last_a:
            cur["pts"][away] += a - last_a
        last_h, last_a = max(h, last_h), max(a, last_a)
        if team not in on:
            continue
        if "FreeThrow" in kind:
            cur["poss"][team] += 0.44
        elif p["shooting"]:
            cur["poss"][team] += 1
        elif "Turnover" in kind:
            cur["poss"][team] += 1
        elif kind == "Offensive Rebound":
            cur["poss"][team] -= 1
    close(t_now)
    return rows


def _pir(r: dict) -> int:
    """Box-score efficiency (EuroLeague PIR without fouls drawn and blocks against, which ESPN doesn't give)."""
    fga, fgm = r["fg2a"] + r["fg3a"], r["fg2m"] + r["fg3m"]
    return (r["pts"] + r["reb"] + r["ast"] + r["stl"] + r["blk"] - (fga - fgm) - (r["fta"] - r["ftm"])
            - r["tov"] - r["pf"])


def zone_of(x: float | None, y: float | None, three: bool) -> str | None:
    """Rim (within 4 ft), Paint (rest of the 12-ft-wide lane), Mid-range, Corner 3, Above the break 3."""
    if x is None or y is None or (isinstance(x, float) and math.isnan(x)):
        return None
    if three:  # the corner three runs straight up the sideline until 4.7 ft past the basket
        return "Corner 3" if y < HOOP[1] + 4.7 and abs(x - HOOP[0]) > 18 else "Above the break 3"
    if math.hypot(x - HOOP[0], y - HOOP[1]) <= 4:
        return "Rim"
    if abs(x - HOOP[0]) <= 6 and y - BASELINE_Y <= 19:  # the lane: 12 ft wide, 19 ft from the baseline
        return "Paint"
    return "Mid-range"


ZONES = ["Rim", "Paint", "Mid-range", "Corner 3", "Above the break 3"]


def teams_table(standings: dict, season: str) -> pd.DataFrame:
    rows = []
    for conf in standings.get("children", []):
        for e in conf.get("standings", {}).get("entries", []):
            t = e["team"]
            logos = {tuple(sorted(l.get("rel", []))): l.get("href") for l in t.get("logos", [])}
            logo = next((h for rel, h in logos.items() if "default" in rel), None) or \
                f"https://a.espncdn.com/i/teamlogos/ncaa/500/{t['id']}.png"
            dark = next((h for rel, h in logos.items() if "dark" in rel), None) or \
                f"https://a.espncdn.com/i/teamlogos/ncaa/500-dark/{t['id']}.png"
            rows.append({"season": season, "team_code": t["id"], "abbr": t.get("abbreviation"),
                         "name": t.get("displayName"), "short_name": t.get("shortDisplayName") or t.get("location"),
                         "conf_id": conf.get("id"), "conf_abbr": conf.get("abbreviation"),
                         "conf_name": conf.get("name") or conf.get("shortName"), "logo": logo, "logo_dark": dark})
    return pd.DataFrame(rows).drop_duplicates("team_code")


# --------------------------------------------------------------------------
# Fetch
# --------------------------------------------------------------------------
def season_days(client: Client, season: str, today: date | None = None) -> list[str]:
    """Game days of the season (ESPN's calendar), up to yesterday."""
    today = today or datetime.now(timezone.utc).date()
    year = espn_year(season)
    sb = client.scoreboard(f"{year}0301")
    cal = (sb.get("leagues") or [{}])[0].get("calendar") or []
    days = []
    for d in cal:
        s = d if isinstance(d, str) else d.get("startDate", "")
        try:
            day = datetime.fromisoformat(s.replace("Z", "+00:00")).date()
        except ValueError:
            continue
        if day < today:
            days.append(day.strftime("%Y%m%d"))
    return sorted(set(days))


def fetch_season(client: Client, season: str, workers: int = 4, force: bool = False) -> dict:
    """Download the teams, every game day's scoreboard and every finished game's summary not cached yet."""
    rdir = raw_dir(season)
    _write_json(rdir / "standings.json", client.standings(espn_year(season)))
    days = season_days(client, season)
    day_dir = rdir / "days"
    # the last few days again, in case a late game or a score correction came in after the last run
    recent = (datetime.now(timezone.utc).date() - timedelta(days=3)).strftime("%Y%m%d")
    todo_days = [d for d in days if force or d >= recent or not (day_dir / f"{d}.json").exists()]
    log.info("%s: %d game days, %d to fetch", season, len(days), len(todo_days))

    def day_job(d):
        _write_json(day_dir / f"{d}.json", scoreboard_games(client.scoreboard(d)))

    failed = _run(workers, day_job, todo_days, "scoreboard")
    games = all_games(season)
    gdir = rdir / "games"
    todo = [g["id"] for g in games if force or not (gdir / f"{g['id']}.json.gz").exists()]
    log.info("%s: %d games, %d summaries to fetch", season, len(games), len(todo))

    def game_job(gid):
        _write_json(gdir / f"{gid}.json.gz", trim_summary(client.summary(gid)))

    failed += _run(workers, game_job, todo, "summary")
    return {"season": season, "days": len(days), "games": len(games), "fetched": len(todo),
            "failed": len(failed), "failed_ids": failed[:20]}


def _run(workers: int, fn, items: list, what: str) -> list:
    failed = []
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fn, it): it for it in items}
        for f in as_completed(futs):
            done += 1
            try:
                f.result()
            except Exception as e:  # noqa: BLE001 - keep going, report at the end
                failed.append(futs[f])
                log.warning("%s %s failed: %s", what, futs[f], e)
            if done % 500 == 0:
                log.info("%s: %d/%d", what, done, len(items))
    return failed


def all_games(season: str) -> list[dict]:
    seen, out = set(), []
    for p in sorted((raw_dir(season) / "days").glob("*.json")):
        for g in _read_json(p):
            if g["id"] not in seen:
                seen.add(g["id"])
                out.append(g)
    return out


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------
def build_season(season: str) -> dict[str, int]:
    rdir = raw_dir(season)
    teams = teams_table(_read_json(rdir / "standings.json"), season)
    games = all_games(season)
    if not games:
        raise SystemExit(f"{season}: no games cached; run `python -m elstats college fetch` first")
    first_day = min(datetime.fromisoformat(g["date"].replace("Z", "+00:00")) for g in games)
    grows, trows, prows, srows, strows = [], [], [], [], []
    with_box = with_subs = 0
    for g in games:
        path = rdir / "games" / f"{g['id']}.json.gz"
        when = datetime.fromisoformat(g["date"].replace("Z", "+00:00"))
        phase = phase_of(g["season_type"], g["comp_type"], g["note"])
        rnd = (when - first_day).days // 7 + 1  # week of the season
        h, a = g["home"], g["away"]
        ot = max(0, len(h["lines"]) - 2)
        grows.append({"season": season, "game_code": int(g["id"]), "game_id": g["id"], "phase": phase,
                      "phase_name": g["note"] or PHASE_NAMES[phase], "round": rnd, "played": True,
                      "utc_date": pd.Timestamp(when), "conference_game": g["conference_game"],
                      "is_neutral_venue": g["neutral"], "venue_name": g["venue"], "attendance": g["attendance"],
                      "home_code": h["id"], "home_name": h["name"], "home_score": h["score"],
                      "home_h1": (h["lines"] or [None])[0], "home_h2": h["lines"][1] if len(h["lines"]) > 1 else None,
                      "home_ot": sum(h["lines"][2:]), "away_code": a["id"], "away_name": a["name"],
                      "away_score": a["score"], "away_h1": (a["lines"] or [None])[0],
                      "away_h2": a["lines"][1] if len(a["lines"]) > 1 else None, "away_ot": sum(a["lines"][2:]),
                      "ot_periods": ot, "winner_code": h["id"] if h["score"] > a["score"] else a["id"],
                      "has_boxscore": path.exists()})
        if not path.exists():
            continue
        s = _read_json(path)
        if len(s["teams"]) != 2:
            grows[-1]["has_boxscore"] = False
            continue
        t, p, sh = game_tables(season, g, s, phase, rnd)
        trows += t
        prows += p
        srows += sh
        st = game_stints(g, s)
        strows += st
        with_box += 1
        with_subs += bool(st)
    games_df = pd.DataFrame(grows).sort_values(["utc_date", "game_code"]).reset_index(drop=True)
    tb = pd.DataFrame(trows)
    pb = pd.DataFrame(prows)
    shots = pd.DataFrame(srows)
    shots["zone"] = [zone_of(x, y, t == "3PT") for x, y, t in zip(shots["x"], shots["y"], shots["shot_type"])]
    for c in ("x", "y", "dist"):
        shots[c] = shots[c].astype("float32")

    ta = A.team_advanced(tb, games_df)
    pa = A.player_advanced(pb, tb, ta)
    ps = A.player_totals(pa, by=["season", "team_code", "player_id"])
    ps = _add_player_extras(ps, pb, teams)
    if with_subs < SUBS_SHARE * with_box:
        # without substitutions nobody knows who was on the court: no plus-minus, on/off or RAPM this season
        log.info("%s: substitutions logged in %d of %d games, so no +/-, on/off or RAPM", season, with_subs, with_box)
        strows = []
        ps[["plus_minus", "plus_minus_pg"]] = np.nan
    ps = add_player_value(season, ps, pb, tb, ta, shots, pd.DataFrame(strows))
    ts = team_season(tb, ta, games_df, teams)

    out = {"teams": teams, "games": games_df, "team_boxscores": tb, "player_boxscores": pb, "shots": shots,
           "team_advanced": ta, "team_season": ts, "player_season": ps}
    pdir = processed_dir(season)
    pdir.mkdir(parents=True, exist_ok=True)
    for name, df in out.items():
        df.to_parquet(pdir / f"{name}.parquet", index=False, compression="zstd")
    return {k: len(v) for k, v in out.items()}


def _add_player_extras(ps: pd.DataFrame, pb: pd.DataFrame, teams: pd.DataFrame) -> pd.DataFrame:
    played = pb[pb["minutes"] > 0]
    extra = played.groupby(["team_code", "player_id"]).agg(
        position=("position", "last"), stl=("stl", "sum"), blk=("blk", "sum"), oreb=("oreb", "sum"),
        dreb=("dreb", "sum"), pf=("pf", "sum"), fg2m=("fg2m", "sum"), fg2a=("fg2a", "sum")).reset_index()
    ps = ps.merge(extra, on=["team_code", "player_id"], how="left")
    for c in ("stl", "blk"):
        ps[f"{c}_pg"] = A._div(ps[c], ps["games"])
    ps["fg_pct"] = A._div(ps["fgm"], ps["fga"])
    ps["fg2_pct"] = A._div(ps["fg2m"], ps["fg2a"])
    return ps.merge(teams[["team_code", "abbr", "short_name", "conf_abbr"]], on="team_code", how="left")


SUBS_SHARE = 0.8  # share of games that must have their substitutions logged for on-court stats
VALUE_COLS = ["a2m", "a3m", "ows", "dws", "opts", "oopp", "oposs", "tpts", "topp", "tposs", "orapm", "drapm", "rapm",
              "rposs"]


def add_player_value(season: str, ps: pd.DataFrame, pb: pd.DataFrame, tb: pd.DataFrame, ta: pd.DataFrame,
                     shots: pd.DataFrame, stints: pd.DataFrame) -> pd.DataFrame:
    """The EuroLeague player table's extra categories, as season totals per player per team:

    a2m, a3m            assisted 2- and 3-point makes (ESPN names the passer on the made shot)
    ows, dws            win shares (elstats/winshares.py, Division I averages)
    opts, oopp, oposs   his team's points, points allowed and possessions with him on the court (from the stints)
    tpts, topp, tposs   the same for the whole of the games he was on the court in, so off = t − o
    orapm, drapm, rapm, rposs   RAPM fit on every stint of the season (elstats/rapm.py) and his on-court possessions
    """
    from . import onoff as OO
    from . import rapm as RA
    from . import winshares as WS
    key = ["team_code", "player_id"]
    made = shots[shots["made"]]
    ast = (made.assign(a2m=(made["shot_type"] == "2PT") & made["assist_id"].notna(),
                       a3m=(made["shot_type"] == "3PT") & made["assist_id"].notna())
           .groupby(key)[["a2m", "a3m"]].sum())
    # a broken box score line (ESPN has a few) can blow up Oliver's formulas: one game is worth at most a win
    ws = WS.player_games(season, pb, tb, ta)
    ws[["ows", "dws"]] = ws[["ows", "dws"]].clip(-1, 1)
    ws = ws.groupby(key)[["ows", "dws"]].sum()
    out = ps.set_index(key).join(ast).join(ws)
    if len(stints):
        on, team = OO.player_games(season, stints)
        on = on.merge(team, on=["game_code", "team_code"], how="left")
        out = out.join(on.groupby(key)[["opts", "oopp", "oposs", "tpts", "topp", "tposs"]].sum())
        r, lam = RA.season_rapm(season, stints)
        out = out.join(r.rename(columns={"poss": "rposs"}).set_index("player_id"), on="player_id")
    for c in VALUE_COLS:
        if c not in out:
            out[c] = np.nan
    for c in ("a2m", "a3m"):
        out[c] = out[c].fillna(0).astype(int)
    return out.reset_index()


SUMS = ["pts", "fgm", "fga", "fg2m", "fg2a", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "stl", "tov", "blk",
        "reb", "pf"]


def team_season(tb: pd.DataFrame, ta: pd.DataFrame, games: pd.DataFrame, teams: pd.DataFrame) -> pd.DataFrame:
    """Season line per Division I team: record (overall, conference regular season), raw and adjusted ratings."""
    d1 = set(teams["team_code"])
    t = A._add_shooting(tb.drop(columns=["opp_pts"]))
    opp = t[["game_code", "team_code"] + SUMS].rename(columns={c: f"opp_{c}" for c in SUMS + ["team_code"]})
    d = t.merge(opp, left_on=["game_code", "opp_code"], right_on=["game_code", "opp_team_code"])
    d = d.merge(ta[["game_code", "team_code", "poss"]], on=["game_code", "team_code"])
    d = d.merge(games[["game_code", "conference_game", "is_neutral_venue"]], on="game_code")
    d = d[d["team_code"].isin(d1)]
    agg = d.groupby("team_code")[SUMS + [f"opp_{c}" for c in SUMS] + ["poss", "minutes"]].sum()
    m = A._team_metrics(agg)
    rec = d.groupby("team_code").agg(games=("won", "size"), wins=("won", "sum"))
    conf = d[d["conference_game"] & (d["phase"] == "RS")].groupby("team_code").agg(
        conf_games=("won", "size"), conf_wins=("won", "sum"))
    # season totals, own and the opponents' (the team stats page's Basic view), then the rates
    out = teams.set_index("team_code").join(rec).join(conf).join(agg).join(m)
    out["poss_pg"] = out["poss"] / out["games"]
    out["ast100"] = 100 * out["ast"] / out["poss"]
    out["stocks"] = (out["stl"] + out["blk"]) / out["games"]
    out[["conf_games", "conf_wins"]] = out[["conf_games", "conf_wins"]].fillna(0).astype(int)
    out = out[out["games"].fillna(0) > 0]
    out["losses"] = (out["games"] - out["wins"]).astype(int)
    out["conf_losses"] = out["conf_games"] - out["conf_wins"]
    adj = adjusted_ratings(d[d["opp_code"].isin(d1)])
    out = out.join(adj)
    out["adj_rank"] = out["adj_net"].rank(ascending=False, method="min").astype("Int64")
    # what a team's conference looks like: average adjusted margin of its members
    out["conf_strength"] = out.groupby("conf_id")["adj_net"].transform("mean")
    return out.reset_index().sort_values("adj_rank").reset_index(drop=True)


def adjusted_ratings(d: pd.DataFrame, iterations: int = 30) -> pd.DataFrame:
    """Offensive and defensive ratings adjusted for opponent strength and venue (games between D1 teams).

    Iterative, KenPom-style: a team's adjusted offence is the average over its games of
    (points per 100 possessions) x (league average / opponent's adjusted defence), weighted by possessions,
    after taking the home-court edge out. Converges in a few dozen passes."""
    g = d[["team_code", "opp_code", "is_home", "is_neutral_venue", "pts", "opp_pts", "poss"]].copy()
    g = g[g["poss"] > 0]
    g["ortg"] = 100 * g["pts"] / g["poss"]
    g["drtg"] = 100 * g["opp_pts"] / g["poss"]
    venue = np.where(g["is_neutral_venue"], 0.0, np.where(g["is_home"], 1.0, -1.0))
    g["ortg"] -= venue * HOME_EDGE / 2
    g["drtg"] += venue * HOME_EDGE / 2
    avg = (g["ortg"] * g["poss"]).sum() / g["poss"].sum()
    w = g.groupby("team_code")["poss"].sum()
    adj_o = (g["ortg"] * g["poss"]).groupby(g["team_code"]).sum() / w
    adj_d = (g["drtg"] * g["poss"]).groupby(g["team_code"]).sum() / w
    for _ in range(iterations):
        od = g["opp_code"].map(adj_d).fillna(avg)
        oo = g["opp_code"].map(adj_o).fillna(avg)
        new_o = (g["ortg"] * avg / od * g["poss"]).groupby(g["team_code"]).sum() / w
        new_d = (g["drtg"] * avg / oo * g["poss"]).groupby(g["team_code"]).sum() / w
        adj_o, adj_d = new_o, new_d
    sos = (g["opp_code"].map(adj_o - adj_d) * g["poss"]).groupby(g["team_code"]).sum() / w
    return pd.DataFrame({"adj_ortg": adj_o, "adj_drtg": adj_d, "adj_net": adj_o - adj_d, "sos": sos})
