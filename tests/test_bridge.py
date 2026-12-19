import json
import unittest
from pathlib import Path
from unittest.mock import patch

from pinweave.bridge import capture, _check_export
from pinweave.netlist import InputError

EX = Path(__file__).resolve().parents[1] / "examples"
INDEX = EX / "eda/PinWeave-Node/PinWeave-Node.eprj3"


class TestBridge(unittest.TestCase):
    def test_unstable_netlist_stops_capture(self):
        first = (EX / "netlists/NodeA.json").read_text("utf-8")
        second = (EX / "netlists/NodeB.json").read_text("utf-8")
        bundle = {"state": "ready", "results": [
            {"name": "A", "first": first, "second": second}]}
        with self.assertRaisesRegex(InputError, "两次读数不同"):
            _check_export(bundle, ["A"])
        bundle["results"][0]["second"] = first
        with self.assertRaisesRegex(InputError, "不一致"):
            _check_export(bundle, ["B"])
        self.assertEqual(_check_export(bundle, ["A"])["netlists"]["A"].pins["J1"]["3"], "UART_RX")

    def test_on_error_close_only_new_session(self):
        seen = []

        def cli(exe, *args, **kwargs):
            seen.append(args)
            if args[0] == "doctor":
                return {"connected": True, "versionMatch": True}
            if args[0] == "mode":
                return {"mode": "OFFLINE"}
            if args[0] == "open":
                temp_index = Path(args[2])
                self.assertNotEqual(INDEX, temp_index)
                self.assertEqual(INDEX.read_bytes(), temp_index.read_bytes())
                self.assertTrue((temp_index.parent / "sch/NodeB/P1.esch2").exists())
                return {"sessionId": 77}
            if args[0] == "invoke":
                self.assertEqual(json.loads(args[args.index("--args") + 1]), {"names": ["A"]})
                raise InputError("读取失败")
            return {"status": "closed"}

        with patch("pinweave.bridge._run", side_effect=cli):
            with self.assertRaisesRegex(InputError, "读取失败"):
                capture(INDEX, ["A"], "fake")
        self.assertEqual(seen[-1], ("session", "close", "--session", "77", "--destroy", "true"))
        self.assertFalse(Path(seen[2][2]).exists())

    def test_no_mode_switch_or_wrong_client(self):
        for responses in (
            [{"connected": False}],
            [{"connected": True, "versionMatch": False}],
            [{"connected": True, "versionMatch": True}, {"mode": "ONLINE"}],
        ):
            with patch("pinweave.bridge._run", side_effect=responses) as cli:
                with self.assertRaises(InputError):
                    capture(INDEX, ["A"], "fake")
                self.assertEqual(cli.call_count, len(responses))
