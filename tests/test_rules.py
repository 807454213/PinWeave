import unittest

from pinweave.netlist import InputError
from pinweave.rules import compare, validate_rule


def contact(role, **params):
    return {"net": "n", "peers": ["H.2"], "rule": {"role": role, "signal": "x", **params}}


class TestRules(unittest.TestCase):
    def test_intervals_contained_not_just_overlapping(self):
        source = contact("supply", drive=[3.0, 3.6])
        sink = contact("load", accept=[3, 3.6])
        self.assertEqual(compare(sink, source)["state"], "PASS")
        sink["rule"]["accept"][1] = 3.5
        self.assertEqual(compare(source, sink)["issues"][0]["code"], "VOLTAGE")
        self.assertEqual(compare(sink, source)["state"], "FAIL")

    def test_role_and_signal(self):
        cases = [
            ("ground", "supply", "POWER_GND"), ("in", "in", "NO_DRIVER"),
            ("out", "out", "DRIVE_CLASH"), ("out", "load", "ROLE"),
            ("bus", "bus", "NO_PULLUP"), ("in", "out", "NO_RANGE"),
        ]
        for a, b, code in cases:
            with self.subTest(code=code):
                self.assertEqual(compare(contact(a), contact(b))["issues"][0]["code"], code)
        a = contact("bus", signal="scl", drive=[3.3, 3.3], accept=[3, 4])
        b = contact("bus", signal="sda", accept=[3, 4])
        self.assertEqual(compare(a, b)["issues"][0]["code"], "SIGNAL")
        b["rule"]["signal"] = "scl"
        self.assertEqual(compare(a, b)["state"], "PASS")
        b["rule"]["drive"] = [3, 3]
        self.assertEqual(compare(a, b)["state"], "REVIEW")
        b["rule"]["drive"] = [5, 5]
        self.assertEqual(compare(a, b)["state"], "FAIL")

    def test_negative_evidence(self):
        ground = contact("ground")
        for change, code in [
            ({"net": ""}, "OPEN_PIN"), ({"peers": []}, "ISOLATED"),
            ({"rule": {}}, "NO_RULE"),
            ({"rule": {"role": "ground", "signal": "x", "via": ["C1.1"]}}, "ANCHOR"),
        ]:
            self.assertEqual(compare({**ground, **change}, ground)["issues"][0]["code"], code)

    def test_reject_bad_rule(self):
        for r in ({"role": "ground", "drive": [1, 2]},
                  {"role": "out", "drive": [True, 1]},
                  {"role": "in", "accept": [4, 3]},
                  {"role": "bus", "drive": [2, float("inf")]},
                  {"role": "xyz"}, {"role": "in", "accepet": [1, 2]}):
            with self.assertRaises(InputError):
                validate_rule(r, "test")
