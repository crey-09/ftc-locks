"""Chance to make the Regional (state) Championship over the rest of the season.

Each run plays out every remaining entry-level event in the region in date order:
  - Finished events keep their official results.
  - An event whose qualification matches are done is played out from its real state
    with the event simulator (ftclocks/chance.py).
  - Any other event gets simulated qualification rankings first, from each team's
    estimated strength, then the same event simulator.
  - A team that advances is skipped at its later events, so its spot passes down.
A team's chance is the share of runs in which it advanced anywhere.

Team strength: at each event a team scores q = normal score of its rank
(Phi^-1((n - rank + 0.5) / n)). Model: q = skill + event-day noise, with skill
~ N(0, rho) and noise ~ N(0, 1 - rho), where rho is how well ranks at one event
predict the next (fitted on last season). Past events this season sharpen each
team's skill estimate by the usual normal-normal update.

Events without a posted N use an estimate: this season's spots per team in the
region so far (or last season's, before any are known) times the registered teams.
"""
from __future__ import annotations

import math
import random
from statistics import NormalDist

from .chance import Params, prepare, run_once
from .engine import ALREADY_ADVANCED, NOT_ELIGIBLE, EventState
from .points import default_awards
from .region import DONE, Event, TeamSeason

_ND = NormalDist()


def q_score(rank: int, n: int) -> float:
    return _ND.inv_cdf((n - rank + 0.5) / n)


def skill_posterior(qs: list[float], rho: float) -> tuple[float, float]:
    """Mean and variance of a team's skill after seeing its q scores this season."""
    tau2, sig2 = rho, 1 - rho
    n = len(qs)
    if n == 0:
        return 0.0, tau2
    m = sum(qs) / n
    return m * n * tau2 / (n * tau2 + sig2), tau2 * sig2 / (n * tau2 + sig2)


def estimate_n(e: Event, events: list[Event], p: Params, region: str) -> int | None:
    if e.n_spots:
        return e.n_spots
    known = [x for x in events if x.n_spots and x.teams]
    if known:
        ratio = sum(x.n_spots for x in known) / sum(len(x.teams) for x in known)
    else:
        ratio = p.slots_ratio_by_region.get(region, p.slots_ratio)
    return max(1, round(ratio * len(e.teams))) if e.teams else None


def season_chances(events: list[Event], state: dict[int, TeamSeason], region: str,
                   ranks_so_far: dict[str, dict[int, int]], p: Params | None = None,
                   live_states: dict[str, EventState] | None = None, runs: int = 1000,
                   seed: int = 0) -> dict[int, float]:
    """Home-region team -> chance of advancing from an entry-level event this season.

    ranks_so_far: event code -> {team: final qual rank} for events with final rankings.
    live_states: event code -> EventState for running events whose quals are final.
    """
    p = p or Params.load()
    live_states = live_states or {}
    rng = random.Random(seed)
    entry = sorted((e for e in events if e.entry_level and e.region == region),
                   key=lambda e: (e.start, e.code))
    done_adv = set()
    for e in entry:
        if e.status == DONE and e.advanced:
            done_adv |= set(e.advanced)
    pending = [e for e in entry if not (e.status == DONE and e.advanced)]
    n_for = {e.code: estimate_n(e, events, p, region) for e in pending}

    qs: dict[int, list[float]] = {}
    for code, ranks in ranks_so_far.items():
        if code in live_states:
            continue  # its own rankings drive that event; don't double count
        n = len(ranks)
        for t, r in ranks.items():
            qs.setdefault(t, []).append(q_score(r, n))
    players = {t for e in pending for t in e.teams}
    post = {t: skill_posterior(qs.get(t, []), p.rank_rho) for t in players}
    noise = math.sqrt(1 - p.rank_rho)
    eligible = {t: set(ts.eligible_events) for t, ts in state.items()}
    live_prepared = {}

    home = [t for t, ts in state.items() if ts.home_region == region]
    counts = {t: 0 for t in home}
    for _ in range(runs):
        adv = set(done_adv)
        skill = {t: rng.gauss(m, math.sqrt(v)) for t, (m, v) in post.items()}
        for e in pending:
            n = n_for[e.code]
            if not n or not e.teams:
                continue
            skip = {}
            for t in e.teams:
                if e.code not in eligible.get(t, ()):
                    skip[t] = NOT_ELIGIBLE
                elif t in adv:
                    skip[t] = ALREADY_ADVANCED
            if e.code in live_states:
                s = live_states[e.code]
                key = (e.code, frozenset(skip.items()))
                if key not in live_prepared:
                    s.skip, s.n_spots = skip, s.n_spots or n
                    live_prepared[key] = prepare(s, p)
                pr = live_prepared[key]
            else:
                perf = {t: skill[t] + rng.gauss(0, noise) for t in e.teams}
                order = sorted(e.teams, key=lambda t: -perf[t])
                s = EventState(code=e.code, n_spots=n, teams=list(e.teams),
                               num_alliances=p.alliance_count(len(e.teams)), skip=skip,
                               qual_rank={t: i + 1 for i, t in enumerate(order)},
                               quals_final=True, awards_remaining=default_awards())
                pr = prepare(s, p)
            adv |= set(run_once(pr, p, n, rng))
        for t in home:
            if t in adv:
                counts[t] += 1
    # Only facts may say 100% or 0%; an undecided team stays within 0.1%-99.9%.
    out = {t: min(max(c / runs, 0.001), 0.999) for t, c in counts.items()}
    for t in home:
        if t in done_adv:
            out[t] = 1.0
        elif not any(e.code in eligible.get(t, ()) for e in pending if t in e.teams):
            out[t] = 0.0  # no eligible event left to play
    return out
