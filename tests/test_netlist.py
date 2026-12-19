import unittest
from pathlib import Path

from pinweave.netlist import InputError, Netlist, decode

NETS = Path(__file__).resolve().parents[1] / "examples/netlists"


class TestNetlist(unittest.TestCase):
    def test_real_node_revisions(self):
        a = Netlist.read(NETS / "NodeA.json")
        b = Netlist.read(NETS / "NodeB.json")
        self.assertEqual(a.contacts("J1")["3"]["peers"], ["H1.3"])
        self.assertEqual(b.contacts("J1")["3"]["peers"], ["H1.4"])
        self.assertEqual(b.contacts("J1")["3"]["net"], "UART_TX")
        self.assertEqual(a.pins["H1"], b.pins["H1"])

    def test_fanout_and_capture_format(self):
        host = Netlist.read(NETS / "Host50.json")
        self.assertEqual(host.contacts("J1")["1"]["peers"], ["C1.1", "H1.1", "R1.1", "R2.1"])
        self.assertEqual(Netlist.parse(host.compact()).digest, host.digest)

    def test_order_and_leading_zero_are_not_identity(self):
        comp = {"props": {"Designator": "X1"}, "pinInfoMap": {
            "other": {"number": "A10", "net": "S"},
            "label": {"number": "A2", "net": "S"},
            "01": {"net": ""}, "1": {"net": ""},
        }}
        nl = Netlist.parse({"components": {"gge55": comp}})
        self.assertEqual(list(nl.contacts("X1")), ["1", "01", "A2", "A10"])
        self.assertFalse(nl.contacts("X1")["01"]["peers"])
        self.assertEqual(nl.contacts("X1")["A10"]["shared"], ["A2"])
        self.assertNotIn("shared", nl.contacts("X1")["1"])
        comp["pinInfoMap"]["01"]["number"] = "1"
        with self.assertRaisesRegex(InputError, "无法唯一定位"):
            Netlist.parse({"components": {"gge55": comp}})

    def test_bad_input_is_not_a_pass(self):
        for value in ({}, {"components": {}}, {"components": {"x": {"props": {}}}}):
            with self.assertRaises(InputError):
                Netlist.parse(value)
        with self.assertRaisesRegex(InputError, "找不到位号"):
            Netlist.read(NETS / "Host33.json").contacts("J999")
        for text in ('{"a":1,"a":2}', '{"a":NaN}'):
            with self.assertRaises(InputError):
                decode(text)
