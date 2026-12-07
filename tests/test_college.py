import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from elstats import college as C

FIX = Path(__file__).parent / "fixtures"


def _game():
    return json.loads((FIX / "college_day_20250301.json").read_text())[0]


def _summary():
    return json.loads((FIX / "college_summary_401708421.json").read_text())


def test_game_tables_match_box_score():
    teams, players, shots = C.game_tables("C2024", _game(), _summary(), "RS", 17)
    by = {t["team_code"]: t for t in teams}
    aub, uk = by["2"], by["96"]  # Auburn won 94-78 at Kentucky
    assert (aub["pts"], aub["opp_pts"], aub["won"], aub["is_home"]) == (94, 78, True, False)
    assert aub["minutes"] == 200
    assert 2 * aub["fg2m"] + 3 * aub["fg3m"] + aub["ftm"] == 94
    assert 2 * uk["fg2m"] + 3 * uk["fg3m"] + uk["ftm"] == 78
    for t in ("2", "96"):
        assert sum(p["pts"] for p in players if p["team_code"] == t) == by[t]["pts"]
        # on-court margins add up to five players x the final margin
        margin = by[t]["pts"] - by[t]["opp_pts"]
        assert sum(p["plus_minus"] for p in players if p["team_code"] == t) == 5 * margin
        # every field goal in the box score is a located shot in the play-by-play
        s = [x for x in shots if x["team_code"] == t]
        assert sum(x["made"] for x in s) == by[t]["fg2m"] + by[t]["fg3m"]
        assert len(s) == by[t]["fg2a"] + by[t]["fg3a"]
        assert sum(x["shot_type"] == "3PT" for x in s) == by[t]["fg3a"]


def test_zone_and_phase():
    assert C.zone_of(25, 3, False) == "Rim"
    assert C.zone_of(26, 12, False) == "Paint"
    assert C.zone_of(10, 12, False) == "Mid-range"
    assert C.zone_of(2, 3, True) == "Corner 3"
    assert C.zone_of(25, 25, True) == "Above the break 3"
    assert C.zone_of(None, None, True) is None
    assert C.phase_of(2, "STD", "") == "RS"
    assert C.phase_of(2, "TRNMNT", "SEC Tournament - Final") == "CT"
    assert C.phase_of(3, "TRNMNT", "Men's Basketball Championship - Final Four") == "NCAA"
    assert C.phase_of(3, "TRNMNT", "NIT - Quarterfinal") == "POST"


def test_seasons():
    assert C.last_full_seasons(3, date(2026, 12, 6)) == ["C2023", "C2024", "C2025"]
    assert C.last_full_seasons(1, date(2026, 3, 1)) == ["C2024"]
    assert C.default_seasons(date(2026, 12, 6)) == ["C2023", "C2024", "C2025", "C2026"]
    assert C.default_seasons(date(2026, 6, 1)) == ["C2023", "C2024", "C2025"]
    assert C.espn_year("C2024") == 2025
    assert C.season_label("C2024") == "2024-25"
    assert C.season_code("2024") == "C2024"


def test_adjusted_ratings_recover_true_strength():
    # three teams, round robin twice (home and away); A is the best offence, C the worst defence
    true_o = {"A": 115.0, "B": 105.0, "C": 100.0}
    true_d = {"A": 100.0, "B": 98.0, "C": 112.0}
    avg = 105.0
    rows = []
    for t in true_o:
        for o in true_o:
            if t == o:
                continue
            for home in (True, False):
                edge = 1.5 if home else -1.5
                rows.append({"team_code": t, "opp_code": o, "is_home": home, "is_neutral_venue": False, "poss": 70,
                             "pts": 0.7 * (true_o[t] * true_d[o] / avg + edge),
                             "opp_pts": 0.7 * (true_o[o] * true_d[t] / avg - edge)})
    adj = C.adjusted_ratings(pd.DataFrame(rows))
    assert adj["adj_net"].idxmax() == "A"
    assert adj.loc["A", "adj_ortg"] > adj.loc["B", "adj_ortg"] > adj.loc["C", "adj_ortg"]
    assert adj.loc["C", "adj_drtg"] == adj["adj_drtg"].max()


