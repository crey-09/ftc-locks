"""Turn engine and region results into the JSON files the site reads."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .chance import chances
from .engine import PHASE_LABELS, EventState, evaluate, phase, pool
from .points import qual_points
from .region import Event, TeamSeason


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def event_json(e: Event, s: EventState, season: int, names: dict[int, str],
               chance_runs: int = 2000) -> dict:
    res = evaluate(s)
    ch = chances(s, runs=chance_runs) if chance_runs else None
    ph = phase(s)
    rows = []
    for t in s.teams:
        r = res[t]
        b = r.bounds
        rank = s.qual_rank.get(t)
        rows.append({
            "rank": rank, "team": t, "name": names.get(t, ""),
            "qual": b.qual, "selection": b.selection, "playoff": b.playoff, "awards": b.awards,
            "total": b.cur, "floor": b.floor, "max": b.ceil,
            "projected_qual": (qual_points(rank, len(s.teams))
                               if rank and not s.quals_final else None),
            "status": r.status,
            "lock_pct": None if r.lock_pct is None else round(r.lock_pct, 4),
            "chance": None if not ch or t not in ch else round(ch[t], 3),
            "need_sum": r.need_sum,
            "threats": [dict(th, rank=s.qual_rank.get(th["team"]), name=names.get(th["team"], ""))
                        for th in r.threats],
        })
    rows.sort(key=lambda x: (-x["total"], x["rank"] or 999))
    return {
        "code": e.code, "name": e.name, "season": season, "date": e.start, "end": e.end,
        "type": e.type_name, "status": e.status, "n_spots": s.n_spots,
        "n_missing": e.n_spots is None,
        "phase": ph, "phase_label": PHASE_LABELS[ph],
        "pool_n": pool(s, s.n_spots), "updated": now_iso(), "standings": rows,
    }


def by_code_status(events: list[Event], code: str) -> str | None:
    return next((e.status for e in events if e.code == code), None)


def add_season_chances(summary: dict, events: list[Event], state: dict[int, TeamSeason],
                       region: str, event_data: dict[str, dict],
                       live_states: dict[str, EventState] | None = None,
                       runs: int = 1000) -> dict[int, float]:
    """Annotate a region summary with each team's chance to make the state championship."""
    from .chance import Params
    from .season import estimate_n, season_chances
    p = Params.load()
    ranks_so_far = {}
    for code, data in event_data.items():
        if data.get("phase") not in (None, "quals"):
            ranks_so_far[code] = {r["team"]: r["rank"] for r in data["standings"] if r["rank"]}
    ch = season_chances(events, state, region, ranks_so_far, p, live_states, runs=runs)
    # The lock math settles some teams before FIRST posts results.
    status_at = {}
    for code, data in event_data.items():
        if by_code_status(events, code) != "done":
            for r in data["standings"]:
                status_at[(r["team"], code)] = r["status"]
    for t in ch:
        ts = state.get(t)
        if not ts or ts.advanced_from:
            continue
        left = ts.remaining({e.code: e for e in events})
        if any(status_at.get((t, c)) == "locked" for c in left):
            ch[t] = 1.0
        elif left and all(status_at.get((t, c)) == "eliminated" for c in left):
            ch[t] = 0.0
    by_code = {e.code: e for e in events}
    for row in summary["events"]:
        e = by_code[row["code"]]
        row["n_est"] = None if e.n_spots else estimate_n(e, events, p, region)
    for row in summary["teams"]:
        row["chance"] = None if ch.get(row["number"]) is None else round(ch[row["number"]], 3)
    left = [r for r in summary["events"] if r["status"] != "done"]
    summary["summary"]["spots_left_est"] = sum((r["n_spots"] or r["n_est"] or 0) for r in left)
    summary["summary"]["season_model"] = p.fitted_on
    return ch


def team_json(ts: TeamSeason, status: str, events: dict[str, Event],
              event_data: dict[str, dict], season: int,
              state_chance: float | None = None) -> dict:
    played = []
    for code in ts.entry_events:
        e = events[code]
        row = next((r for r in event_data.get(code, {}).get("standings", [])
                    if r["team"] == ts.number), None)
        played.append({
            "code": code, "name": e.name, "date": e.start, "event_status": e.status,
            "eligible": code in ts.eligible_events,
            "status": row["status"] if row else None,
            "total": row["total"] if row else None,
            "lock_pct": row["lock_pct"] if row else None,
            "chance": row.get("chance") if row else None,
        })
    focus = None
    order = ([c for c in ts.entry_events if events[c].status == "live"]
             + [c for c in ts.entry_events if events[c].status == "upcoming"]
             + [c for c in reversed(ts.entry_events) if events[c].status == "done"])
    for code in order:
        data = event_data.get(code)
        row = data and next((r for r in data["standings"] if r["team"] == ts.number), None)
        focus = {"code": code, "name": events[code].name, "date": events[code].start,
                 "event_status": events[code].status}
        if row:
            focus.update({
                "phase_label": data["phase_label"], "n_spots": data["n_spots"],
                "pool_n": data["pool_n"], "status": row["status"], "total": row["total"],
                "floor": row["floor"], "max": row["max"], "need_sum": row["need_sum"],
                "lock_pct": row["lock_pct"], "chance": row.get("chance"),
                "threats": row["threats"],
            })
        break
    return {
        "number": ts.number, "name": ts.name, "home_region": ts.home_region, "season": season,
        "status": status, "advanced_from": ts.advanced_from,
        "state_chance": None if state_chance is None else round(state_chance, 3),
        "events_used": min(len(ts.entry_events), 3), "events": played,
        "remaining_events": ts.remaining(events), "focus": focus, "updated": now_iso(),
    }


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":")))
