"""Fit the chance model (ftclocks/chance.py) on half of a past season.

  python -m ftclocks.fit --season 2025

Events are split by position in date order: even ones fit the model, odd ones are
left for ftclocks.calibrate. Writes ftclocks/model.json.
"""
from __future__ import annotations

import argparse
import math
import sys
from collections import Counter, defaultdict

from .chance import AWARD_NAMES, Params, strengths
from .engine import ALREADY_ADVANCED, Alliance, AwardGiven, EventState, Rules
from .history import load_history
from .points import (INSPIRE_POINTS, OTHER_AWARD_POINTS, OTHER_AWARDS, default_awards,
                     playoff_value)
from .region import DONE, Event, season_state, skip_map

SIZE_BUCKETS = [0, 13, 21, 29]


def split(records: list[dict]) -> tuple[list[dict], list[dict]]:
    return records[0::2], records[1::2]


def _ints(d: dict) -> dict[int, int]:
    return {int(k): v for k, v in d.items()}


# ---------- turning a history record into engine states ----------

def skips_for(records: list[dict]) -> dict[str, dict[int, str]]:
    """Skip map for every event, rebuilt from the season (plus FIRST's ALREADY_ADVANCING marks)."""
    by_region = defaultdict(list)
    for r in records:
        by_region[r["region"]].append(r)
    out = {}
    for region, recs in by_region.items():
        events, teams = [], {}
        for r in recs:
            ranked = sorted(_ints(r["ranks"]))
            events.append(Event(r["code"], r["code"], r["type"], region, r["start"], r["start"],
                                DONE, r["slots"], ranked, r["advanced"]))
            for t, home in _ints(r["home"]).items():
                teams.setdefault(t, ("", home))
        state = season_state(events, teams, region)
        for e, r in zip(events, recs):
            skip = skip_map(e, state)
            for team, status, _ in r["adv_list"]:
                if team and status == "ALREADY_ADVANCING":
                    skip[team] = ALREADY_ADVANCED
            out[r["code"]] = skip
    return out


def state_at(r: dict, stage: str, skip: dict[int, str]) -> EventState:
    """stage: 'quals' (quals final), 'selection' (alliances set), 'playoffs' (finishes set)."""
    ranks = _ints(r["ranks"])
    s = EventState(code=r["code"], n_spots=r["slots"], teams=sorted(ranks),
                   num_alliances=len(r["alliances"]) or 4, skip=dict(skip), qual_rank=ranks,
                   quals_final=True, awards_remaining=default_awards(), rules=Rules())
    if stage == "quals" or not r["alliances"]:
        return s
    n_all = len(r["alliances"])
    sel = {}
    for a in r["alliances"]:
        for k, t in enumerate(a["teams"]):
            sel[t] = 21 - a["number"] if k == 0 else max(0, 21 - ((k - 1) * n_all + a["number"]))
    s.selection_points = sel
    s.alliances = [Alliance(a["number"], list(a["teams"]),
                            a["place"] if stage == "playoffs" else None) for a in r["alliances"]]
    return s


# ---------- likelihoods ----------

def _selection_events(train):
    out = []
    for r in train:
        ranks = _ints(r["ranks"])
        if not r["alliances"]:
            continue
        st = strengths(ranks)
        out.append((st, sorted(ranks, key=ranks.get), r["alliances"]))
    return out


def ll_picks(beta, events) -> float:
    ll = 0.0
    for st, order, alliances in events:
        avail = list(order)
        rounds = max(len(a["teams"]) for a in alliances)
        ok = True
        for a in alliances:  # round 1 interleaves with captains
            cap = a["teams"][0]
            if cap not in avail:
                ok = False
                break
            avail.remove(cap)
            if len(a["teams"]) > 1:
                t = a["teams"][1]
                if t not in avail:
                    ok = False
                    break
                z = sum(math.exp(beta * st[x]) for x in avail)
                ll += beta * st[t] - math.log(z)
                avail.remove(t)
        for k in range(2, rounds):
            for a in alliances:
                if not ok or len(a["teams"]) <= k:
                    continue
                t = a["teams"][k]
                if t not in avail:
                    ok = False
                    break
                z = sum(math.exp(beta * st[x]) for x in avail)
                ll += beta * st[t] - math.log(z)
                avail.remove(t)
    return ll


def ll_playoffs(gamma, train) -> float:
    ll = 0.0
    for r in train:
        al = r["alliances"]
        places = [a["place"] for a in al]
        if not al or any(q is None for q in places):
            continue
        st = strengths(_ints(r["ranks"]))
        strength = {a["number"]: sum(st.get(t, 0) for t in a["teams"]) / len(a["teams"])
                    for a in al}
        left = {a["number"] for a in al}
        for a in sorted(al, key=lambda a: a["place"])[:min(4, len(al) - 1)]:
            z = sum(math.exp(gamma * strength[x]) for x in left)
            ll += gamma * strength[a["number"]] - math.log(z)
            left.discard(a["number"])
    return ll