def test_build_season_and_pages(tmp_path, monkeypatch):
    from elstats import college_site as CS
    monkeypatch.setattr(C, "DATA_DIR", tmp_path / "data")
    rdir = C.raw_dir("C2024")
    C._write_json(rdir / "days" / "20250301.json", [_game()])
    C._write_json(rdir / "standings.json", json.loads((FIX / "college_standings.json").read_text()))
    C._write_json(rdir / "games" / "401708421.json.gz", _summary())
    rows = C.build_season("C2024")
    assert rows["games"] == 1 and rows["team_boxscores"] == 2 and rows["team_season"] == 2
    ts = C.load("team_season", "C2024")
    assert set(ts["team_code"]) == {"2", "96"}
    assert ts.set_index("team_code").loc["2", "adj_rank"] == 1
    ps = C.load("player_season", "C2024")
    assert {"plus_minus_pg", "stl_pg", "fg_pct", "conf_abbr"} <= set(ps.columns)

    site = tmp_path / "site"
    written = CS.build(site_dir=site)
    assert site / "college" / "index.html" in written
    team = (site / "college" / "C2024" / "data" / "teams" / "2.js").read_text()
    d = json.loads(team[len("window.CB_TEAM = "):-2])
    assert d["rec"][:2] == [1, 0] and len(d["shots"]) == 4 * 56  # 4 characters a shot
    assert "Auburn" in (site / "college" / "C2024" / "standings.html").read_text()
    assert (site / "assets" / "college.js").exists()
    # the player card: a box score row per player per game, pointing into "games" and "players"
    assert (site / "assets" / "collegecard.js").exists()
    assert len(d["box"]) >= 5
    for b in d["box"]:
        assert len(b) == 2 + len(CS.BOX_COLS) and b[0] == 0 and 0 <= b[1] < len(d["players"])
    pts = {d["players"][b[1]][0]: b[4] for b in d["box"]}
    pb = C.load("player_boxscores", "C2024")
    pb = pb[(pb["team_code"] == "2") & pb["did_play"]]
    assert pts == dict(zip(pb["player_id"], pb["pts"]))
    assert sum(pts.values()) == d["games"][0][4]
    players = (site / "college" / "C2024" / "players.html").read_text()
    assert "collegecard.js" in players
    assert 'data-players="data/players.js' in (site / "college" / "C2024" / "team.html").read_text()


def test_stints_cover_the_game():
    rows = pd.DataFrame(C.game_stints(_game(), _summary()))
    by = rows.groupby("team_code")[["secs", "pts", "opp_pts"]].sum()
    assert by.loc["2"].tolist() == [2400, 94, 78] and by.loc["96"].tolist() == [2400, 78, 94]
    assert (rows.groupby(["stint"]).size() == 2).all()  # one row a side per stint
    five = rows[["p1", "p2", "p3", "p4", "p5"]]
    assert five.notna().all().all() and (five.nunique(axis=1) == 5).all()
    # possessions per side about match the box-score estimate
    assert abs(rows[rows.team_code == "2"]["poss"].sum() - rows[rows.team_code == "96"]["poss"].sum()) < 3


def test_player_value_columns(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "DATA_DIR", tmp_path / "data")
    rdir = C.raw_dir("C2024")
    C._write_json(rdir / "days" / "20250301.json", [_game()])
    C._write_json(rdir / "standings.json", json.loads((FIX / "college_standings.json").read_text()))
    C._write_json(rdir / "games" / "401708421.json.gz", _summary())
    C.build_season("C2024")
    ps = C.load("player_season", "C2024")
    assert set(C.VALUE_COLS) <= set(ps.columns)
    shots = C.load("shots", "C2024")
    assert ps["a2m"].sum() + ps["a3m"].sum() == shots[shots["made"] & shots["assist_id"].notna()].shape[0]
    # on-court margin from the stints is the plus-minus
    on = ps.dropna(subset=["oposs"])
    assert ((on["opts"] - on["oopp"]) == on["plus_minus"]).all()
    # win shares of the two teams add up to about one win
    assert 0.4 < ps["ows"].sum() + ps["dws"].sum() < 1.6
    ts = C.load("team_season", "C2024").set_index("team_code")
    assert ts.loc["2", "opp_pts"] == 78 and ts.loc["2", "reb"] > 0 and ts.loc["2", "stocks"] > 0


def test_sparse_rapm_matches_dense():
    import numpy as np
    from elstats import rapm as RA
    rng = np.random.default_rng(0)
    off = np.array([rng.choice(40, 5, replace=False) for _ in range(600)])
    de = np.array([rng.choice(40, 5, replace=False) for _ in range(600)])
    y, w = rng.normal(100, 20, 600), rng.uniform(1, 5, 600)
    a = RA._fit(RA._design(off, de, 40), y, w, 100, 50)
    b = RA._fit_sparse(RA._sparse_design(off, de, 40), y, w, 100, 50)
    assert np.abs(a - b).max() < 1e-5
