"""Black-box contracts at the command line, JSON, spreadsheet and HTML boundaries."""

import base64
import csv
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "examples"
CONFIG = DATA / "harness.json"


class CommandLine(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def cli(self, *args, code=0):
        p = subprocess.run([sys.executable, "-X", "utf8", "-m", "pinweave", *map(str, args)],
                           cwd=ROOT, capture_output=True, encoding="utf-8", timeout=20, check=False)
        self.assertEqual(p.returncode, code, p.stderr or p.stdout[:500])
        self.assertNotIn("Traceback", p.stderr)
        return p.stderr if code == 2 else p.stdout

    def copy_inputs(self):
        for name in ("Host33", "NodeA"):
            path = name + ".json"
            (self.root / path).write_bytes((DATA / "netlists" / path).read_bytes())

    def init(self, name="新线束.json"):
        self.copy_inputs()
        dest = self.root / name
        message = self.cli("init", self.root / "Host33.json", self.root / "NodeA.json",
                           "--left-ref", "J1", "--right-ref", "J1", "-o", dest)
        self.assertIn("同号接线草案", message)
        return dest

    def test_machine_output_and_exit_codes(self):
        for names, code, state in [
                (["straight", "repaired"], 0, "PASS"),
                (["unknown", "straight"], 3, "REVIEW"),
                (["revision", "unknown"], 1, "FAIL")]:
            flags = [f for n in names for f in ("-c", n)]
            packet = json.loads(self.cli("check", CONFIG, *flags, "--json", code=code))
            self.assertEqual(state, packet["state"])
            self.assertEqual([c["id"] for c in packet["cases"]], names)
        self.assertIn("找不到案例", self.cli("check", CONFIG, "-c", "typo", code=2))
        self.assertIn("重复", self.cli("check", CONFIG, "-c", "power", "-c", "power", code=2))

    def test_human_output_and_inspect(self):
        output = self.cli("check", CONFIG, "-c", "revision", code=1)
        self.assertIn("W03 B.3 → B.4", output)
        self.assertIn("复验 PASS", output)
        path = DATA / "netlists" / "NodeB.json"
        text = self.cli("inspect", path, "--ref", "J1")
        self.assertRegex(text, r"J1\.3 +UART_TX +H1\.4")
        self.assertIn("找不到位号", self.cli("inspect", path, "--ref", "J99", code=2))
        self.assertIn("同时指定", self.cli("capture", "absent.eprj3", "-s", "test", code=2))

    def test_demo_packet_and_csv(self):
        out = self.root / "演示"
        self.cli("demo", "-o", out)
        packet = json.loads((out / "report.json").read_bytes())
        self.assertEqual(len(packet["cases"]), 9)
        self.assertEqual(packet["cases"][0]["id"], "revision")
        page = (out / "index.html").read_text(encoding="utf-8")
        payload = re.search(r'<script id="payload" type="application/json">(.+?)</script>', page)
        self.assertEqual(json.loads(payload[1]), packet)
        script = re.search(r"<script>(.*?)</script>", page, re.DOTALL)[1]
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn("script-src 'sha256-" + digest + "'", page)
        self.assertNotIn("{{", page)
        self.assertIn((ROOT / "LICENSE").read_text("utf-8").strip(), page)
        self.assertNotIn(str(ROOT), page)
        with (out / "wiring.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        changes = [r["B 端"] for r in rows if r["案例"] == "revision" and r["线号"] == "W03"]
        self.assertEqual(changes, ["J1.3", "J1.4"])
        self.assertEqual(sum(r["问题代码"] == "MISSING" for r in rows), 3)

    def test_empty_contract_never_passes_and_input_is_protected(self):
        cfg = self.init("report.json")
        original = cfg.read_bytes()
        draft = json.loads(self.cli("check", cfg, "--json", code=3))["cases"][0]
        self.assertEqual(draft["result"]["counts"]["REVIEW"], 6)
        self.assertNotIn("candidate", draft["plan"])
        self.assertIn("输入文件", self.cli("check", cfg, "-o", self.root, code=2))
        self.assertEqual(cfg.read_bytes(), original)
        self.assertFalse((self.root / "index.html").exists())
        self.assertIn("已存在", self.cli("init", self.root / "Host33.json", self.root / "NodeA.json",
                                      "--left-ref", "J1", "--right-ref", "J1", "-o", cfg, code=2))
        self.assertEqual(cfg.read_bytes(), original)

    def test_user_values_are_not_markup_or_formulas(self):
        cfg = self.init()
        data = json.loads(cfg.read_bytes())
        data["title"] = "</script><script>alert(42)</script>"
        data["cables"]["draft"][0]["id"] = "=1+2"
        cfg.write_text(json.dumps(data), encoding="utf-8")
        self.cli("check", cfg, "-o", self.root, code=3)
        html = (self.root / "index.html").read_text(encoding="utf-8")
        self.assertNotIn(data["title"], html)
        with (self.root / "wiring.csv").open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(next(csv.DictReader(stream))["线号"], "'=1+2")
        self.assertEqual(json.loads((self.root / "report.json").read_bytes())["title"], data["title"])


if __name__ == "__main__":
    unittest.main()
