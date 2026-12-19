import itertools
import random
import unittest

from pinweave.matching import minimum_move


class TestMatching(unittest.TestCase):
    def compare_to_enumeration(self, allowed, current):
        n = len(current)
        perms = [p for p in itertools.permutations(range(n))
                 if all(allowed[i][j] for i, j in enumerate(p))]
        answer = minimum_move(allowed, current)
        if not perms:
            self.assertEqual(answer["kind"], "impossible")
            rows = answer["rows"]
            neighbours = {j for i in rows for j in range(n) if allowed[i][j]}
            self.assertEqual(set(answer["columns"]), neighbours)
            self.assertLess(len(neighbours), len(rows))
            return
        costs = {p: sum(a != b for a, b in zip(p, current)) for p in perms}
        best = min(costs.values())
        optima = {p for p in costs if costs[p] == best}
        self.assertEqual(answer["moves"], best)
        self.assertIn(tuple(answer["choice"]), optima)
        self.assertEqual(answer["kind"], "unique" if len(optima) == 1 else "ambiguous")
        if len(optima) > 1:
            self.assertIn(tuple(answer["alternative"]), optima)
            self.assertNotEqual(answer["choice"], answer["alternative"])

    def test_every_three_pin_graph_and_original_order(self):
        for mask in range(1 << 9):
            graph = [[bool(mask & (1 << (3*i + j))) for j in range(3)] for i in range(3)]
            for order in itertools.permutations(range(3)):
                self.compare_to_enumeration(graph, list(order))

    def test_seeded_larger_graphs(self):
        rng = random.Random(117)
        for n in [1, 2, 4, 5, 6]:
            for _ in range(40):
                matrix = [[rng.random() < 0.54 for _ in range(n)] for _ in range(n)]
                self.compare_to_enumeration(matrix, rng.sample(range(n), n))

    def test_upper_bound(self):
        n = 128
        identity = list(range(n))
        answer = minimum_move([[True] * n for _ in range(n)], identity)
        self.assertEqual(answer, {"kind": "unique", "moves": 0, "choice": identity})
        with self.assertRaises(ValueError):
            minimum_move([[True, True], [True, False]], [0, 0])
