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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--season", type=int, default=2025)
    ap.add_argument("--runs", type=int, default=300)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--report")
    args = ap.parse_args(argv)
    p = Params.load()
    results, n = evaluate_season(load_history(args.season), p, args.runs, args.limit)
    text = report(results, n, p)
    print(text)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
