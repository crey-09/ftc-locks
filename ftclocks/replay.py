"""Replay finished events phase by phase and fail on any false lock.

  python -m ftclocks.replay --config config.2025.json [--event USINCMP]

For each finished entry-level event: quals final -> alliances posted -> after each
playoff match -> playoffs done (awards hidden). Any team marked locked that is not
on the official advancement list fails the run, and so does any team marked
eliminated that did advance. Exit code 1 on failure, so CI can gate on it.
"""
from __future__ import annotations

import argparse
import copy
import sys
from datetime import date
from pathlib import Path

from . import adapt
from .api import FTCClient, MissingKey
from .build import fetch_advancement, fetch_all_pages, load_config
from .engine import ELIMINATED, LOCKED, Rules, evaluate
from .playoffs import playoff_places
from .points import default_awards
from .region import DONE, season_state, skip_map


def replay_event(e, skip, raws, rules, official: set[int]) -> list[str]:
    rankings, alliances_raw, playoff_raw, awards_raw = raws
    base = adapt.event_state(e, skip, rankings, None, None, alliances_raw, None, None,
                             None, rules)
    base.official_advanced = None
    base.awards_given, base.awards_remaining = [], default_awards()
    results = adapt.playoff_results(playoff_raw, base.alliances)
    steps = []
    pre = copy.deepcopy(base)
    pre.selection_points, pre.alliances, pre.quals_final = None, [], True
    steps.append(("quals final", pre))
    for k in range(len(results) + 1):
        s = copy.deepcopy(base)
        places = playoff_places([a.number for a in s.alliances], results[:k])
        for a in s.alliances:
            a.place = places.get(a.number)
        steps.append((f"after playoff match {k}", s))
    given, _, _ = adapt.parse_awards(awards_raw)
    done = copy.deepcopy(steps[-1][1])
    done.awards_given, done.awards_remaining = given, {}
    steps.append(("awards done", done))

    errors = []
    for label, s in steps:
        for t, r in evaluate(s).items():
            if r.status == LOCKED and t not in official:
                errors.append(f"{e.code} [{label}]: {t} marked LOCKED but did not advance")
            if r.status == ELIMINATED and t in official:
                errors.append(f"{e.code} [{label}]: {t} marked ELIMINATED but advanced")
    return errors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--cache", default=".cache/api")
    ap.add_argument("--event")
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    try:
        client = FTCClient(args.cache)
    except MissingKey as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    season, region = cfg["season"], cfg["region"]
    events = adapt.parse_events(client.get(f"{season}/events"), region,
                                cfg.get("n_spots", {}), date.today())
    teams = {}
    for e in events:
        found = adapt.parse_teams(fetch_all_pages(client, f"{season}/teams", {"eventCode": e.code}))
        e.teams, _ = sorted(found), teams.update(found)
        if e.status == DONE:
            raw = fetch_advancement(client, season, e.code)
            e.n_spots = e.n_spots or adapt.parse_slots(raw)
            e.advanced = sorted(adapt.parse_advancement(raw) or [])
    state = season_state(events, teams, region)
    errors, checked = [], 0
    for e in events:
        if e.status != DONE or not e.entry_level or (args.event and e.code != args.event):
            continue
        if not e.n_spots or not e.advanced:
            print(f"skip {e.code}: missing N or official advancement list")
            continue
        g = lambda p, **q: client.get(f"{season}/{p}/{e.code}", q or None)
        raws = (g("rankings"), g("alliances"), g("matches", tournamentLevel="playoff"), g("awards"))
        errors += replay_event(e, skip_map(e, state), raws, Rules(**cfg.get("rules", {})),
                               set(e.advanced))
        checked += 1
    for line in errors:
        print(line)
    print(f"Replayed {checked} events: {len(errors)} problems.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
