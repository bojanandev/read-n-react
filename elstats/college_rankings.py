"""NCAA men's basketball rankings: the NET (ncaa.com) and the AP and Coaches polls (ESPN).

    data/college/<season>/net.parquet     the NCAA Evaluation Tool, as ncaa.com shows it: rank, record,
                                          road/neutral/home/non-D1 records and Quad 1-4 records
    data/college/<season>/polls.parquet   AP Top 25 and Coaches Poll: the ranked teams, the others receiving
                                          votes and the teams that dropped out

Both are snapshots: each run of ``college sync`` for the current season replaces them, so once a season is over its
files hold the final NET and the last polls. Neither source has a history we can fetch, so seasons that ended before
this was added have no rankings.

The NET lists schools by the NCAA's short names ("Miami (FL)", "Southern California"); ``match_names`` ties them to
ESPN team ids so the rows link to our team pages.
"""
from __future__ import annotations

import html as H
import logging
import re
import unicodedata
from datetime import datetime

import pandas as pd

from . import college as C

log = logging.getLogger("elstats")

NET_URL = "https://www.ncaa.com/rankings/basketball-men/d1/ncaa-mens-basketball-net-rankings"
POLLS_URL = f"{C.SITE_API}/rankings"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
POLLS = {"ap": "AP Top 25", "usa": "Coaches Poll"}

NET_COLS = {"Rank": "rank", "School": "school", "Record": "record", "Conf": "conf", "Road": "road",
            "Neutral": "neutral", "Home": "home", "Non-Div I": "non_d1", "Prev": "prev",
            "Quad 1": "q1", "Quad 2": "q2", "Quad 3": "q3", "Quad 4": "q4"}

# ncaa.com name -> ESPN location, where the two can't be matched by spelling alone
ALIASES = {
    "Southern California": "USC", "NIU": "Northern Illinois", "UNCW": "UNC Wilmington", "SFA": "Stephen F. Austin",
    "A&M-Corpus Christi": "Texas A&M-Corpus Christi", "San Jose St.": "San José State",
    "CSUN": "Cal State Northridge", "CSU Bakersfield": "Cal State Bakersfield", "Col. of Charleston": "Charleston",
    "UTRGV": "UT Rio Grande Valley", "Southern Miss.": "Southern Miss", "Southeastern La.": "SE Louisiana",
    "UNI": "Northern Iowa", "Central Conn. St.": "Central Connecticut", "LIU": "Long Island University",
    "Army West Point": "Army", "Mississippi Val.": "Mississippi Valley State", "UIW": "Incarnate Word",
    "Southern U.": "Southern", "ULM": "UL Monroe", "USC Upstate": "South Carolina Upstate",
    "UMES": "Maryland Eastern Shore", "Alcorn": "Alcorn State",
}
ABBREV = {"fla": "florida", "mich": "michigan", "ark": "arkansas", "ill": "illinois", "caro": "carolina",
          "ariz": "arizona", "ala": "alabama", "tenn": "tennessee", "ky": "kentucky", "wash": "washington",
          "la": "louisiana", "colo": "colorado", "conn": "connecticut", "ind": "indiana", "mo": "missouri",
          "ga": "georgia", "val": "valley", "miss": "mississippi", "okla": "oklahoma", "neb": "nebraska",
          "cal": "california"}


# --------------------------------------------------------------------------
# Fetch
# --------------------------------------------------------------------------
def fetch(client: C.Client, season: str) -> dict[str, int]:
    """Download and store the NET and the polls. Each source is optional: a failure is logged, not raised,
    so a broken ncaa.com page never stops the box score refresh."""
    out = {}
    teams = _teams(season)
    try:
        r = client.http.get(NET_URL, timeout=client.timeout,
                            headers={"User-Agent": BROWSER_UA, "Accept": "text/html"})
        r.raise_for_status()
        net = parse_net(r.text)
        net["team_code"] = match_names(net["school"], teams)
        _save(net, season, "net")
        out["net"] = len(net)
    except Exception as e:  # noqa: BLE001
        log.warning("%s: NET rankings not updated: %s", season, e)
    try:
        polls = parse_polls(client.get(POLLS_URL))
        if polls["season_year"].ne(C.espn_year(season)).any():
            raise ValueError("ESPN's polls are for another season")
        _save(polls, season, "polls")
        out["polls"] = len(polls)
    except Exception as e:  # noqa: BLE001
        log.warning("%s: polls not updated: %s", season, e)
    return out


def _teams(season: str) -> pd.DataFrame:
    """ESPN's team list for the season, from the cached standings (with each team's location name)."""
    raw = C._read_json(C.raw_dir(season) / "standings.json")
    rows = [{"team_code": e["team"]["id"], "location": e["team"].get("location"),
             "short_name": e["team"].get("shortDisplayName"), "nickname": e["team"].get("nickname")}
            for conf in raw.get("children", []) for e in conf.get("standings", {}).get("entries", [])]
    return pd.DataFrame(rows).drop_duplicates("team_code")


