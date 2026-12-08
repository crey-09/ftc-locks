import unittest

from ftclocks.engine import (ALREADY_ADVANCED, ADVANCED, CONTENTION, ELIMINATED, LOCKED,
                             PHASE_AWARDS, PHASE_PLAYOFFS, PHASE_QUALS, Alliance, EventState,
                             evaluate, phase, pool)
from ftclocks.points import qual_points, selection_values


class PointsTest(unittest.TestCase):
    def test_qual_points_range(self):
        for n in (8, 16, 24, 40):
            pts = [qual_points(r, n) for r in range(1, n + 1)]
            self.assertEqual(pts[0], 16)
            self.assertGreaterEqual(pts[-1], 2)
            self.assertEqual(pts, sorted(pts, reverse=True))

    def test_selection_values(self):
        self.assertEqual(selection_values(4, 2), [20, 19, 18, 17, 20, 19, 18, 17])


def small_event(**kw):
    teams = [1, 2, 3, 4, 5, 6]
    s = EventState(code="E", n_spots=1, teams=teams, num_alliances=2,
                   qual_rank={t: t for t in teams}, quals_final=True)
    for k, v in kw.items():
        setattr(s, k, v)
    return s


class EngineTest(unittest.TestCase):
    def test_no_locks_during_quals(self):
        s = small_event(quals_final=False)
        self.assertEqual(phase(s), PHASE_QUALS)
        self.assertTrue(all(r.status == CONTENTION for r in evaluate(s).values()))

    def test_winner_locks_when_nothing_left(self):
        s = small_event(selection_points={1: 20, 3: 20, 2: 19, 4: 19},
                        alliances=[Alliance(1, [1, 3], 1), Alliance(2, [2, 4], 2)])
        self.assertEqual(phase(s), "awards_done")
        res = evaluate(s)
        self.assertEqual(res[1].status, LOCKED)
        self.assertEqual(res[6].status, ELIMINATED)

    def test_awards_keep_it_open(self):
        s = small_event(selection_points={1: 20, 3: 20, 2: 19, 4: 19},
                        alliances=[Alliance(1, [1, 3], 1), Alliance(2, [2, 4], 2)],
                        awards_remaining={"Inspire": [60, 30, 15]})
        self.assertEqual(phase(s), PHASE_AWARDS)
        self.assertEqual(evaluate(s)[1].status, CONTENTION)

    def test_pool_caps_by_n(self):
        s = small_event(selection_points={1: 20, 3: 20, 2: 19, 4: 19},
                        alliances=[Alliance(1, [1, 3]), Alliance(2, [2, 4])])
        self.assertEqual(phase(s), PHASE_PLAYOFFS)
        self.assertEqual(pool(s, 1), 40)
        self.assertEqual(pool(s, 3), 40 + 40 + 20)

    def test_skipped_teams_and_official(self):
        s = small_event(skip={2: ALREADY_ADVANCED}, official_advanced={1})
        res = evaluate(s)
        self.assertEqual(res[2].status, ALREADY_ADVANCED)
        self.assertEqual(res[1].status, ADVANCED)
        self.assertEqual(res[3].status, ELIMINATED)

    def test_unknown_n_decides_nothing(self):
        s = small_event(n_spots=None, selection_points={1: 20, 3: 20, 2: 19, 4: 19},
                        alliances=[Alliance(1, [1, 3], 1), Alliance(2, [2, 4], 2)])
        self.assertTrue(all(r.status == CONTENTION for r in evaluate(s).values()))
        self.assertEqual(pool(s, s.n_spots), 0)

    def test_more_spots_than_contenders(self):
        s = small_event(n_spots=6)
        s.selection_points = None
        self.assertTrue(all(r.status == LOCKED for r in evaluate(s).values()))


if __name__ == "__main__":
    unittest.main()
