"""Raw FTC Events API JSON -> model.

Every API field name the spec marks "confirm" is read in this file and nowhere
else. All of them are VERIFY until checked against a live response.
"""
from __future__ import annotations

from datetime import date

from .engine import Alliance, AwardGiven, EventState, Rules
from .playoffs import apply_winner, playoff_places
from .points import (INSPIRE_POINTS, OTHER_AWARD_POINTS, OTHER_AWARDS, default_awards)
from .region import DONE, LIVE, UPCOMING, Event


def _day(s: str | None) -> str:
    return (s or "")[:10]


def parse_events(raw: dict, region: str, n_overrides: dict, today: date) -> list[Event]:
    out = []
    for e in (raw or {}).get("events", []):
        if e.get("regionCode") != region:
            continue
        start, end = _day(e.get("dateStart")), _day(e.get("dateEnd"))
        t = today.isoformat()
        status = UPCOMING if t < start else DONE if t > end else LIVE
        code = e["code"]
        out.append(Event(code=code, name=e.get("name", code), type_name=e.get("typeName", ""),
                         region=region, start=start, end=end, status=status,
                         n_spots=n_overrides.get(code)))
    return out


def parse_teams(pages: list[dict]) -> dict[int, tuple[str, str]]:
    teams = {}
    for page in pages:
        for t in (page or {}).get("teams", []):
            teams[t["teamNumber"]] = (t.get("nameShort") or "", t.get("homeRegion") or "")
    return teams


def parse_rankings(raw: dict) -> dict[int, int]:
    return {r["teamNumber"]: r["rank"] for r in (raw or {}).get("rankings", []) if r.get("rank")}


def quals_done(schedule_raw: dict, results_raw: dict) -> bool:
    scheduled = len((schedule_raw or {}).get("schedule", []))
    played = sum(1 for m in (results_raw or {}).get("matches", [])
                 if m.get("scoreRedFinal") is not None)
    return scheduled > 0 and played >= scheduled


def _team_no(v) -> int | None:
    """Alliance slots are team objects ({"teamNumber": ...}) in the v2 API; accept bare ints too."""
    if isinstance(v, dict):
        return v.get("teamNumber")
    return v or None


def parse_alliances(raw: dict) -> tuple[list[Alliance], dict[int, int]]:
    """VERIFY: round-2 picks are assumed to be numbered A+1..2A in alliance order."""
    rows = sorted((raw or {}).get("alliances", []), key=lambda a: a["number"])
    n_all = len(rows)
    alliances, sel = [], {}
    for a in rows:
        n = a["number"]
        captain = _team_no(a.get("captain"))
        teams = []
        if captain:
            teams.append(captain)
            sel[captain] = 21 - n
        for rnd in (1, 2, 3):
            t = _team_no(a.get(f"round{rnd}"))
            if t:
                teams.append(t)
                sel[t] = max(0, 21 - ((rnd - 1) * n_all + n))
        alliances.append(Alliance(n, teams))
    return alliances, sel


def playoff_results(raw: dict, alliances: list[Alliance]) -> list[tuple[int, int, int | None]]:
    by_team = {t: a.number for a in alliances for t in a.teams}
    out = []
    matches = sorted((raw or {}).get("matches", []),
                     key=lambda m: (m.get("actualStartTime") or "", m.get("series", 0),
                                    m.get("matchNumber", 0)))
    for m in matches:
        red = blue = None
        for t in m.get("teams", []):
            num = by_team.get(t.get("teamNumber"))
            if str(t.get("station", "")).lower().startswith("red"):
                red = red or num
            else:
                blue = blue or num
        rs, bs = m.get("scoreRedFinal"), m.get("scoreBlueFinal")
        if red is None or blue is None or rs is None or bs is None:
            continue
        winner = red if rs > bs else blue if bs > rs else None
        out.append((red, blue, winner))
    return out


