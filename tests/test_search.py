"""Site polish: the search index and the packed shot columns."""
import json

from elstats import search as SE
from elstats import shots as SH


def unpack(col):
    lo, width, s = col
    v = {c: i for i, c in enumerate(SH.B64)}
    out = []
    for j in range(0, len(s), width):
        n = 0
        for c in s[j:j + width]:
            n = n * 64 + v[c]
        out.append(n + lo)
    return out


def test_pack_round_trip():
    for values in ([0, 1, 0, 1], [-750, 0, 749, 3], [2, 3, 3, 2], list(range(5000)), []):
        assert unpack(SH.pack(values)) == values


def test_search_index():
    js = SE.index_js()
    assert js.startswith("window.EL_SEARCH = {")
    data = json.loads(js[js.index("{"):js.rindex(";")])
    assert data["seasons"][0][0] == "E2026"
    codes = {t[0] for t in data["teams"]}
    assert "MAD" in codes and len(codes) >= 20
    ids = [p[1] for p in data["players"]]
    assert len(ids) == len(set(ids)) > 300
    for name, pid, season, team, n in data["players"]:
        assert name and pid.startswith("P") and 0 <= season < len(data["seasons"]) and team and n >= 1
    assert "?v=" in SE.index_src("../") and SE.index_src("../").startswith("../assets/search-index.js")


def test_college_search_index():
    from elstats import college as C
    if not C.available_seasons():
        return
    js = SE.college_index_js()
    data = json.loads(js[js.index("{"):js.rindex(";")])
    assert data["seasons"][0][0] == max(C.available_seasons())
    assert data["urls"]["team"] == "{s}/team.html?t={c}" and "#player-{p}" in data["urls"]["player"]
    assert len(data["teams"]) > 300
    ids = [p[1] for p in data["players"]]
    assert len(ids) == len(set(ids)) > 3000
    for name, pid, season, team, n in data["players"]:
        assert name and pid and 0 <= season < len(data["seasons"]) and team and n >= 1
    src = SE.college_index_src("../../")
    assert src.startswith("../../assets/college-search-index.js?v=")


def test_college_pages_have_search():
    from elstats import college as C
    from elstats import college_site as CS
    seasons = C.available_seasons()
    if not seasons:
        return
    bar = CS.tabs("Player stats", up="../", season=seasons[-1], latest=seasons[-1])
    assert 'class="search-btn"' in bar and 'data-root="../"' in bar
    assert 'data-index="../../assets/college-search-index.js' in bar
    assert "NCAA players and teams" in bar