def _award_events(train):
    out = []
    order = {n: i for i, n in enumerate(OTHER_AWARDS + ["Inspire"])}
    for r in train:
        ranks = _ints(r["ranks"])
        st = strengths(ranks)
        pp = {t: playoff_value(a["place"]) for a in r["alliances"] for t in a["teams"]}
        given = sorted(((n, pl, t) for n, pl, t in r["awards"] if t in ranks),
                       key=lambda x: (order.get(x[0], 99), x[1]))
        if given:
            out.append((list(ranks), st, pp, given))
    return out


def ll_awards(x, events) -> float:
    i_s, i_p, o_s, o_p, log_rep = x
    rep = math.exp(log_rep)
    ll = 0.0
    for teams, st, pp, given in events:
        held = Counter()
        won = set()
        for name, _, t in given:
            a_s, a_p = (i_s, i_p) if name == "Inspire" else (o_s, o_p)
            cands = [c for c in teams if (name, c) not in won]
            def w(c):
                return math.exp(a_s * st[c] + a_p * pp.get(c, 0) / 40) * rep ** held[c]
            ll += math.log(w(t)) - math.log(sum(w(c) for c in cands))
            held[t] += 1
            won.add((name, t))
    return ll


def maximize(f, x0: list[float], step: float = 1.0, tol: float = 0.01,
             bound: float = 15.0) -> list[float]:
    """Coordinate ascent with step halving: slow, dependency-free, fine for 5 parameters.

    Parameters are kept within +-bound, so tiny or perfectly separated data cannot
    send them off to infinity.
    """
    f0 = f

    def f(y):
        return f0(y) if all(abs(v) <= bound for v in y) else float("-inf")

    x, best = list(x0), f(x0)
    while step >= tol:
        improved = False
        for i in range(len(x)):
            for d in (step, -step):
                y = list(x)
                y[i] += d
                v = f(y)
                if v > best:
                    x, best, improved = y, v, True
                    break
        if not improved:
            step /= 2
    return x


# ---------- event-size tables ----------

def _bucket(n):
    return max(b for b in SIZE_BUCKETS if n >= b)


def size_tables(train):
    alli = defaultdict(Counter)
    places = defaultdict(lambda: defaultdict(Counter))
    for r in train:
        b = _bucket(len(r["ranks"]))
        if r["alliances"]:
            alli[b][len(r["alliances"])] += 1
        got = Counter(n for n, _, _ in r["awards"])
        for name in AWARD_NAMES:
            places[b][name][min(got.get(name, 0), 3)] += 1
    alliances_by_size = [[b, alli[b].most_common(1)[0][0]] for b in SIZE_BUCKETS if alli[b]]
    award_places = [[b, {n: places[b][n].most_common(1)[0][0] for n in AWARD_NAMES}]
                    for b in SIZE_BUCKETS if places[b]]
    return alliances_by_size, award_places


def season_tables(train):
    """Rank consistency between a team's events, and spots per registered team."""
    import statistics
    from .season import q_score
    seq = defaultdict(list)
    for r in sorted(train, key=lambda r: r["start"]):
        n = len(r["ranks"])
        for t, rk in r["ranks"].items():
            seq[t].append(q_score(rk, n))
    pairs = [(s[i], s[j]) for s in seq.values() for i in range(len(s))
             for j in range(i + 1, len(s))]
    rho = statistics.correlation(*zip(*pairs)) if len(pairs) > 10 else 0.35
    by_region = defaultdict(lambda: [0, 0])
    for r in train:
        by_region[r["region"]][0] += r["slots"]
        by_region[r["region"]][1] += len(r["ranks"])
    total = [sum(v[i] for v in by_region.values()) for i in (0, 1)]
    return (round(rho, 4), round(total[0] / total[1], 4),
            {k: round(a / b, 4) for k, (a, b) in sorted(by_region.items()) if b})


def fit(records: list[dict], season: int) -> Params:
    train, _ = split(records)
    p = Params()
    sel_events = _selection_events(train)
    p.pick_beta = maximize(lambda x: ll_picks(x[0], sel_events), [p.pick_beta])[0]
    p.playoff_gamma = maximize(lambda x: ll_playoffs(x[0], train), [p.playoff_gamma])[0]
    aw = _award_events(train)
    x = maximize(lambda x: ll_awards(x, aw),
                 [p.inspire_s, p.inspire_p, p.other_s, p.other_p, math.log(p.repeat)])
    p.inspire_s, p.inspire_p, p.other_s, p.other_p = x[:4]
    p.repeat = math.exp(x[4])
    p.alliances_by_size, p.award_places = size_tables(train)
    p.rank_rho, p.slots_ratio, p.slots_ratio_by_region = season_tables(train)
    p.fitted_on = f"{len(train)} events from the {season} season (every other event by date)"
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--season", type=int, default=2025)
    args = ap.parse_args(argv)
    records = load_history(args.season)
    p = fit(records, args.season)
    p.save()
    for k in ("pick_beta", "playoff_gamma", "inspire_s", "inspire_p", "other_s", "other_p",
              "repeat", "rank_rho", "slots_ratio"):
        print(f"{k:14s} {getattr(p, k):.3f}")
    print("alliances by size:", p.alliances_by_size)
    print("award places by size:", p.award_places)
    print(p.fitted_on)
    return 0


if __name__ == "__main__":
    sys.exit(main())