def _award_key(name: str) -> str | None:
    if "inspire" in name.lower():
        return "Inspire"
    for k in OTHER_AWARDS:
        if k.lower() in name.lower():
            return k
    return None


def parse_awards(raw: dict) -> tuple[list[AwardGiven], dict[str, list[int]], bool]:
    """Returns (given, remaining, ceremony_done).

    VERIFY (open question 3): the ceremony is treated as done once Inspire 1st is posted,
    since it is announced last. Until then every unannounced place stays possible.
    """
    given, done = [], False
    remaining = default_awards()
    for a in (raw or {}).get("awards", []):
        key = _award_key(a.get("name", ""))
        place = a.get("series") or 1
        team = a.get("teamNumber")
        if key is None or not team or not 1 <= place <= 3:
            continue
        pts = (INSPIRE_POINTS if key == "Inspire" else OTHER_AWARD_POINTS)[place - 1]
        given.append(AwardGiven(key, pts, team))
        if pts in remaining[key]:
            remaining[key].remove(pts)
        if key == "Inspire" and place == 1:
            done = True
    if done:
        remaining = {}
    return given, remaining, done


def alliance_award_captains(raw: dict) -> tuple[int | None, int | None]:
    """Captains named in the Winning / Finalist Alliance awards, if posted."""
    win = fin = None
    for a in (raw or {}).get("awards", []):
        name = (a.get("name") or "").lower()
        if "captain" not in name:
            continue
        if name.startswith("winning alliance"):
            win = a.get("teamNumber")
        elif name.startswith("finalist alliance"):
            fin = a.get("teamNumber")
    return win, fin


def parse_advancement(raw) -> set[int] | None:
    """Teams holding advancement slots, from v2 /{season}/advancement/{eventCode}.

    Documented shape: {"slots": int, "advancement": [{"team": int | null, ...}]}.
    A null team is a skipped slot. Teams with status ALREADY_ADVANCING (seen in
    2025 data) are listed in order but pass their slot down, and declined slots
    pass down too, so neither counts as advancing from this event.
    """
    if not isinstance(raw, dict):
        return None
    out = {r["team"] for r in raw.get("advancement") or []
           if isinstance(r, dict) and r.get("team") and not r.get("declined")
           and r.get("status") != "ALREADY_ADVANCING"}
    return out or None


def parse_slots(raw) -> int | None:
    """N (number of advancing teams) from the same v2 advancement response."""
    if isinstance(raw, dict) and isinstance(raw.get("slots"), int) and raw["slots"] > 0:
        return raw["slots"]
    return None


def event_state(e: Event, skip: dict, rankings_raw, qual_sched_raw, qual_results_raw,
                alliances_raw, playoff_raw, awards_raw, advancement_raw,
                rules: Rules) -> EventState:
    ranks = parse_rankings(rankings_raw)
    alliances, sel = parse_alliances(alliances_raw)
    s = EventState(code=e.code, n_spots=e.n_spots, teams=list(e.teams),
                   num_alliances=len(alliances) or 4, skip=skip, qual_rank=ranks, rules=rules)
    s.quals_final = bool(alliances) or quals_done(qual_sched_raw, qual_results_raw)
    if alliances:
        places = playoff_places([a.number for a in alliances],
                                playoff_results(playoff_raw, alliances))
        by_team = {t: a.number for a in alliances for t in a.teams}
        win, fin = alliance_award_captains(awards_raw)
        places = apply_winner(places, by_team.get(win), by_team.get(fin))
        for a in alliances:
            a.place = places.get(a.number)
        s.alliances, s.selection_points = alliances, sel
    s.awards_given, s.awards_remaining, _ = parse_awards(awards_raw)
    s.official_advanced = parse_advancement(advancement_raw) if e.status == DONE else None
    if e.status == DONE and s.official_advanced is None and e.advanced:
        s.official_advanced = set(e.advanced)
    return s
