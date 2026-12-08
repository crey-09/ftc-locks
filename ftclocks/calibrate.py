"""Check the chance model on past events it was not fitted on.

  python -m ftclocks.calibrate --season 2025 [--runs 300] [--report docs/calibration.md]

For each held-out event, at three points (quals final, alliances set, playoffs
done), compare each contender's simulated chance with whether it really advanced.
Reports the Brier score (lower is better) against two baselines and a reliability
table: when the model says 70%, about 70% of those teams should have advanced.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .chance import Params, chances
from .engine import bounds
from .fit import skips_for, split, state_at
from .history import load_history

STAGES = [("quals", "Quals final"), ("selection", "Alliances set"),
          ("playoffs", "Playoffs done, before awards")]
BINS = [0, .05, .2, .4, .6, .8, .95, 1.0001]


def brier(pairs):
    return sum((p - y) ** 2 for p, y in pairs) / len(pairs) if pairs else float("nan")


def evaluate_season(records, p: Params, runs: int, limit: int | None = None):
    _, test = split(records)
    test = test[:limit] if limit else test
    skips = skips_for(records)
    results = {k: {"model": [], "base": [], "points": []} for k, _ in STAGES}
    for i, r in enumerate(test, 1):
        adv = set(r["advanced"])
        for stage, _ in STAGES:
            if stage != "quals" and not r["alliances"]:
                continue
            s = state_at(r, stage, skips[r["code"]])
            ch = chances(s, p, runs=runs, seed=i)
            if not ch:
                continue
            cont = [t for t in ch if t in s.qual_rank]
            base = min(1.0, s.n_spots / len(cont)) if cont else 0
            b = bounds(s)
            top = set(sorted(cont, key=lambda t: (-b[t].cur, s.qual_rank[t]))[:s.n_spots])
            for t in cont:
                y = 1.0 if t in adv else 0.0
                results[stage]["model"].append((ch[t], y))
                results[stage]["base"].append((base, y))
                results[stage]["points"].append((1.0 if t in top else 0.0, y))
        if i % 50 == 0:
            print(f"  {i}/{len(test)} events", file=sys.stderr, flush=True)
    return results, len(test)


def report(results, n_events, p: Params) -> str:
    lines = [f"# Chance model calibration", "",
             f"Model fitted on: {p.fitted_on}.",
             f"Checked on {n_events} other events from the same season.", "",
             "Brier score: mean squared error of the chance (0 is perfect; lower is better).",
             "", "| When | Teams | Model | Base rate (N / contenders) | Top N by points so far |",
             "|---|---|---|---|---|"]
    for stage, label in STAGES:
        r = results[stage]
        lines.append(f"| {label} | {len(r['model'])} | {brier(r['model']):.3f} | "
                     f"{brier(r['base']):.3f} | {brier(r['points']):.3f} |")
    for stage, label in STAGES:
        pairs = results[stage]["model"]
        lines += ["", f"## Reliability: {label}", "",
                  "| Model said | Teams | Average chance | Actually advanced |", "|---|---|---|---|"]
        for lo, hi in zip(BINS, BINS[1:]):
            got = [(q, y) for q, y in pairs if lo <= q < hi]
            if got:
                lines.append(f"| {lo:.0%}–{min(hi, 1):.0%} | {len(got)} | "
                             f"{sum(q for q, _ in got) / len(got):.1%} | "
                             f"{sum(y for _, y in got) / len(got):.1%} |")
    return "\n".join(lines) + "\n"


SEASON_POINTS = [("start", "Season start"), ("half", "Halfway through the region's events")]


def evaluate_regions(records, p: Params, runs: int, limit: int | None = None):
    """Season-level check: chance to advance from any event in the region."""
    from collections import defaultdict
    from .region import DONE, UPCOMING, Event, season_state
    from .season import season_chances
    by_region = defaultdict(list)
    for r in records:
        by_region[r["region"]].append(r)
    regions = [k for k, v in sorted(by_region.items()) if len(v) >= 2]
    regions = regions[:limit] if limit else regions
    results = {k: [] for k, _ in SEASON_POINTS}
    for i, region in enumerate(regions, 1):
        recs = sorted(by_region[region], key=lambda r: (r["start"], r["code"]))
        teams = {}
        for r in recs:
            for t, home in r["home"].items():
                teams.setdefault(int(t), ("", home))
        truth = set()
        for r in recs:
            truth |= set(r["advanced"])
        dates = sorted(r["start"] for r in recs)
        cut = dates[len(dates) // 2]
        for point, _ in SEASON_POINTS:
            events, ranks_so_far = [], {}
            for r in recs:
                done = point == "half" and r["start"] < cut
                ranked = sorted(int(t) for t in r["ranks"])
                events.append(Event(r["code"], r["code"], r["type"], region, r["start"],
                                    r["start"], DONE if done else UPCOMING, r["slots"], ranked,
                                    r["advanced"] if done else None))
                if done:
                    ranks_so_far[r["code"]] = {int(t): k for t, k in r["ranks"].items()}
            state = season_state(events, teams, region)
            ch = season_chances(events, state, region, ranks_so_far, p, runs=runs, seed=i)
            for t, c in ch.items():
                ts = state[t]
                if not ts.entry_events:
                    continue  # never played in the region
                if point == "half" and (ts.advanced_from or c in (0.0, 1.0)):
                    continue  # already decided by the halfway point
                results[point].append((c, 1.0 if t in truth else 0.0))
        if i % 10 == 0:
            print(f"  {i}/{len(regions)} regions", file=sys.stderr, flush=True)
    return results, len(regions)


def season_report(results, n_regions) -> str:
    lines = ["", "# Season-level check: chance to make the regional championship", "",
             f"Every region with 2+ entry-level events last season ({n_regions} regions), "
             "predicted from two points in the season and compared with who actually advanced. "
             "Halfway counts only teams not yet decided. Note: the award and playoff weights were "
             "fitted on half of these events, so this check is not fully held out.", "",
             "| When | Teams | Model Brier | Base rate Brier |", "|---|---|---|---|"]
    for point, label in SEASON_POINTS:
        pairs = results[point]
        if not pairs:
            continue
        rate = sum(y for _, y in pairs) / len(pairs)
        lines.append(f"| {label} | {len(pairs)} | {brier(pairs):.3f} | "
                     f"{brier([(rate, y) for _, y in pairs]):.3f} |")
    for point, label in SEASON_POINTS:
        pairs = results[point]
        lines += ["", f"## Reliability: {label}", "",
                  "| Model said | Teams | Average chance | Actually advanced |", "|---|---|---|---|"]
        for lo, hi in zip(BINS, BINS[1:]):
            got = [(q, y) for q, y in pairs if lo <= q < hi]
            if got:
                lines.append(f"| {lo:.0%}–{min(hi, 1):.0%} | {len(got)} | "
                             f"{sum(q for q, _ in got) / len(got):.1%} | "
                             f"{sum(y for _, y in got) / len(got):.1%} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--season", type=int, default=2025)
    ap.add_argument("--runs", type=int, default=300)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--report")
    ap.add_argument("--season-runs", type=int, default=200)
    args = ap.parse_args(argv)
    p = Params.load()
    records = load_history(args.season)
    results, n = evaluate_season(records, p, args.runs, args.limit)
    text = report(results, n, p)
    sres, nreg = evaluate_regions(records, p, args.season_runs, args.limit)
    text += season_report(sres, nreg)
    print(text)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
