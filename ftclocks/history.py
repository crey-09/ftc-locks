"""Download finished entry-level events from a past season into a compact local dataset.

  python -m ftclocks.history --season 2025

Writes .cache/history/{season}.json (gitignored: it is FIRST's data, used here only
to fit and check the chance model). Restartable: API responses are cached.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

from . import adapt
from .api import FTCClient, MissingKey
from .build import fetch_advancement, fetch_all_pages
from .region import ENTRY_LEVEL

HISTORY_DIR = Path(".cache/history")


def event_record(client: FTCClient, season: int, e: dict) -> dict | None:
    code = e["code"]
    g = lambda p, **q: client.get(f"{season}/{p}/{code}", q or None)
    ranks = adapt.parse_rankings(g("rankings"))
    adv_raw = fetch_advancement(client, season, code)
    slots = adapt.parse_slots(adv_raw)
    if not ranks or not slots:
        return None
    teams = adapt.parse_teams(fetch_all_pages(client, f"{season}/teams", {"eventCode": code}))
    alliances, _ = adapt.parse_alliances(g("alliances"))
    awards_raw = g("awards")
    places = {}
    if alliances:
        places = adapt.playoff_places([a.number for a in alliances],
                                      adapt.playoff_results(g("matches", tournamentLevel="playoff"),
                                                            alliances))
        by_team = {t: a.number for a in alliances for t in a.teams}
        win, fin = adapt.alliance_award_captains(awards_raw)
        places = adapt.apply_winner(places, by_team.get(win), by_team.get(fin))
    awards = []
    for a in (awards_raw or {}).get("awards", []):
        key = adapt._award_key(a.get("name", ""))
        if key and a.get("teamNumber") and 1 <= (a.get("series") or 1) <= 3:
            awards.append([key, a.get("series") or 1, a["teamNumber"]])
    return {
        "code": code, "region": e.get("regionCode"), "type": e.get("typeName"),
        "start": (e.get("dateStart") or "")[:10], "slots": slots,
        "home": {str(t): home for t, (_, home) in teams.items()},
        "ranks": {str(t): r for t, r in ranks.items()},
        "alliances": [{"number": a.number, "teams": a.teams, "place": places.get(a.number)}
                      for a in alliances],
        "awards": awards,
        "advanced": sorted(adapt.parse_advancement(adv_raw) or []),
        "adv_list": [[r.get("team"), r.get("status"), bool(r.get("declined"))]
                     for r in (adv_raw or {}).get("advancement") or []],
    }


def fetch_season(season: int, client: FTCClient, limit: int | None = None) -> Path:
    today = date.today().isoformat()
    events = [e for e in client.get(f"{season}/events")["events"]
              if e.get("typeName") in ENTRY_LEVEL and (e.get("dateEnd") or "")[:10] < today]
    events.sort(key=lambda e: (e.get("dateStart") or "", e["code"]))
    if limit:
        events = events[:limit]
    out, skipped = [], 0
    for i, e in enumerate(events, 1):
        try:
            rec = event_record(client, season, e)
        except Exception as err:  # keep going; one bad event should not stop the download
            print(f"  {e['code']}: {type(err).__name__}: {err}", flush=True)
            rec = None
        if rec:
            out.append(rec)
        else:
            skipped += 1
        if i % 25 == 0 or i == len(events):
            print(f"{i}/{len(events)} events, {len(out)} kept, {skipped} skipped, "
                  f"{client.calls} calls", flush=True)
        time.sleep(0.05)
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    path = HISTORY_DIR / f"{season}.json"
    path.write_text(json.dumps(out))
    return path


def load_history(season: int) -> list[dict]:
    return json.loads((HISTORY_DIR / f"{season}.json").read_text())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--season", type=int, default=2025)
    ap.add_argument("--limit", type=int)
    args = ap.parse_args(argv)
    try:
        client = FTCClient()
    except MissingKey as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    print(f"Wrote {fetch_season(args.season, client, args.limit)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
