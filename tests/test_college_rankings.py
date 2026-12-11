import pandas as pd
import pytest

from elstats import college_rankings as CR

HEAD = ["Rank", "School", "Record", "Conf", "Road", "Neutral", "Home", "Non-Div I", "Prev",
        "Quad 1", "Quad 2", "Quad 3", "Quad 4"]


def net_page(n=365):
    rows = [[str(i), "St. John&#039;s (NY)" if i == 1 else f"School {i}", "8-1", "Big East", "1-1", "0-0", "7-0", "0-0",
             "" if i < 3 else str(i + 1), "2-1", "0-0", "2-0", "4-0"] for i in range(1, n + 1)]
    th = "".join(f"<th>{h}</th>" for h in HEAD)
    body = "".join("<tr>" + "".join(f"<td>\n {c}\n</td>" for c in r) + "</tr>" for r in rows)
    return (f'<div class="rankings-last-updated">\n    Through Games Dec. 06 2026\n</div>'
            f'<table class="sticky"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>')


def test_parse_net():
    df = CR.parse_net(net_page())
    assert len(df) == 365
    first = df.iloc[0]
    assert (first["rank"], first["school"], first["q1"], first["non_d1"]) == (1, "St. John's (NY)", "2-1", "0-0")
    assert pd.isna(first["prev"]) and df.iloc[5]["prev"] == 7
    assert first["through"] == "2026-12-06"


def test_parse_net_refuses_a_changed_page():
    with pytest.raises(ValueError):
        CR.parse_net(net_page(20))
    with pytest.raises(ValueError):
        CR.parse_net(net_page().replace("<th>Quad 1</th>", "<th>Q1</th>"))


def test_through_date_formats():
    assert CR._through_date("Through Games DEC. 6, 2026") == "2026-12-06"
    assert CR._through_date("Through Games Mar. 16 2026") == "2026-03-16"
    assert CR._through_date("") is None


def test_match_names():
    teams = pd.DataFrame({"team_code": ["2599", "30", "2608", "2", "2390", "2116", "2005"],
                          "location": ["St. John's", "USC", "Saint Mary's", "Auburn", "Miami", "UCF", "San José State"],
                          "short_name": ["St John's", "USC", "Saint Mary's", "Auburn", "Miami", "UCF", "San José St"],
                          "nickname": [None] * 7})
    names = pd.Series(["St. John's (NY)", "Southern California", "Saint Mary's (CA)", "Auburn", "Miami (FL)",
                       "San Jose St.", "Nowhere A&M"])
    assert CR.match_names(names, teams) == ["2599", "30", "2608", "2", "2390", "2005", None]


def test_parse_polls():
    team = lambda i, n: {"id": i, "location": n}
    data = {"rankings": [
        {"type": "ap", "occurrence": {"displayValue": "Week 6"}, "date": "2026-12-07T08:00Z", "season": {"year": 2027},
         "ranks": [{"current": 1, "previous": 1, "points": 1497.0, "firstPlaceVotes": 57, "team": team("248", "Houston")},
                   {"current": 2, "previous": 0, "points": 1420.0, "firstPlaceVotes": 3, "team": team("356", "Illinois")}],
         "others": [{"current": 0, "previous": 0, "points": 74.0, "team": team("245", "Texas A&M")}],
         "droppedOut": [{"current": 0, "previous": 24, "points": 2.0, "team": team("333", "Alabama")}]},
        {"type": "usa", "occurrence": {"displayValue": "Week 6"}, "ranks": [], "season": {"year": 2027}},
        {"type": "other", "ranks": [{"current": 1, "team": team("1", "X")}]}]}
    df = CR.parse_polls(data)
    assert list(df["status"]) == ["ranked", "ranked", "others", "dropped"]
    assert pd.isna(df.iloc[1]["prev"]) and pd.isna(df.iloc[2]["rank"])
    assert df.iloc[3]["prev"] == 24 and (df["season_year"] == 2027).all()
