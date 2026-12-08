"""Fetch a region from the FTC Events API and write the site's JSON.

  python -m ftclocks.build                      # full rebuild
  python -m ftclocks.build --schedule "*/5 * * * *"   # live cron: exits unless an event is live
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import adapt
from .api import FTCClient, MissingKey
from .engine import Rules
from .output import add_season_chances, event_json, now_iso, team_json, write
from .region import DONE, LIVE, UPCOMING, region_summary, season_state, skip_map

LIVE_CRON = "*/5 * * * *"


def load_config(path: str) -> dict:
    return json.loads(Path(path).read_text())


def fetch_all_pages(client: FTCClient, path: str, params: dict) -> list[dict]:
    pages, page = [], 1
    while True:
        raw = client.get(path, dict(params, page=page)) or {}
        pages.append(raw)
        if page >= int(raw.get("pageTotal") or 1):
            return pages
        page += 1


def fetch_advancement(client: FTCClient, season: int, code: str):
    """v2 event advancement: N ("slots") and, once posted, the teams that advanced."""
    return client.get(f"{season}/advancement/{code}")


def build(cfg: dict, out: Path, client: FTCClient, schedule: str | None = None,
          today: date | None = None) -> bool:
    # Event dates are local; US time zones are behind UTC, so judge "today" a few hours back.
    today = today or (datetime.now(timezone.utc) - timedelta(hours=6)).date()
    season, region = cfg["season"], cfg["region"]
    rules = Rules(**cfg.get("rules", {}))
    events = adapt.parse_events(client.get(f"{season}/events"), region,
                                cfg.get("n_spots", {}), today)
    live = [e for e in events if e.status == LIVE]
    live_only = schedule == LIVE_CRON
    if live_only and not live:
        print("No live event in region; skipping live run.")
        return False

    teams: dict[int, tuple[str, str]] = {}
    for e in events:
        pages = fetch_all_pages(client, f"{season}/teams", {"eventCode": e.code})
        found = adapt.parse_teams(pages)
        e.teams = sorted(found)
        teams.update(found)
    adv_raw = {}
    for e in events:
        if not e.entry_level:
            continue
        adv_raw[e.code] = fetch_advancement(client, season, e.code)
        if e.n_spots is None:  # config.json n_spots overrides the API
            e.n_spots = adapt.parse_slots(adv_raw[e.code])
        if e.status == DONE:
            e.advanced = sorted(adapt.parse_advancement(adv_raw[e.code]) or []) or None

    state = season_state(events, teams, region)
    by_code = {e.code: e for e in events}
    names = {n: name for n, (name, _) in teams.items()}

    event_data: dict[str, dict] = {}
    live_states = {}
    for e in events:
        path = out / "event" / str(season) / f"{e.code}.json"
        stale_ok = live_only and e.status == DONE and path.exists()
        if e.status == UPCOMING or not e.entry_level or stale_ok:
            if path.exists():
                event_data[e.code] = json.loads(path.read_text())
            continue
        g = lambda p, **q: client.get(f"{season}/{p}/{e.code}", q or None)
        s = adapt.event_state(
            e, skip_map(e, state), g("rankings"),
            g("schedule", tournamentLevel="qual"), g("matches", tournamentLevel="qual"),
            g("alliances"), g("matches", tournamentLevel="playoff"), g("awards"),
            adv_raw.get(e.code), rules)
        data = event_json(e, s, season, names)
        if e.status == LIVE and s.quals_final and s.official_advanced is None:
            live_states[e.code] = s
        if not e.n_spots:
            print(f"warning: no N for {e.code} from the API; set it in config.json n_spots",
                  file=sys.stderr)
        event_data[e.code] = data
        write(path, data)

    summary = region_summary(events, state, region)
    state_ch = add_season_chances(summary, events, state, region, event_data, live_states)
    write(out / "region" / f"{region}.json", dict(
        code=region, name=cfg.get("region_name", region), season=season,
        live=[e.code for e in live], updated=now_iso(), **summary))
    for ts in state.values():
        if ts.home_region == region or ts.entry_events:
            write(out / "team" / f"{ts.number}.json",
                  team_json(ts, ts.status(by_code), by_code, event_data, season,
                            state_ch.get(ts.number)))
    write(out / "meta.json", {
        "updated": now_iso(), "season": season, "demo": False,
        "regions": [{"code": region, "name": cfg.get("region_name", region)}],
        "live_events": [{"code": e.code, "name": e.name, "season": season} for e in live],
    })
    print(f"Built {region}: {len(events)} events, {len(event_data)} computed, "
          f"{client.calls} API calls ({client.not_modified} not modified).")
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--out", default="site/data")
    ap.add_argument("--cache", default=".cache/api")
    ap.add_argument("--schedule", help="the cron string that triggered this run")
    args = ap.parse_args(argv)
    try:
        client = FTCClient(args.cache)
    except MissingKey as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    build(load_config(args.config), Path(args.out), client, args.schedule)
    return 0


if __name__ == "__main__":
    sys.exit(main())
