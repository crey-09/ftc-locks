import random
import unittest

from ftclocks.chance import Params, chances, prepare, run_once
from ftclocks.engine import LOCKED, evaluate
from tests.test_engine import small_event
from tests.test_safety import random_state


class ChanceTest(unittest.TestCase):
    def test_simulation_never_contradicts_a_lock(self):
        rng = random.Random(1)
        p = Params()
        checked = 0
        for trial in range(300):
            s = random_state(rng)
            locked = {t for t, r in evaluate(s).items() if r.status == LOCKED}
            if not locked:
                continue
            pr = prepare(s, p)
            for _ in range(100):
                winners = set(run_once(pr, p, s.n_spots, rng))
                self.assertTrue(locked <= winners, f"trial {trial}: locked {locked}, sim {winners}")
                checked += 1
        self.assertGreater(checked, 1000)

    def test_chances_add_up_to_spots(self):
        rng = random.Random(2)
        for _ in range(50):
            s = random_state(rng)
            ch = chances(s, Params(), runs=200, trust_math=False)
            self.assertAlmostEqual(sum(ch.values()), min(s.n_spots, len(s.contenders)), places=6)

    def test_no_chance_during_quals_and_exact_when_official(self):
        self.assertIsNone(chances(small_event(quals_final=False), Params(), runs=10))
        ch = chances(small_event(official_advanced={2}), Params(), runs=10)
        self.assertEqual((ch[2], ch[1]), (1.0, 0.0))

    def test_stronger_team_more_likely(self):
        s = small_event(n_spots=2)  # quals final, everything else still to come
        ch = chances(s, Params(), runs=3000)
        self.assertGreater(ch[1], ch[6])


if __name__ == "__main__":
    unittest.main()
