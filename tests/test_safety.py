"""Brute-force safety test: no false locks, no false eliminations.

For many random small events, try every possible way the rest of the event could
go. A team the engine calls locked must finish in the top N of contenders in all
of them (a tie counts against it). A team it calls eliminated must have at least
N contenders strictly ahead in all of them.

The outcomes tried are a superset of real ones (any team can fill any selection
slot), which makes passing a stronger guarantee, not a weaker one.
"""
from __future__ import annotations

import itertools
import random
import unittest

from ftclocks.engine import (ELIMINATED, LOCKED, Alliance, AwardGiven, EventState,
                             Rules, evaluate, qual_points_for)
from ftclocks.points import playoff_value, selection_values

TEAMS = [101, 102, 103, 104, 105]
A = 2  # alliances of 2


def award_assignments(s: EventState):
    """Yield lists of (award, points, team) for every way to hand out the remaining places."""
    slots = [(name, p) for name, pts in s.awards_remaining.items() for p in pts]
    held = {(g.award, g.team) for g in s.awards_given}
    has_any = {g.team for g in s.awards_given}

    def rec(i, chosen, held, has_any):
        if i == len(slots):
            yield list(chosen)
            return
        name, p = slots[i]
        for t in s.teams:
            if (name, t) in held:
                continue
            if s.rules.one_award_per_team and t in has_any:
                continue
            chosen.append((name, p, t))
            yield from rec(i + 1, chosen, held | {(name, t)}, has_any | {t})
            chosen.pop()

    yield from rec(0, [], held, has_any)


def playoff_outcomes(s: EventState):
    """Yield (selection_points, team -> playoff points) for every completion."""
    if s.selection_points is None:
        values = selection_values(s.num_alliances, s.rules.alliance_size)
        caps, picks = values[:A], values[A:]
        for order in itertools.permutations(s.teams, 2 * A):
            sel = {}
            alliances = []
            for n in range(A):
                c, p = order[n], order[A + n]
                sel[c], sel[p] = caps[n], picks[n]
                alliances.append((c, p))
            for places in itertools.permutations(range(1, A + 1)):
                po = {}
                for al, pl in zip(alliances, places):
                    for t in al:
                        po[t] = playoff_value(pl)
                yield sel, po
        return
    fixed = {}
    for a in s.alliances:
        if a.place is not None:
            for t in a.teams:
                fixed[t] = playoff_value(a.place)
    alive = [a for a in s.alliances if a.place is None]
    taken = {a.place for a in s.alliances if a.place is not None}
    open_places = [p for p in range(1, len(s.alliances) + 1) if p not in taken]
    for places in itertools.permutations(open_places, len(alive)):
        po = dict(fixed)
        for a, pl in zip(alive, places):
            for t in a.teams:
                po[t] = playoff_value(pl)
        yield s.selection_points, po


def random_state(rng: random.Random) -> EventState:
    teams = list(TEAMS)
    ranks = teams[:]
    rng.shuffle(ranks)
    skip = {}
    if rng.random() < 0.3:
        skip[rng.choice(teams)] = rng.choice(["already_advanced", "not_eligible"])
    award_menu = [("Inspire", [60, 30, 15]), ("Think", [12, 6, 3]), ("Connect", [12, 6])]
    remaining = {}
    for name, pts in award_menu:
        k = rng.randint(0, 2)
        if k:
            remaining[name] = pts[:k]
    s = EventState(
        code="TEST", n_spots=rng.randint(1, 3), teams=teams, num_alliances=A,
        skip=skip, qual_rank={t: i + 1 for i, t in enumerate(ranks)}, quals_final=True,
        awards_remaining=remaining,
        rules=Rules(one_award_per_team=rng.random() < 0.3, alliance_size=2),
    )
    stage = rng.choice(["pre_selection", "playoffs", "awards"])
    if stage == "pre_selection":
        return s
    order = teams[:]
    rng.shuffle(order)
    values = selection_values(A, 2)
    s.selection_points = {}
    s.alliances = []
    for n in range(A):
        c, p = order[n], order[A + n]
        s.selection_points[c] = values[n]
        s.selection_points[p] = values[A + n]
        s.alliances.append(Alliance(n + 1, [c, p]))
    places = list(range(1, A + 1))
    rng.shuffle(places)
    if stage == "awards":
        for a, pl in zip(s.alliances, places):
            a.place = pl
        # hand out some award places already
        for name in list(s.awards_remaining):
            if rng.random() < 0.5:
                pts = s.awards_remaining[name]
                s.awards_given.append(AwardGiven(name, pts[0], rng.choice(teams)))
                s.awards_remaining[name] = pts[1:]
        if s.rules.one_award_per_team:
            seen = set()
            s.awards_given = [g for g in s.awards_given
                              if not (g.team in seen or seen.add(g.team))]
    elif rng.random() < 0.5:
        s.alliances[0].place = A  # first alliance knocked out in last place
    return s


class SafetyTest(unittest.TestCase):
    def test_no_false_locks_or_eliminations(self):
        rng = random.Random(20261207)
        locks = elims = 0
        for trial in range(3000):
            s = random_state(rng)
            res = evaluate(s)
            qp = qual_points_for(s)
            contenders = s.contenders
            base_awards = {}
            for g in s.awards_given:
                base_awards[g.team] = base_awards.get(g.team, 0) + g.points
            locked = [t for t in contenders if res[t].status == LOCKED]
            elim = [t for t in contenders if res[t].status == ELIMINATED]
            locks += len(locked)
            elims += len(elim)
            if not locked and not elim:
                continue
            award_opts = list(award_assignments(s))
            for sel, po in playoff_outcomes(s):
                for aw in award_opts:
                    total = {t: qp.get(t, 0) + sel.get(t, 0) + po.get(t, 0)
                             + base_awards.get(t, 0) for t in s.teams}
                    for name, p, t in aw:
                        total[t] += p
                    for x in locked:
                        at_or_above = sum(1 for y in contenders
                                          if y != x and total[y] >= total[x])
                        self.assertLess(at_or_above, s.n_spots,
                                        f"false lock: team {x}, trial {trial}, totals {total}")
                    for x in elim:
                        above = sum(1 for y in contenders if y != x and total[y] > total[x])
                        self.assertGreaterEqual(above, s.n_spots,
                                                f"false elimination: team {x}, trial {trial}")
        # Guard against a vacuous pass: the random events must produce real decisions.
        self.assertGreater(locks, 300)
        self.assertGreater(elims, 300)


if __name__ == "__main__":
    unittest.main()
