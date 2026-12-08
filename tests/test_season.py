import unittest

from ftclocks.chance import Params
from ftclocks.region import DONE, UPCOMING, Event, season_state
from ftclocks.season import estimate_n, season_chances, skill_posterior


class SeasonTest(unittest.TestCase):
    def setUp(self):
        mk = lambda code, day, status, teams, n, adv=None: Event(
            code, code, "Qualifier", "IN", f"2027-01-{day:02d}", f"2027-01-{day:02d}",
            status, n, teams, adv)
        self.events = [mk("Q1", 1, DONE, list(range(1, 13)), 2, [1, 2]),
                       mk("Q2", 8, UPCOMING, list(range(1, 13)), 3),
                       mk("Q3", 15, UPCOMING, list(range(7, 19)), None)]
        self.teams = {t: ("", "IN") for t in range(1, 19)}
        self.teams[19] = ("", "IN")  # registered nowhere
        self.state = season_state(self.events, self.teams, "IN")
        ranks = {"Q1": {t: t for t in range(1, 13)}}
        self.ch = season_chances(self.events, self.state, "IN", ranks, Params(), runs=400)

    def test_facts(self):
        self.assertEqual((self.ch[1], self.ch[2]), (1.0, 1.0))  # advanced at Q1
        self.assertEqual(self.ch[19], 0.0)                     # no events
        for t in range(3, 19):
            self.assertTrue(0.001 <= self.ch[t] <= 0.999)

    def test_expected_advancers_match_spots(self):
        n3 = estimate_n(self.events[2], self.events, Params(), "IN")
        self.assertEqual(n3, 2)  # 2 spots / 12 teams so far, times 12 registered
        expected = sum(self.ch.values())
        self.assertAlmostEqual(expected, 2 + 3 + n3, delta=0.15)

    def test_better_early_results_help(self):
        self.assertGreater(self.ch[3], self.ch[12])

    def test_posterior_shrinks(self):
        m1, v1 = skill_posterior([1.0], 0.35)
        m3, v3 = skill_posterior([1.0, 1.0, 1.0], 0.35)
        self.assertLess(m1, m3)
        self.assertLess(v3, v1)
        self.assertEqual(skill_posterior([], 0.35), (0.0, 0.35))


if __name__ == "__main__":
    unittest.main()
