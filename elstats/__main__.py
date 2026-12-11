"""Command line entry point.

    python -m elstats refresh                   # after a gameday: fetch new games, rebuild, summarise
    python -m elstats sync                      # current season + 3 past ones
    python -m elstats sync --seasons current    # just this season (gameday refresh)
    python -m elstats sync --seasons 2025 --rounds 10 11
    python -m elstats build --seasons E2024     # rebuild tables from cached raw JSON
    python -m elstats report --round 14         # round web page from the local tables (no network)
    python -m elstats report --all              # every complete round of the season
    python -m elstats pages                     # standings, player and team stats pages for every season on disk
    python -m elstats college sync              # NCAA Division I: the last 3 full seasons + the current one, from ESPN
    python -m elstats college pages             # the college section of the site, site/college/
    python -m elstats college rankings          # NET (ncaa.com) and AP / Coaches polls (ESPN), current season
"""
from __future__ import annotations

import argparse
import json
import logging
import sys

from . import pipeline as P
from . import report as R
from . import site as S
from .client import Client


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="elstats", description="EuroLeague data pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, help_ in (("sync", "fetch missing data, then build tables"),
                        ("fetch", "fetch missing raw data only"),
                        ("build", "build tables from the raw cache only")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--seasons", nargs="*",
                       help="season codes (E2025), years (2025) or 'current'; "
                            "default: current season plus --history past seasons")
        p.add_argument("--history", type=int, default=3, help="past seasons in the default set")
        if name != "build":
            p.add_argument("--rounds", nargs="*", type=int, help="only these rounds")
            p.add_argument("--force", action="store_true", help="re-download even if cached")
            p.add_argument("--workers", type=int, default=3)
    p = sub.add_parser("refresh", help="gameday refresh of one season (default: current) with a summary")
    p.add_argument("--season", help="season code or year; default: current season")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--no-report", action="store_true", help="skip writing the round report page")
    p = sub.add_parser("report", help="write round report pages into site/ (default: latest complete round)")
    p.add_argument("--season", help="season code or year; default: newest season on disk")
    p.add_argument("--round", type=int, nargs="*", help="regular-season round(s); default: latest complete one")
    p.add_argument("--all", action="store_true", help="every complete round of the season")
    p = sub.add_parser("pages", aliases=["teams"],
                       help="write standings, player and team stats pages into site/ (default: every season on disk)")
    p.add_argument("--season", nargs="*", help="season codes or years")
    p = sub.add_parser("college", help="NCAA men's Division I basketball from ESPN (see elstats/college.py)")
    p.add_argument("action", choices=["sync", "fetch", "build", "pages", "rankings"])
    p.add_argument("--seasons", nargs="*", help="start years or codes (2024 or C2024 = 2024-25); "
                                                "default: the last 3 full seasons and the current one (pages: every season on disk)")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--force", action="store_true", help="re-download even if cached")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(message)s")
    if args.cmd == "college":
        return _college(args)
    if args.cmd == "report":
        season = _season_code(args.season) if args.season else R.available_seasons()[-1]
        rounds = R.complete_rounds(season) if args.all else (args.round or [R.latest_complete_round(season)])
        if rounds == [None]:
            print(f"{season} has no complete round yet.")
            return 1
        for path in S.build_rounds(season, rounds):
            print(f"Wrote {path}")
        print(f"Index: {S.SITE_DIR / 'index.html'}")
        return 0
    if args.cmd in ("pages", "teams"):
        seasons = [_season_code(x) for x in args.season] if args.season else None
        for path in S.build_season_pages(seasons):
            print(f"Wrote {path}")
        S.build_index()
        return 0
    client = Client()
    if args.cmd == "refresh":
        season = P.resolve_seasons(client, [args.season], 0)[0] if args.season else None
        text, failed = P.refresh(client, season, args.workers)
        print(text)
        if not args.no_report:
            season = season or R.available_seasons()[-1]  # refresh just built the current season
            if R.latest_complete_round(season) is None:
                print("\nNo complete round yet, so no report.")
            else:
                R.clear_cache()
                pages = S.build_rounds(season, [R.latest_complete_round(season)])
                print(f"\nRound report: {pages[0]} (index: {S.SITE_DIR / 'index.html'})")
        return 1 if failed else 0
    seasons = P.resolve_seasons(client, args.seasons, args.history)
    report = []
    for s in seasons:
        row = {"season": s}
        if args.cmd in ("sync", "fetch"):
            row.update(P.fetch_season(client, s, set(args.rounds or []) or None,
                                      args.force, args.workers))
        if args.cmd in ("sync", "build"):
            row["rows"] = P.build_season(s)
        report.append(row)
    json.dump(report, sys.stdout, indent=2)
    print()
    return 1 if any(r.get("feeds_failed") for r in report) else 0


def _college(args) -> int:
    from . import college as C
    from . import college_site as CS
    if args.action == "pages":
        seasons = [C.season_code(x) for x in args.seasons] if args.seasons else None
        for path in CS.build(seasons):
            print(f"Wrote {path}")
        return 0
    seasons = [C.season_code(x) for x in args.seasons] if args.seasons else C.default_seasons()
    report, failed = [], 0
    if args.action == "rankings":
        from . import college_rankings as CR
        print(json.dumps(CR.fetch(C.Client(), C.current_season())))
        return 0
    for s in seasons:
        row = {"season": s}
        if args.action in ("sync", "fetch"):
            row.update(C.fetch_season(C.Client(), s, args.workers, args.force))
            # a handful of games without a box score on ESPN is normal; fail only if many are missing
            failed += row["failed"] > max(10, row["fetched"] // 100)
            if s == C.current_season():
                # rankings are snapshots: only the current season's change, and a past season keeps its last one
                from . import college_rankings as CR
                row["rankings"] = CR.fetch(C.Client(), s)
        if args.action in ("sync", "build"):
            row["rows"] = C.build_season(s)
        report.append(row)
    json.dump(report, sys.stdout, indent=2)
    print()
    return 1 if failed else 0


def _season_code(spec: str) -> str:
    return spec if spec.upper().startswith("E") else f"E{spec}"


if __name__ == "__main__":
    raise SystemExit(main())
