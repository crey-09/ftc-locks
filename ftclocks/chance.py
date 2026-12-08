"""Chance to advance: simulate the rest of an event many times.

This is a guess, unlike the lock engine: it is only as good as the model, which is
fitted on last season (ftclocks/fit.py) and checked for calibration on events it
was not fitted on (ftclocks/calibrate.py).

Each run, from the event's current state:
  1. Alliance selection, if not done: the highest-ranked remaining team captains;
     picks favor higher-ranked teams (Plackett-Luce, weight exp(pick_beta * strength)).
  2. Playoffs: open places go to alliances still playing, stronger alliances more
     often (weight exp(playoff_gamma * mean strength)).
  3. Awards: each place not yet announced goes to a team with weight
     exp(a_s * strength + a_p * playoff_points / 40), times `repeat` for each judged
     award the team already holds. Only as many places as events of that size
     usually give out are drawn. Inspire is drawn last, as in the ceremony.
  4. Contenders are ranked by total (ties: judged award points, then qual rank,
     then a coin flip) and the top N advance; skipped teams pass their slot down.

strength = qual rank percentile, 1.0 for 1st down to 0.0 for last. Needs final
qual rankings, so there are no chances while qualification matches are running.
"""
from __future__ import annotations

import json
import math
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .engine import EventState, LOCKED, ELIMINATED, evaluate, phase, PHASE_OFFICIAL, PHASE_QUALS
from .points import (INSPIRE_POINTS, OTHER_AWARD_POINTS, OTHER_AWARDS, playoff_value,
                     qual_points, selection_values)

MODEL_PATH = Path(__file__).with_name("model.json")
AWARD_NAMES = OTHER_AWARDS + ["Inspire"]


@dataclass
class Params:
    pick_beta: float = 3.0
    playoff_gamma: float = 3.0
    inspire_s: float = 3.0
    inspire_p: float = 0.5
    other_s: float = 1.0
    other_p: float = 0.5
    repeat: float = 0.5
    # [min_teams, alliances] rows, ascending: alliance count by event size
    alliances_by_size: list = field(default_factory=lambda: [[0, 2], [11, 4], [21, 6]])
    # [min_teams, {award: places}] rows, ascending: places usually given by event size
    award_places: list = field(default_factory=lambda: [[0, {n: 3 for n in AWARD_NAMES}]])
    # season model: how well ranks at one event predict the next (correlation of
    # rank normal scores), and advancing spots per registered team
    rank_rho: float = 0.35
    slots_ratio: float = 0.25
    slots_ratio_by_region: dict = field(default_factory=dict)
    fitted_on: str = "defaults (not fitted)"

    @classmethod
    def load(cls, path: Path = MODEL_PATH) -> "Params":
        if not path.exists():
            return cls()
        return cls(**json.loads(path.read_text()))

    def save(self, path: Path = MODEL_PATH) -> None:
        path.write_text(json.dumps(asdict(self), indent=2) + "\n")

    def _by_size(self, table, n):
        out = table[0][1]
        for min_teams, v in table:
            if n >= min_teams:
                out = v
        return out

    def alliance_count(self, n_teams: int) -> int:
        return self._by_size(self.alliances_by_size, n_teams)

    def places_for(self, n_teams: int) -> dict[str, int]:
        return self._by_size(self.award_places, n_teams)


def strengths(ranks: dict[int, int]) -> dict[int, float]:
    n = len(ranks)
    if n <= 1:
        return {t: 1.0 for t in ranks}
    return {t: 1 - (r - 1) / (n - 1) for t, r in ranks.items()}


def _pl_draw(rng: random.Random, items: list, weights: list[float]):
    total = sum(weights)
    x = rng.random() * total
    for item, w in zip(items, weights):
        x -= w
        if x <= 0:
            return item
    return items[-1]


def _award_points(name: str, place: int) -> int:
    pts = INSPIRE_POINTS if name == "Inspire" else OTHER_AWARD_POINTS
    return pts[place - 1]


@dataclass
class Prepared:
    """Everything about an event that does not change between runs."""
    teams: list[int]           # teams that competed (ranked)
    strength: dict[int, float]
    qual: dict[int, int]
    contenders: list[int]
    rank: dict[int, int]
    selection: dict[int, int] | None
    alliances: list[list[int]] | None
    fixed_place: dict[int, int]  # alliance index -> place
    open_places: list[int]
    num_alliances: int
    size: int
    given: list[tuple[str, int, int]]      # (award, place, team)
    to_draw: list[tuple[str, int]]         # (award, place) still to announce
    one_award_per_team: bool = False       # same rule switch the lock math uses


