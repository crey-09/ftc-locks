"""Playoff places from match results.

Input is a normalized, time-ordered list of (red_alliance, blue_alliance, winner)
with alliance numbers; adapt.py builds it from the API.

Model (VERIFY against Competition Manual Section 4): double elimination, so an
alliance is out after its second loss. Once two alliances are left, their next
matches are the finals, and the first to two finals wins takes 1st place.
Eliminated alliances take the worst place still open, in elimination order.
"""
from __future__ import annotations


def playoff_places(alliance_numbers: list[int],
                   matches: list[tuple[int, int, int | None]]) -> dict[int, int | None]:
    places: dict[int, int | None] = {a: None for a in alliance_numbers}
    losses = {a: 0 for a in alliance_numbers}
    finals_wins: dict[int, int] = {}
    next_place = len(alliance_numbers)

    def alive():
        return [a for a, p in places.items() if p is None]

    for red, blue, winner in matches:
        if winner is None or red not in places or blue not in places:
            continue  # tie (replayed) or unknown alliance
        loser = blue if winner == red else red
        if places[red] is not None or places[blue] is not None:
            continue
        if len(alive()) == 2:
            finals_wins[winner] = finals_wins.get(winner, 0) + 1
            if finals_wins[winner] >= 2:
                places[winner], places[loser] = 1, 2
            continue
        losses[loser] += 1
        if losses[loser] >= 2:
            places[loser] = next_place
            next_place -= 1
    return places
