"""Advancement point values (Competition Manual Section 4, BIOBUZZ season).

Anything marked VERIFY is an assumption to check against the manual before the
engine is trusted.
"""
from __future__ import annotations

from functools import lru_cache
from math import ceil, sqrt
from statistics import NormalDist

# VERIFY: FRC-style district curve, scaled so 1st place earns 16 and last earns about 2.
QUAL_ALPHA = 1.07
QUAL_SCALE = 7
QUAL_OFFSET = 9
QUAL_MAX = QUAL_SCALE + QUAL_OFFSET  # 16

PLAYOFF_POINTS = {1: 40, 2: 20, 3: 10, 4: 5}
INSPIRE_POINTS = [60, 30, 15]
OTHER_AWARD_POINTS = [12, 6, 3]
# Points-eligible judged awards (A211). VERIFY the list for this season.
# Sustain and Reach appear in real 2026 results; Motivate did not, but listing an
# award that never comes only makes the engine more cautious, never wrong.
OTHER_AWARDS = ["Think", "Connect", "Innovate", "Control", "Motivate", "Design",
                "Sustain", "Reach"]


def _erfinv(y: float) -> float:
    return NormalDist().inv_cdf((y + 1) / 2) / sqrt(2)


@lru_cache(maxsize=None)
def qual_points(rank: int, n_teams: int) -> int:
    """Qualification-rank advancement points for `rank` (1-based) among `n_teams`."""
    if n_teams < 1 or not 1 <= rank <= n_teams:
        raise ValueError(f"rank {rank} out of range for {n_teams} teams")
    x = (n_teams - 2 * rank + 2) / (QUAL_ALPHA * n_teams)
    return ceil(_erfinv(x) * QUAL_SCALE / _erfinv(1 / QUAL_ALPHA) + QUAL_OFFSET)


def playoff_value(place: int | None) -> int:
    return PLAYOFF_POINTS.get(place, 0) if place else 0


def selection_values(num_alliances: int, alliance_size: int) -> list[int]:
    """Every selection slot's value: captain of alliance n and the nth pick each earn 21 - n.

    VERIFY: later-round picks (3-team alliances) are assumed to continue the count.
    """
    captains = [21 - n for n in range(1, num_alliances + 1)]
    picks = [max(0, 21 - k) for k in range(1, num_alliances * (alliance_size - 1) + 1)]
    return captains + picks


def default_awards() -> dict[str, list[int]]:
    """Award name -> points for each place still to be given out (all of them, before the ceremony)."""
    awards = {"Inspire": list(INSPIRE_POINTS)}
    for name in OTHER_AWARDS:
        awards[name] = list(OTHER_AWARD_POINTS)
    return awards
