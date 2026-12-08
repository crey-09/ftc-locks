import unittest

from ftclocks.engine import ALREADY_ADVANCED, NOT_ELIGIBLE
from ftclocks.playoffs import apply_winner, playoff_places
from ftclocks.region import DONE, UPCOMING, Event, region_summary, season_state, skip_map


class PlayoffsTest(unittest.TestCase):
    def test_four_alliance_double_elim(self):
        m = [(1, 4, 1), (2, 3, 2),      # upper round 1
             (4, 3, 3),                 # lower: 4 out (2 losses) -> 4th
             (1, 2, 1),                 # upper final
             (3, 2, 2)]                 # lower final: 3 out -> 3rd
        places = playoff_places([1, 2, 3, 4], m)
        self.assertEqual((places[4], places[3]), (4, 3))
        # Lower-bracket alliance wins a final: format unknown, so stay open.
        places = playoff_places([1, 2, 3, 4], m + [(1, 2, 2)])
        self.assertIsNone(places[1])
        places = playoff_places([1, 2, 3, 4], m + [(1, 2, 2), (1, 2, 2)])
        self.assertEqual((places[2], places[1]), (1, 2))

    def test_real_six_alliance_event(self):
        # USINWEQ1 (Dec 5, 2026), alliance numbers only. One tie, one final match.
        m = [(4, 5, 5), (3, 6, 6), (1, 5, 5), (2, 6, 2), (1, 3, 3), (6, 4, 6),
             (5, 2, None), (5, 2, 2), (6, 3, 3), (5, 3, 5), (2, 5, 2)]
        places = playoff_places([1, 2, 3, 4, 5, 6], m)
        self.assertEqual([places[a] for a in (2, 5, 3, 6)], [1, 2, 3, 4])
        self.assertEqual({places[1], places[4]}, {5, 6})

    def test_alliance_awards_settle_finals(self):
        places = apply_winner({1: None, 2: None, 3: 3}, 2, 1)
        self.assertEqual((places[2], places[1]), (1, 2))

    def test_ties_ignored(self):
        self.assertEqual(playoff_places([1, 2], [(1, 2, None)]), {1: None, 2: None})


class RegionTest(unittest.TestCase):
    def setUp(self):
        mk = lambda code, day, status, teams, adv=None: Event(
            code, code, "Qualifier", "IN", f"2026-12-{day:02d}", f"2026-12-{day:02d}",
            status, 2, teams, adv)
        self.events = [mk("Q1", 1, DONE, [1, 2, 3, 9], [1, 2]),
                       mk("Q2", 8, DONE, [1, 3, 4], [3, 4]),
                       mk("Q3", 15, DONE, [3, 5]),
                       mk("Q4", 22, UPCOMING, [1, 3, 5, 9])]
        self.teams = {1: ("A", "IN"), 2: ("B", "IN"), 3: ("C", "IN"), 4: ("D", "IN"),
                      5: ("E", "IN"), 9: ("Z", "OH")}
        self.state = season_state(self.events, self.teams, "IN")

    def test_three_event_limit_and_advancement(self):
        st = self.state
        self.assertEqual(st[1].advanced_from, "Q1")
        self.assertEqual(st[3].advanced_from, "Q2")
        self.assertEqual(st[3].eligible_events, ["Q1", "Q2", "Q3"])  # Q4 is its 4th
        self.assertEqual(st[9].eligible_events, [])  # out of region

    def test_skip_map(self):
        skip = skip_map(self.events[3], self.state)
        self.assertEqual(skip[1], ALREADY_ADVANCED)
        self.assertEqual(skip[3], NOT_ELIGIBLE)
        self.assertEqual(skip[9], NOT_ELIGIBLE)
        self.assertNotIn(5, skip)

    def test_summary(self):
        s = region_summary(self.events, self.state, "IN")
        self.assertEqual(s["summary"]["spots_left"], 2)
        q4 = s["events"][3]
        self.assertEqual((q4["contenders"], q4["already_advanced"], q4["spots_per_contender"]),
                         (1, 1, 2.0))


if __name__ == "__main__":
    unittest.main()


class AdvancementParseTest(unittest.TestCase):
    def test_already_advancing_and_declined_not_counted(self):
        from ftclocks.adapt import parse_advancement, parse_slots
        raw = {"slots": 2, "advancement": [
            {"team": 1, "status": "ALREADY_ADVANCING", "declined": False},
            {"team": 2, "status": "FIRST", "declined": False},
            {"team": 3, "status": "FIRST", "declined": True},
            {"team": 4, "status": "FIRST", "declined": False},
            {"team": None, "status": None, "declined": False}]}
        self.assertEqual(parse_advancement(raw), {2, 4})
        self.assertEqual(parse_slots(raw), 2)
