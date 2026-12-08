"""Lock and elimination math for one FTC event (spec Feature 1).

The engine only ever errs toward "not locked yet": every bound below is chosen so
that a real outcome can never beat it. tests/test_safety.py checks this by trying
every possible outcome of small events.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .points import QUAL_MAX, playoff_value, selection_values

# Statuses
ADVANCED = "advanced"
LOCKED = "locked"
CONTENTION = "contention"
ELIMINATED = "eliminated"
ALREADY_ADVANCED = "already_advanced"
NOT_ELIGIBLE = "not_eligible"

# Phases, in order
PHASE_QUALS = "quals"
PHASE_QUALS_FINAL = "quals_final"
PHASE_PLAYOFFS = "playoffs"
PHASE_AWARDS = "awards"
PHASE_AWARDS_DONE = "awards_done"
PHASE_OFFICIAL = "official"

PHASE_LABELS = {
    PHASE_QUALS: "Qualifications running: no locks yet",
    PHASE_QUALS_FINAL: "Qualifications final: waiting on alliance selection",
    PHASE_PLAYOFFS: "Playoffs",
    PHASE_AWARDS: "Playoffs done: waiting on awards",
    PHASE_AWARDS_DONE: "Awards done: waiting on official advancement",
    PHASE_OFFICIAL: "Official advancement posted",
}


@dataclass
class Rules:
    # Open question 1. False is the conservative default: a team may win one place
    # of every award. True means a team can win at most one judged award.
    one_award_per_team: bool = False
    alliance_size: int = 2


@dataclass
class Alliance:
    number: int
    teams: list[int]
    place: int | None = None  # final playoff place; None while still playing


@dataclass
class AwardGiven:
    award: str
    points: int
    team: int


@dataclass
class EventState:
    code: str
    n_spots: int | None  # None until N is known: nothing is decided without it
    teams: list[int]
    num_alliances: int
    # team -> ALREADY_ADVANCED or NOT_ELIGIBLE. Every other team is a contender.
    skip: dict[int, str] = field(default_factory=dict)
    qual_rank: dict[int, int] = field(default_factory=dict)  # live rank, any phase
    quals_final: bool = False
    selection_points: dict[int, int] | None = None  # None until alliances are final
    alliances: list[Alliance] = field(default_factory=list)
    awards_given: list[AwardGiven] = field(default_factory=list)
    # award name -> points of the places not yet announced
    awards_remaining: dict[str, list[int]] = field(default_factory=dict)
    official_advanced: set[int] | None = None
    rules: Rules = field(default_factory=Rules)

    @property
    def contenders(self) -> list[int]:
        return [t for t in self.teams if t not in self.skip]


@dataclass
class Bounds:
    qual: int = 0
    selection: int = 0
    playoff: int = 0
    awards: int = 0
    floor_extra: int = 0
    upside: int = 0

    @property
    def cur(self) -> int:
        return self.qual + self.selection + self.playoff + self.awards

    @property
    def floor(self) -> int:
        return self.cur + self.floor_extra

    @property
    def ceil(self) -> int:
        return self.cur + self.upside


def phase(s: EventState) -> str:
    if s.official_advanced is not None:
        return PHASE_OFFICIAL
    if not s.quals_final:
        return PHASE_QUALS
    if s.selection_points is None:
        return PHASE_QUALS_FINAL
    if any(a.place is None for a in s.alliances):
        return PHASE_PLAYOFFS
    if any(s.awards_remaining.values()):
        return PHASE_AWARDS
    return PHASE_AWARDS_DONE


def _open_places(s: EventState) -> list[int]:
    taken = {a.place for a in s.alliances if a.place is not None}
    return [p for p in range(1, len(s.alliances) + 1) if p not in taken]


def _largest(values: list[int], n: int) -> int:
    return sum(sorted(values, reverse=True)[:max(n, 0)])


def qual_points_for(s: EventState) -> dict[int, int]:
    from .points import qual_points

    n = len(s.teams)
    return {t: qual_points(r, n) for t, r in s.qual_rank.items() if 1 <= r <= n}


def bounds(s: EventState) -> dict[int, Bounds]:
    qp = qual_points_for(s)
    sel_max = max(selection_values(s.num_alliances, s.rules.alliance_size), default=0)
    open_places = _open_places(s)
    alliance_of = {t: a for a in s.alliances for t in a.teams}

    won: dict[int, list[AwardGiven]] = {}
    for g in s.awards_given:
        won.setdefault(g.team, []).append(g)

    out: dict[int, Bounds] = {}
    for t in s.teams:
        b = Bounds()
        if s.quals_final:
            b.qual = qp.get(t, 0)
        else:
            b.upside += QUAL_MAX  # rank not final; projections are display-only

        if s.selection_points is None:
            b.upside += sel_max + playoff_value(1)
        else:
            b.selection = s.selection_points.get(t, 0)
            a = alliance_of.get(t)
            if a is not None:
                if a.place is not None:
                    b.playoff = playoff_value(a.place)
                elif open_places:
                    best = playoff_value(min(open_places))
                    worst = playoff_value(max(open_places))
                    b.floor_extra += worst
                    b.upside += best

        mine = won.get(t, [])
        b.awards = sum(g.points for g in mine)
        mine_names = {g.award for g in mine}
        if s.rules.one_award_per_team:
            if not mine:
                b.upside += max((p for v in s.awards_remaining.values() for p in v), default=0)
        else:
            b.upside += sum(max(v) for name, v in s.awards_remaining.items()
                            if v and name not in mine_names)
        out[t] = b
    return out


def pool(s: EventState, n: int) -> int:
    """Most points any n teams could still collect together at this event."""
    if not n or n <= 0:
        return 0
    total = 0
    if not s.quals_final:
        total += n * QUAL_MAX
    if s.selection_points is None:
        size = s.rules.alliance_size
        total += _largest(selection_values(s.num_alliances, size), n)
        total += _largest([playoff_value(p) for p in range(1, s.num_alliances + 1)
                           for _ in range(size)], n)
    else:
        size = max((len(a.teams) for a in s.alliances if a.place is None), default=0)
        total += _largest([playoff_value(p) for p in _open_places(s) for _ in range(size)], n)
    if s.rules.one_award_per_team:
        total += _largest([p for v in s.awards_remaining.values() for p in v], n)
    else:
        total += sum(_largest(v, n) for v in s.awards_remaining.values())
    return total


@dataclass
class TeamResult:
    team: int
    status: str
    bounds: Bounds
    lock_pct: float | None = None
    need_sum: int | None = None
    threats: list[dict] = field(default_factory=list)


def lock_test(s: EventState, x: int, b: dict[int, Bounds], pool_n: int):
    """Returns (locked, lock_pct, need_sum, threats) for contender x."""
    n = s.n_spots
    floor_x = b[x].floor
    needs = []
    for y in s.contenders:
        if y == x:
            continue
        need = max(0, floor_x - b[y].cur)  # reaching a tie counts as passing X
        if need > b[y].upside:
            continue  # y cannot reach X even with everything going its way
        needs.append((need, -b[y].cur, y))
    needs.sort()
    threats = [{"team": y, "cur": b[y].cur, "max": b[y].ceil, "to_tie": need}
               for need, _, y in needs[:max(n, 5)]]
    if n <= 0:
        return False, 0.0, None, threats
    if len(needs) < n:
        return True, 1.0, None, threats
    need_sum = sum(need for need, _, _ in needs[:n])
    locked = need_sum > pool_n
    if locked:
        pct = 1.0
    else:
        pct = need_sum / pool_n if pool_n else 0.0
    return locked, pct, need_sum, threats


def eliminated_test(s: EventState, x: int, b: dict[int, Bounds]) -> bool:
    beaten_by = sum(1 for y in s.contenders if y != x and b[y].floor > b[x].ceil)
    return beaten_by >= s.n_spots


def evaluate(s: EventState) -> dict[int, TeamResult]:
    b = bounds(s)
    ph = phase(s)
    pool_n = pool(s, s.n_spots)
    results: dict[int, TeamResult] = {}
    for t in s.teams:
        if t in s.skip:
            results[t] = TeamResult(t, s.skip[t], b[t])
            continue
        if ph == PHASE_OFFICIAL:
            st = ADVANCED if t in s.official_advanced else ELIMINATED
            results[t] = TeamResult(t, st, b[t], 1.0 if st == ADVANCED else None)
            continue
        if ph == PHASE_QUALS or s.n_spots is None:
            results[t] = TeamResult(t, CONTENTION, b[t])
            continue
        locked, pct, need_sum, threats = lock_test(s, t, b, pool_n)
        if locked:
            st = LOCKED
        elif eliminated_test(s, t, b):
            st, pct = ELIMINATED, None
        else:
            st = CONTENTION
        results[t] = TeamResult(t, st, b[t], pct, need_sum, threats)
    return results
