"""Round-trip the bundled projects and compare every (ref, pin, net)."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pinweave.bridge import capture
from pinweave.netlist import InputError, Netlist

EXAMPLES = ROOT / "examples"
PROJECTS = {"PinWeave-Host-A": ["Host33", "Host50"],
            "PinWeave-Node": ["NodeA", "NodeB"]}


def tree():
    return {p: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (EXAMPLES / "eda").rglob("*") if p.is_file()}


def verify(executable=None):
    before = tree()
    results = []
    for project, variants in PROJECTS.items():
        path = EXAMPLES / "eda" / project / (project + ".eprj3")
        print(f"读取 {path.name} 的隔离副本…", flush=True)
        live = capture(path, variants, executable)
        for name in variants:
            got = live["netlists"][name]
            want = Netlist.read(EXAMPLES / "netlists" / (name + ".json"))
            if got.pins != want.pins or got.parts != want.parts:
                raise InputError(name + " 实时网表与归档网表不一致")
            count = sum(map(len, got.pins.values()))
            print(f"  PASS  {name:<8}  {count} 脚  {got.digest[:16]}", flush=True)
            results.append({"schematic": name, "version": live["version"],
                            "pin_count": count, "connectivity_sha256": got.digest})
    if tree() != before:
        raise InputError("原工程文件在检查期间发生了变化")
    print(f"PASS  共 {sum(r['pin_count'] for r in results)} 脚，源文件与运行前一致")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eda")
    parser.add_argument("--log", type=Path)
    args = parser.parse_args()
    try:
        rows = verify(args.eda)
        if args.log:
            args.log.parent.mkdir(exist_ok=True, parents=True)
            args.log.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    except (InputError, OSError) as exc:
        sys.exit(f"ERROR  {exc}")
