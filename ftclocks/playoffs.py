"""Playoff places from match results.

Input is a normalized, time-ordered list of (red_alliance, blue_alliance, winner)
with alliance numbers; adapt.py builds it from the API.

Model: double elimination, so an alliance is out after its second loss, and
eliminated alliances take the worst place still open, in elimination order.

Finals: real 2026 data (USINWEQ1) shows a single final match won by the
upper-bracket alliance ending the event. Finals are treated as decided when the
winner has fewer bracket losses than the loser (true under any format), or once
an alliance has two finals wins. If the lower-bracket alliance wins one final,
places stay open until a second win or the Winning Alliance award (see
`apply_winner`): slower, never wrong.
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
            if losses[winner] < losses[loser] or finals_wins[winner] >= 2:
                places[winner], places[loser] = 1, 2
            continue
        losses[loser] += 1
        if losses[loser] >= 2:
            places[loser] = next_place
            next_place -= 1
    return places


def apply_winner(places: dict[int, int | None], winner: int | None,
                 finalist: int | None) -> dict[int, int | None]:
    """Settle 1st and 2nd from the official Winning / Finalist Alliance awards."""
    if winner in places and finalist in places and winner != finalist:
        places = dict(places)
        places[winner], places[finalist] = 1, 2
    return places
