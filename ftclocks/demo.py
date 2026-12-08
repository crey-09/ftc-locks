"""Write a made-up region to site/data so the site can be tried without an API key.

  python -m ftclocks.demo

Team numbers 90001+ and the DEMO region are fictional.
"""
from __future__ import annotations

import random
import sys
from datetime import date, timedelta
from pathlib import Path

from .engine import Alliance, AwardGiven, EventState, Rules
from .output import add_season_chances, event_json, now_iso, team_json, write
from .points import (INSPIRE_POINTS, OTHER_AWARD_POINTS, OTHER_AWARDS, default_awards,
                     playoff_value, qual_points, selection_values)
from .region import DONE, LIVE, UPCOMING, Event, region_summary, season_state, skip_map

SEASON, REGION = 2026, "DEMO"
ADJ = ["Iron", "Quantum", "Rusty", "Neon", "Gear", "Static", "Turbo", "Pixel", "Cosmic", "Velvet"]
NOUN = ["Owls", "Bolts", "Foxes", "Sprockets", "Comets", "Badgers", "Lynx", "Herons"]


def _event_state(e: Event, skip, rng: random.Random, stage: str) -> EventState:
    teams = list(e.teams)
    order = teams[:]
    rng.shuffle(order)
    A = 4
    s = EventState(code=e.code, n_spots=e.n_spots, teams=teams, num_alliances=A, skip=skip,
                   qual_rank={t: i + 1 for i, t in enumerate(order)}, rules=Rules())
    if stage == "quals":
        return s
    s.quals_final = True
    vals = selection_values(A, 2)
    picks = order[A:]
    rng.shuffle(picks)
    s.selection_points, s.alliances = {}, []
    for n in range(A):
        c, p = order[n], picks[n]
        s.selection_points[c], s.selection_points[p] = vals[n], vals[A + n]
        s.alliances.append(Alliance(n + 1, [c, p]))
    finish = [1, 2, 3, 4]
    rng.shuffle(finish)
    if stage == "playoffs":
        s.alliances[finish.index(4)].place = 4  # one alliance knocked out so far
        s.awards_remaining = default_awards()
        return s
    for a, pl in zip(s.alliances, finish):
        a.place = pl
    given = [AwardGiven("Inspire", p, t)
             for p, t in zip(INSPIRE_POINTS, rng.sample(teams, 3))]
    for name in OTHER_AWARDS:  # one place per award per team
        given += [AwardGiven(name, p, t)
                  for p, t in zip(OTHER_AWARD_POINTS, rng.sample(teams, 3))]
    if stage == "awards":
        # Ceremony nearly over: only Inspire is still to come.
        s.awards_given = [g for g in given if g.award != "Inspire"]
        s.awards_remaining = {"Inspire": list(INSPIRE_POINTS)}
        return s
    s.awards_given = given
    return s


def _official(s: EventState) -> list[int]:
    qp = {t: qual_points(r, len(s.teams)) for t, r in s.qual_rank.items()}
    pl = {t: playoff_value(a.place) for a in s.alliances for t in a.teams}
    total = {t: qp[t] + (s.selection_points or {}).get(t, 0) + pl.get(t, 0) for t in s.teams}
    for g in s.awards_given:
        total[g.team] += g.points
    ranked = sorted(s.contenders, key=lambda t: (-total[t], s.qual_rank[t]))
    return ranked[:s.n_spots]


def main(out: str = "site/data") -> int:
    rng = random.Random(7)
    out_dir = Path(out)
    today = date.today()
    teams = {}
    for i in range(1, 41):
        n = 90000 + i
        home = REGION if i <= 36 else "OTHER"
        teams[n] = (f"{ADJ[i % len(ADJ)]} {NOUN[(i * 3) % len(NOUN)]}", home)
    nums = list(teams)
    d = lambda k: (today + timedelta(days=k)).isoformat()
    events = [
        Event("DEMOQ1", "Demo Qualifier at North High", "Qualifier", REGION, d(-14), d(-14), DONE, 4),
        Event("DEMOQ2", "Demo Qualifier at Lakeside", "Qualifier", REGION, d(0), d(0), LIVE, 4),
        Event("DEMOQ3", "Demo Qualifier at Riverbend", "Qualifier", REGION, d(0), d(0), LIVE, 5),
        Event("DEMOQ4", "Demo Qualifier at Central", "Qualifier", REGION, d(12), d(12), UPCOMING, 5),
        Event("DEMOQ5", "Demo Qualifier at Westfield", "Qualifier", REGION, d(26), d(26), UPCOMING, None),
    ]
    events[0].teams = sorted(rng.sample(nums, 18))
    events[1].teams = sorted(rng.sample(nums, 16))
    events[2].teams = sorted(rng.sample(nums, 20))
    events[3].teams = sorted(rng.sample(nums, 22))
    events[4].teams = sorted(rng.sample(nums, 14))

    names = {n: name for n, (name, _) in teams.items()}
    by_code = {e.code: e for e in events}
    # Event 1 finished: settle it first so later events see who already advanced.
    state = season_state(events, teams, REGION)
    s1 = _event_state(events[0], skip_map(events[0], state), rng, "done")
    events[0].advanced = _official(s1)
    s1.official_advanced = set(events[0].advanced)
    state = season_state(events, teams, REGION)

    event_data = {"DEMOQ1": event_json(events[0], s1, SEASON, names)}
    live_states = {}
    for e, stage in ((events[1], "playoffs"), (events[2], "awards")):
        s = _event_state(e, skip_map(e, state), rng, stage)
        event_data[e.code] = event_json(e, s, SEASON, names)
        live_states[e.code] = s
    for code, data in event_data.items():
        write(out_dir / "event" / str(SEASON) / f"{code}.json", data)

    summary = region_summary(events, state, REGION)
    state_ch = add_season_chances(summary, events, state, REGION, event_data, live_states)
    write(out_dir / "region" / f"{REGION}.json", dict(
        code=REGION, name="Demo Region", season=SEASON, live=["DEMOQ2", "DEMOQ3"],
        updated=now_iso(), **summary))
    for ts in state.values():
        write(out_dir / "team" / f"{ts.number}.json",
              team_json(ts, ts.status(by_code), by_code, event_data, SEASON,
                        state_ch.get(ts.number)))
    write(out_dir / "meta.json", {
        "updated": now_iso(), "season": SEASON, "demo": True,
        "regions": [{"code": REGION, "name": "Demo Region"}],
        "live_events": [{"code": e.code, "name": e.name, "season": SEASON}
                        for e in events if e.status == LIVE],
    })
    print(f"Demo data written to {out_dir}/")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
