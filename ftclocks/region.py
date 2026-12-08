"""Season advancement state for one region (spec Feature 2).

Only events in the tracked region are known here, so a team's out-of-region
entry-level events do not count toward its three. See README, open questions.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .engine import ALREADY_ADVANCED, NOT_ELIGIBLE

ENTRY_LEVEL = {"Qualifier", "League Tournament"}
MAX_ELIGIBLE_EVENTS = 3

UPCOMING, LIVE, DONE = "upcoming", "live", "done"


@dataclass
class Event:
    code: str
    name: str
    type_name: str
    region: str
    start: str  # ISO date
    end: str
    status: str  # UPCOMING, LIVE or DONE
    n_spots: int | None
    teams: list[int] = field(default_factory=list)
    advanced: list[int] | None = None  # official list, once posted

    @property
    def entry_level(self) -> bool:
        return self.type_name in ENTRY_LEVEL


@dataclass
class TeamSeason:
    number: int
    name: str
    home_region: str
    entry_events: list[str] = field(default_factory=list)  # in date order
    eligible_events: list[str] = field(default_factory=list)
    advanced_from: str | None = None
    advanced_date: str | None = None

    def status(self, events: dict[str, Event]) -> str:
        if self.advanced_from:
            return "advanced"
        if self.home_region and not self.eligible_events:
            return "not_eligible"
        if any(events[c].status != DONE for c in self.eligible_events):
            return "in_play"
        return "out_of_chances"

    def remaining(self, events: dict[str, Event]) -> list[str]:
        if self.advanced_from:
            return []
        return [c for c in self.eligible_events if events[c].status != DONE]


def _order(e: Event):
    return (e.start, e.code)


def season_state(events: list[Event], teams: dict[int, tuple[str, str]],
                 region: str) -> dict[int, TeamSeason]:
    """teams: number -> (name, home region)."""
    state = {n: TeamSeason(n, name, home) for n, (name, home) in teams.items()}
    for e in sorted((e for e in events if e.entry_level), key=_order):
        for t in e.teams:
            ts = state.setdefault(t, TeamSeason(t, "", ""))
            ts.entry_events.append(e.code)
            if (len(ts.entry_events) <= MAX_ELIGIBLE_EVENTS and ts.home_region == e.region
                    and e.region == region):
                ts.eligible_events.append(e.code)
            if (ts.advanced_from is None and e.advanced and t in e.advanced
                    and e.code in ts.eligible_events):
                ts.advanced_from, ts.advanced_date = e.code, e.start
    return state


def skip_map(e: Event, state: dict[int, TeamSeason]) -> dict[int, str]:
    """Teams at event e that cannot take one of its spots."""
    skip = {}
    for t in e.teams:
        ts = state.get(t)
        if ts is None or e.code not in ts.eligible_events:
            skip[t] = NOT_ELIGIBLE
        elif ts.advanced_from and ts.advanced_from != e.code and ts.advanced_date < e.start:
            skip[t] = ALREADY_ADVANCED
        # Same-day advancement elsewhere is left as unknown (spec edge cases).
    return skip


def region_summary(events: list[Event], state: dict[int, TeamSeason], region: str) -> dict:
    by_code = {e.code: e for e in events}
    entry = [e for e in sorted(events, key=_order) if e.entry_level and e.region == region]
    event_rows = []
    for e in entry:
        skip = skip_map(e, state)
        contenders = [t for t in e.teams if t not in skip]
        already = [t for t, why in skip.items() if why == ALREADY_ADVANCED]
        event_rows.append({
            "code": e.code, "name": e.name, "date": e.start, "type": e.type_name,
            "status": e.status, "n_spots": e.n_spots, "registered": len(e.teams),
            "contenders": len(contenders), "already_advanced": len(already),
            "not_eligible": sum(1 for w in skip.values() if w == NOT_ELIGIBLE),
            "advanced": len(e.advanced or []),
            "spots_per_contender": (round(e.n_spots / len(contenders), 3)
                                    if e.n_spots and contenders else None),
        })
    home = [ts for ts in state.values() if ts.home_region == region]
    statuses = {ts.number: ts.status(by_code) for ts in home}
    spots_total = sum(e.n_spots or 0 for e in entry)
    spots_filled = sum(len(e.advanced or []) for e in entry if e.status == DONE)
    spots_left = sum(e.n_spots or 0 for e in entry if e.status != DONE)
    team_rows = [{
        "number": ts.number, "name": ts.name, "status": statuses[ts.number],
        "events_used": min(len(ts.entry_events), MAX_ELIGIBLE_EVENTS),
        "events_played": [c for c in ts.entry_events if by_code[c].status == DONE],
        "advanced_from": ts.advanced_from,
        "remaining_events": ts.remaining(by_code),
    } for ts in sorted(home, key=lambda x: x.number)]
    return {
        "summary": {
            "spots_total": spots_total, "spots_filled": spots_filled, "spots_left": spots_left,
            "teams": len(home),
            "advanced": sum(1 for s in statuses.values() if s == "advanced"),
            "in_play": sum(1 for s in statuses.values() if s == "in_play"),
            "out_of_chances": sum(1 for s in statuses.values() if s == "out_of_chances"),
            "missing_n": [e.code for e in entry if e.n_spots is None],
        },
        "events": event_rows,
        "teams": team_rows,
    }
