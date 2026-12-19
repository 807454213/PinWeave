"""Reproduce the acceptance table using the user-facing CLI in a fresh directory."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "examples/harness.json"
EXPECTED = {
    # status, correction policy, exact affected wires and codes, unconnected pins
    "straight": ("PASS", "unchanged", {}, []),
    "revision": ("FAIL", "unique", {"W03": ["DRIVE_CLASH"], "W04": ["NO_DRIVER"]}, []),
    "power": ("FAIL", "unique", {"W01": ["POWER_GND"], "W02": ["POWER_GND"]}, []),
    "voltage": ("FAIL", "impossible", {w: ["VOLTAGE"] for w in ("W01", "W05", "W06")}, []),
    "repaired": ("PASS", "unchanged", {}, []),
    "missing": ("FAIL", "topology", {}, ["A.6", "B.6"]),
    "duplicate": ("FAIL", "topology", {"W05": ["OCCUPIED"], "W06": ["OCCUPIED", "SIGNAL"]}, ["B.6"]),
    "unknown": ("REVIEW", "review", {"W05": ["NO_RULE"]}, []),
    "locked": ("FAIL", "impossible", {"W03": ["DRIVE_CLASH"], "W04": ["NO_DRIVER"]}, []),
}
MOVES = {
    "revision": {"W03": "3>4", "W04": "4>3"},
    "power": {"W01": "2>1", "W02": "1>2"},
}
EXIT = {"PASS": 0, "FAIL": 1, "REVIEW": 3}


def require(valid, why):
    if not valid:
        raise ValueError(why)


def command(args, expected):
    proc = subprocess.run([sys.executable, "-X", "utf8", "-m", "pinweave", *args],
                          cwd=ROOT, capture_output=True, encoding="utf-8", check=False, timeout=600)
    require(proc.returncode == expected,
            f"预期退出码 {expected}，得到 {proc.returncode}。{proc.stderr or proc.stdout[:250]}")
    return proc.stderr if expected == 2 else proc.stdout


def signature(case):
    result, plan = case["result"], case["plan"]
    faults = {line["id"]: [i["code"] for i in line["issues"]] for line in result["lines"]
              if line["issues"]}
    gaps = [i["side"].upper() + "." + i["pin"] for i in result["unwired"]]
    return result["state"], plan["kind"], faults, gaps


def without_paths(value):
    # Only the source label and the fingerprint derived from it may differ.
    if isinstance(value, dict):
        return {k: without_paths(v) for k, v in value.items() if k not in ("source", "fingerprint")}
    if isinstance(value, list):
        return [without_paths(v) for v in value]
    return value


def acceptance(live=False, eda=None):
    rows, reference = [], {}
    result = {"command": "python tools/acceptance.py" + (" --live" if live else ""), "cases": rows}
    with tempfile.TemporaryDirectory(prefix="pinweave-accept-") as temp:
        for key, expected in EXPECTED.items():
            code = EXIT[expected[0]]
            out = Path(temp) / key
            raw = command(["check", CONFIG, "-c", key, "--json", "-o", str(out)], code)
            packet = json.loads(raw)
            require(packet == json.loads((out / "report.json").read_bytes()), f"{key} JSON 不一致")
            require(all((out / f).stat().st_size for f in ("index.html", "wiring.csv")), f"{key} 报告不完整")
            case, = packet["cases"]
            reference[key] = case
            actual = signature(case)
            require(case["id"] == key and actual == expected, f"{key} 实测 {actual} 与预期 {expected} 不符")
            plan = case["plan"]
            moves = {}
            if key in MOVES:
                candidate = plan["candidate"]
                moves = {m["id"]: f"{m['from']}>{m['to']}" for m in candidate["moves"]}
                require(moves == MOVES[key] and candidate["recheck"]["state"] == "PASS",
                        f"{key} 换位清单或复验结果不符")
            else:
                require("candidate" not in plan, f"{key} 不应提供候选接线")
            rows.append({"id": key, "expected": expected[0], "observed": actual[0], "exit": code,
                         "plan": actual[1], "issues": actual[2], "unwired": actual[3], "moves": moves,
                         "recheck": plan["candidate"]["recheck"]["state"] if moves else None,
                         "fingerprint": case["fingerprint"]})
            print(f"OK   {key:<10}  {actual[0]:<6}  exit={code}  {actual[1]}", flush=True)
        rev = reference["revision"]
        changed = [d["side"].upper() + "." + d["pin"] for d in rev["delta"]["pins"]]
        require(changed == ["B.3", "B.4"], "改版针位对照不符")
        require(rev["plan"]["candidate"]["recheck"] == reference["repaired"]["result"],
                "候选与独立换位线束的结果不一致")
        result["revision_changed_pins"] = changed
        result["independent_recheck"] = "PASS"
        error = command(["inspect", "examples/netlists/NodeB.json", "--ref", "J99"], 2)
        require("找不到位号 J99" in error, "位号不存在时缺少定位信息")
        result["unknown_designator"] = {"name": "J99", "exit": 2, "stderr": error.strip()}
        print("OK   J99 缺失位号   ERROR   exit=2", flush=True)
        if live:
            args = ["check", CONFIG, "--json", "--live"]
            if eda:
                args += ["--eda", eda]
            real = json.loads(command(args, 1))
            observed = {c["id"]: c for c in real["cases"]}
            require(without_paths(observed) == without_paths(reference), "实时工程和归档网表结果不同")
            sources = {c[s]["source"]: c[s]["digest"] for c in real["cases"] for s in ("a", "b")}
            require(len(sources) == 4, "没有得到四张原理图的实时结果")
            result["live"] = {"matched": len(observed), "connectivity_sha256": sources}
            print(f"OK   实时与离线一致   {len(observed)}/{len(reference)} · {len(sources)} 张原理图")
        print(f"PASS   {len(rows)}/{len(EXPECTED)} 个案例符合预期，换位复验与独立接线一致")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="同时检查嘉立创 EDA 工程")
    parser.add_argument("--eda", help="客户端可执行文件")
    parser.add_argument("--log", type=Path, help="保存到新建的 JSON 记录中")
    options = parser.parse_args()
    if options.eda and not options.live:
        parser.error("--eda 需要 --live")
    try:
        record = acceptance(options.live, options.eda)
        if options.log:
            with options.log.open("x", encoding="utf-8", newline="\n") as f:
                json.dump(record, f, ensure_ascii=False, indent=2)
                f.write("\n")
    except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"未达到验收条件，{exc}")