def _save(df: pd.DataFrame, season: str, name: str) -> None:
    d = C.processed_dir(season)
    d.mkdir(parents=True, exist_ok=True)
    df.to_parquet(d / f"{name}.parquet", index=False, compression="zstd")


def load(season: str, name: str) -> pd.DataFrame | None:
    p = C.processed_dir(season) / f"{name}.parquet"
    return pd.read_parquet(p) if p.exists() else None


# --------------------------------------------------------------------------
# Parse
# --------------------------------------------------------------------------
def _text(cell: str) -> str:
    return H.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", cell))).strip()


def parse_net(page: str) -> pd.DataFrame:
    """The NET table of ncaa.com's rankings page, one row per team, plus ``through`` (the last game day counted)."""
    m = re.search(r"<table[^>]*>(.*?)</table>", page, re.S)
    if not m:
        raise ValueError("no table on the NET page")
    head = [_text(c) for c in re.findall(r"<th[^>]*>(.*?)</th>", m.group(1), re.S)]
    missing = set(NET_COLS) - set(head)
    if missing:
        raise ValueError(f"NET table without {sorted(missing)}: {head}")
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), re.S):
        cells = [_text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) == len(head):
            rows.append({NET_COLS[h]: v for h, v in zip(head, cells) if h in NET_COLS})
    if len(rows) < 300:
        raise ValueError(f"NET table has {len(rows)} rows")
    df = pd.DataFrame(rows)
    df["rank"] = df["rank"].astype(int)
    df["prev"] = pd.to_numeric(df["prev"], errors="coerce").astype("Int64")
    t = re.search(r'rankings-last-updated">\s*([^<]*?)\s*<', page)
    df["through"] = _through_date(t.group(1) if t else "")
    return df


def _through_date(text: str):
    """"Through Games Dec. 06 2026" -> 2026-12-06 (None when ncaa.com changes the wording)."""
    m = re.search(r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})", text)
    if not m:
        return None
    try:
        return datetime.strptime(" ".join(m.groups()).title(), "%b %d %Y").date().isoformat()
    except ValueError:
        return None


def parse_polls(data: dict) -> pd.DataFrame:
    """ESPN's current AP and Coaches polls: ranked teams, others receiving votes and teams that dropped out."""
    rows = []
    for r in data.get("rankings", []):
        poll = r.get("type")
        if poll not in POLLS:
            continue
        occ = r.get("occurrence") or {}
        base = {"poll": poll, "poll_name": POLLS[poll], "week": occ.get("displayValue"),
                "date": (r.get("date") or "")[:10], "season_year": (r.get("season") or {}).get("year")}
        for status, key in (("ranked", "ranks"), ("others", "others"), ("dropped", "droppedOut")):
            for e in r.get(key, []):
                t = e.get("team", {})
                rows.append(base | {"status": status, "rank": e.get("current") or None,
                                    "prev": e.get("previous") or None, "points": e.get("points"),
                                    "first_place": e.get("firstPlaceVotes") or 0, "trend": e.get("trend"),
                                    "record": e.get("recordSummary"), "team_code": t.get("id"),
                                    "team_name": t.get("location") or t.get("nickname")})
    if not rows:
        raise ValueError("no AP or Coaches poll in ESPN's rankings")
    df = pd.DataFrame(rows)
    for c in ("rank", "prev"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    return df


# --------------------------------------------------------------------------
# Names
# --------------------------------------------------------------------------
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().replace("&amp;", "&")
    s = re.sub(r"\b([a-z]+)\.", lambda m: ABBREV.get(m.group(1), m.group(1)), s)
    s = re.sub(r"\bsaint\b", "st", s)
    s = re.sub(r"\bstate\b", "st", s)
    s = re.sub(r"\buniversity\b", "", s)
    return re.sub(r"[^a-z0-9&]", "", s)


def match_names(names: pd.Series, teams: pd.DataFrame) -> list[str | None]:
    """ESPN team id for each ncaa.com school name, None where nothing fits."""
    idx: dict[str, str] = {}
    for col in ("location", "short_name", "nickname"):
        for code, n in zip(teams["team_code"], teams[col]):
            if isinstance(n, str) and n:
                idx.setdefault(_norm(n), code)
    out, missed = [], []
    for n in names:
        found = None
        for cand in (ALIASES.get(n, n), re.sub(r"\s*\(.*\)", "", n)):
            found = idx.get(_norm(cand))
            if found:
                break
        out.append(found)
        if not found:
            missed.append(n)
    if missed:
        log.warning("NET: no ESPN team for %s", ", ".join(missed))
    return out
