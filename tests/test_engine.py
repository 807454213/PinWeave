import unittest
from pathlib import Path

from pinweave.engine import analyze, report
from pinweave.netlist import InputError, load
from pinweave.project import Project

FILE = Path(__file__).resolve().parents[1] / "examples/harness.json"


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.data = load(FILE)
        self.project = Project(FILE, self.data)

    def run_case(self, name):
        return analyze(self.project, name)

    def test_nine_cases(self):
        expected = {
            "straight": ("PASS", "unchanged"), "revision": ("FAIL", "unique"),
            "power": ("FAIL", "unique"), "voltage": ("FAIL", "impossible"),
            "repaired": ("PASS", "unchanged"), "missing": ("FAIL", "topology"),
            "duplicate": ("FAIL", "topology"), "unknown": ("REVIEW", "review"),
            "locked": ("FAIL", "impossible"),
        }
        actual = report(self.project)
        self.assertEqual(actual["state"], "FAIL")
        self.assertEqual({c["id"]: (c["result"]["state"], c["plan"]["kind"])
                          for c in actual["cases"]}, expected)

    def test_trace_and_independent_recheck(self):
        rev = self.run_case("revision")
        self.assertEqual([d["pin"] for d in rev["delta"]["pins"]], ["3", "4"])
        self.assertEqual([d["id"] for d in rev["delta"]["wires"]], ["W03", "W04"])
        self.assertEqual(rev["result"]["lines"][2]["issues"][0]["code"], "DRIVE_CLASH")
        self.assertEqual(rev["result"]["lines"][3]["issues"][0]["code"], "NO_DRIVER")
        candidate = rev["plan"]["candidate"]
        self.assertEqual([(m["from"], m["to"]) for m in candidate["moves"]],
                         [("3", "4"), ("4", "3")])
        self.assertEqual(candidate["recheck"], self.run_case("repaired")["result"])
        self.assertEqual(rev["wires"][2]["b"], "3")

    def test_unfixable_and_locked(self):
        high = self.run_case("voltage")
        fails = [x for x in high["result"]["lines"] if x["state"] == "FAIL"]
        self.assertEqual([i["id"] for i in fails], ["W01", "W05", "W06"])
        self.assertTrue(all(i["issues"][0]["code"] == "VOLTAGE" for i in fails))
        self.assertEqual(high["plan"]["eligible_pins"], [])
        self.assertNotIn("candidate", high["plan"])
        self.assertIn("电压", high["plan"]["note"])
        locked = self.run_case("locked")["plan"]
        self.assertEqual(locked["wire_ids"], ["W03"])
        self.assertIn("锁定在 B.3", locked["note"])

    def test_power_polarity(self):
        bad = self.run_case("power")
        self.assertEqual([w["issues"][0]["code"] for w in bad["result"]["lines"][:2]],
                         ["POWER_GND", "POWER_GND"])
        self.assertEqual(bad["plan"]["candidate"]["recheck"]["state"], "PASS")

    def test_shared_pins_need_manual_net_review(self):
        case = self.project.port("NodeA")
        case["contacts"]["3"]["shared"] = ["7"]
        result = self.run_case("straight")
        self.assertEqual(result["result"]["state"], "REVIEW")
        self.assertEqual(result["result"]["lines"][2]["issues"][0]["code"], "SHARED_NET")
        self.assertNotIn("candidate", result["plan"])

    def test_open_duplicate_wrong_number_and_empty_cable(self):
        self.assertEqual(len(self.run_case("missing")["result"]["unwired"]), 2)
        dup = self.run_case("duplicate")["result"]
        self.assertEqual(len(dup["unwired"]), 1)
        self.assertEqual(dup["lines"][4]["issues"][0]["code"], "OCCUPIED")
        self.data["cables"]["direct"][0]["b"] = "OOPS"
        bad = self.run_case("straight")
        self.assertEqual(bad["result"]["lines"][0]["issues"][0]["code"], "NO_PIN")
        self.assertFalse(bad["matrix"])
        self.data["cables"]["direct"].clear()
        self.assertEqual(self.run_case("straight")["result"]["state"], "FAIL")

    def test_refuse_undeclared_and_unexpected_peer(self):
        x = self.run_case("unknown")
        self.assertEqual(x["result"]["lines"][4]["issues"][0]["code"], "NO_RULE")
        self.assertNotIn("candidate", x["plan"])
        self.data["contracts"]["node"]["VIN"]["via"].append("X3.1")
        self.assertEqual(self.run_case("straight")["result"]["lines"][0]["issues"][0]["code"], "ANCHOR")

    def test_reject_typos_repeated_id_and_path_escape(self):
        self.data["ports"]["NodeA"]["netlist"] = "../private.json"
        with self.assertRaisesRegex(InputError, "相对路径"):
            self.run_case("straight")
        self.data["cables"]["direct"][0]["id"] = "W02"
        with self.assertRaisesRegex(InputError, "重复"):
            self.run_case("straight")
        self.data["cables"]["direct"][0]["lokced"] = False
        with self.assertRaisesRegex(InputError, "未知字段"):
            self.run_case("straight")

    def test_moving_contract_invalidates_proof(self):
        one = self.run_case("revision")
        self.data["contracts"]["head33"]["BUS_3V3"]["drive"] = [2.9, 3.4]
        two = self.run_case("revision")
        self.assertNotEqual(one["fingerprint"], two["fingerprint"])
        self.assertEqual(two["plan"]["kind"], "impossible")

    def test_alternative_optima_presented_separately(self):
        # Deliberately group both bus pins into a common role, then move
        # both into the UART positions. Neither optimal repair is privileged.
        for contract in self.data["contracts"].values():
            for rule in contract.values():
                if rule["role"] == "bus":
                    rule["signal"] = "shared"
        for w, pin in zip(self.data["cables"]["direct"], "125634"):
            w["b"] = pin
        plan = self.run_case("straight")["plan"]
        self.assertEqual(plan["kind"], "ambiguous")
        self.assertEqual(plan["count"], 4)
        self.assertNotEqual(plan["candidate"]["moves"], plan["alternative"]["moves"])
        for key in ("candidate", "alternative"):
            self.assertEqual(plan[key]["recheck"]["state"], "PASS")