def prepare(s: EventState, p: Params) -> Prepared:
    ranked = [t for t in s.teams if t in s.qual_rank]
    n = len(ranked)
    strength = strengths({t: s.qual_rank[t] for t in ranked})
    qual = {t: qual_points(s.qual_rank[t], len(s.teams)) for t in ranked}
    given = []
    for g in s.awards_given:
        pts = INSPIRE_POINTS if g.award == "Inspire" else OTHER_AWARD_POINTS
        given.append((g.award, pts.index(g.points) + 1 if g.points in pts else 1, g.team))
    to_draw = []
    places = p.places_for(n)
    for name in OTHER_AWARDS + ["Inspire"]:  # Inspire last, as in the ceremony
        left = s.awards_remaining.get(name, [])
        pts = INSPIRE_POINTS if name == "Inspire" else OTHER_AWARD_POINTS
        for place in range(1, places.get(name, 0) + 1):
            if pts[place - 1] in left:
                to_draw.append((name, place))
    if s.selection_points is None:
        sel = alli = None
        fixed, open_places = {}, []
        A = min(p.alliance_count(n), n // max(s.rules.alliance_size, 1))
        size = s.rules.alliance_size
    else:
        sel = dict(s.selection_points)
        alli = [list(a.teams) for a in s.alliances]
        fixed = {i: a.place for i, a in enumerate(s.alliances) if a.place is not None}
        taken = set(fixed.values())
        open_places = [q for q in range(1, len(alli) + 1) if q not in taken]
        A, size = len(alli), max((len(a) for a in alli), default=2)
    return Prepared(ranked, strength, qual, [t for t in s.contenders if t in s.qual_rank],
                    dict(s.qual_rank), sel, alli, fixed, open_places, A, size, given, to_draw,
                    s.rules.one_award_per_team)


def run_once(pr: Prepared, p: Params, n_spots: int, rng: random.Random) -> list[int]:
    st = pr.strength
    # 1. alliance selection
    if pr.alliances is None:
        avail = sorted(pr.teams, key=lambda t: pr.rank[t])
        vals = selection_values(pr.num_alliances, pr.size)
        alliances, sel = [], {}

        def pick_for(al, idx):
            w = [math.exp(p.pick_beta * st[t]) for t in avail]
            t = _pl_draw(rng, avail, w)
            avail.remove(t)
            al.append(t)
            sel[t] = vals[idx] if idx < len(vals) else 0

        # Round 1 interleaves: each captain is the highest-ranked team left at its turn.
        for i in range(pr.num_alliances):
            if not avail:
                break
            cap = avail.pop(0)
            sel[cap] = vals[i]
            alliances.append([cap])
            if avail and pr.size > 1:
                pick_for(alliances[-1], pr.num_alliances + i)
        for rnd in range(2, pr.size):
            for i, al in enumerate(alliances):
                if not avail:
                    break
                pick_for(al, pr.num_alliances + (rnd - 1) * pr.num_alliances + i)
        place = {}
        open_places = list(range(1, len(alliances) + 1))
    else:
        alliances, sel = pr.alliances, pr.selection
        place = dict(pr.fixed_place)
        open_places = list(pr.open_places)
    # 2. playoffs
    alive = [i for i in range(len(alliances)) if i not in place]
    weights = [math.exp(p.playoff_gamma * sum(st.get(t, 0) for t in alliances[i])
                        / max(len(alliances[i]), 1)) for i in alive]
    for q in sorted(open_places):
        if not alive:
            break
        i = _pl_draw(rng, alive, weights)
        k = alive.index(i)
        alive.pop(k)
        weights.pop(k)
        place[i] = q
    playoff = {t: playoff_value(place.get(i)) for i, al in enumerate(alliances) for t in al}
    # 3. awards
    award_pts = {}
    held = {}
    won_award = set()
    for name, pl, t in pr.given:
        award_pts[t] = award_pts.get(t, 0) + _award_points(name, pl)
        held[t] = held.get(t, 0) + 1
        won_award.add((name, t))
    for name, pl in pr.to_draw:
        a_s, a_p = (p.inspire_s, p.inspire_p) if name == "Inspire" else (p.other_s, p.other_p)
        cands = [t for t in pr.teams if (name, t) not in won_award
                 and not (pr.one_award_per_team and held.get(t))]
        if not cands:
            continue
        w = [math.exp(a_s * st[t] + a_p * playoff.get(t, 0) / 40) * (p.repeat ** held.get(t, 0))
             for t in cands]
        t = _pl_draw(rng, cands, w)
        award_pts[t] = award_pts.get(t, 0) + _award_points(name, pl)
        held[t] = held.get(t, 0) + 1
        won_award.add((name, t))
    # 4. rank contenders and fill the spots
    total = {t: pr.qual[t] + sel.get(t, 0) + playoff.get(t, 0) + award_pts.get(t, 0)
             for t in pr.contenders}
    order = sorted(pr.contenders, key=lambda t: (-total[t], -award_pts.get(t, 0),
                                                  pr.rank[t], rng.random()))
    return order[:n_spots]


def chances(s: EventState, p: Params | None = None, runs: int = 2000,
            seed: int | None = 0, trust_math: bool = True) -> dict[int, float] | None:
    """Team -> chance of taking a spot at this event, or None if it cannot be estimated yet."""
    ph = phase(s)
    if ph == PHASE_OFFICIAL:
        return {t: 1.0 if t in s.official_advanced else 0.0 for t in s.contenders}
    if ph == PHASE_QUALS or not s.n_spots or not s.qual_rank:
        return None
    p = p or Params.load()
    pr = prepare(s, p)
    rng = random.Random(seed)
    counts = {t: 0 for t in s.contenders}
    for _ in range(runs):
        for t in run_once(pr, p, s.n_spots, rng):
            counts[t] += 1
    out = {t: c / runs for t, c in counts.items()}
    if not trust_math:
        return out
    # The lock math is exact; the simulation is not. Only the math may say 100% or 0%:
    # a team that is still undecided shows at most 99.9% and at least 0.1%.
    for t, r in evaluate(s).items():
        if t not in out:
            continue
        if r.status == LOCKED:
            out[t] = 1.0
        elif r.status == ELIMINATED:
            out[t] = 0.0
        else:
            out[t] = min(max(out[t], 0.001), 0.999)
    return out
