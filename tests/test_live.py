"""The --live path must never silently reuse an archived netlist."""

import unittest
from pathlib import Path
from unittest.mock import patch

from pinweave.engine import report
from pinweave.netlist import InputError, Netlist, load
from pinweave.project import Project

EX = Path(__file__).resolve().parents[1] / "examples"
FILE = EX / "harness.json"


class TestLive(unittest.TestCase):
    def setUp(self):
        self.data = load(FILE)
        self.project = Project(FILE, self.data)
        self.seen = []

    def grab(self, index, names, executable):
        self.seen.append((index.name, list(names)))
        self.assertEqual(executable, "test-bin")
        return {"version": "test", "netlists": {
            key: Netlist.read(EX / f"netlists/{key}.json") for key in names}}

    def test_grouped_by_project_including_baseline(self):
        with patch("pinweave.project.capture", side_effect=self.grab):
            self.project.use_live(["revision"], "test-bin")
        self.assertEqual(len(self.seen), 2)
        self.assertCountEqual(dict(self.seen)["PinWeave-Node.eprj3"], ["NodeA", "NodeB"])
        self.assertEqual(dict(self.seen)["PinWeave-Host-A.eprj3"], ["Host33"])
        cases = report(self.project, ["revision"])["cases"]
        self.assertEqual(cases[0]["result"]["state"], "FAIL")
        self.assertIn("NodeB", cases[0]["b"]["source"])
        self.assertEqual(cases[0]["delta"]["state"], "PASS")
        with self.assertRaisesRegex(InputError, "未采集"):
            self.project.port("Host50")

    def test_live_takes_precedence_and_uses_every_schematic_once(self):
        offline = report(self.project, ["revision"])
        self.assertEqual(offline["state"], "FAIL")
        self.data["ports"]["NodeB"]["eda"]["schematic"] = "NodeA"
        with patch("pinweave.project.capture", side_effect=self.grab):
            self.project.use_live(None, "test-bin")
        self.assertEqual(report(self.project, ["revision"])["state"], "PASS")
        self.assertEqual(dict(self.seen)["PinWeave-Node.eprj3"], ["NodeA"])

    def test_missing_source_or_traversal_stops_before_capture(self):
        with patch("pinweave.project.capture") as grab:
            port = self.data["ports"]["NodeB"]
            port["eda"]["project"] = "../unrelated.eprj3"
            with self.assertRaisesRegex(InputError, "相对路径"):
                self.project.use_live(["revision"])
            del port["eda"]
            with self.assertRaisesRegex(InputError, "eda"):
                self.project.use_live(["revision"])
            grab.assert_not_called()

    def test_no_automatic_capture_on_offline_path(self):
        with patch("pinweave.project.capture") as grab:
            del self.data["ports"]["NodeB"]["netlist"]
            with self.assertRaisesRegex(InputError, "netlist"):
                report(self.project, ["revision"])
            grab.assert_not_called()

    def test_protect_even_an_unselected_netlist(self):
        self.data["ports"]["NodeB"]["netlist"] = "other/report.json"
        report(self.project, ["straight"])
        self.assertIn(EX / "other/report.json", self.project.input_paths())
