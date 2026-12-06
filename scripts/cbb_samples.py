"""Scratch: save sample ESPN college basketball responses to samples/ (for writing the parser)."""
import json, os, time, requests
B = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
os.makedirs("samples", exist_ok=True)
def save(name, url, **params):
    t = time.time()
    try:
        r = requests.get(url, params=params, headers=UA, timeout=30)
        print(name, r.status_code, len(r.content), f"{time.time()-t:.2f}s", flush=True)
        open(f"samples/{name}.json", "wb").write(r.content)
        return r.json()
    except Exception as e:
        print(name, "FAIL", e)
sb = save("scoreboard_20250301", f"{B}/scoreboard", dates="20250301", groups=50, limit=400)
save("scoreboard_20250406_final", f"{B}/scoreboard", dates="20250407", groups=50, limit=400)
save("scoreboard_20250315_conftourney", f"{B}/scoreboard", dates="20250315", groups=50, limit=400)
save("scoreboard_noGroups_20250301", f"{B}/scoreboard", dates="20250301", limit=400)
save("scoreboard_range", f"{B}/scoreboard", dates="20241104-20241110", groups=50, limit=1000)
ids = [e["id"] for e in sb["events"]][:3]
for i in ids:
    save(f"summary_{i}", f"{B}/summary", event=i)
save("teams", f"{B}/teams", groups=50, limit=500)
save("groups", f"{B}/groups")
save("standings_2025", "https://site.api.espn.com/apis/v2/sports/basketball/mens-college-basketball/standings", season=2025)
save("standings_2025_g50", "https://site.api.espn.com/apis/v2/sports/basketball/mens-college-basketball/standings", season=2025, group=50)
save("team_150_2025", f"{B}/teams/150")
save("core_season_2025", "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/seasons/2025")
