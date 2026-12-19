"""Command line for PinWeave. All ordinary checks run offline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .bridge import capture
from .engine import report
from .netlist import InputError, Netlist, natural
from .output import dump, save, write_packet
from .project import Project

EXIT_CODES = {"PASS": 0, "FAIL": 1, "REVIEW": 3}


def arguments():
    parser = argparse.ArgumentParser(prog="pinweave", description="线序镜 · 嘉立创 EDA 双板线束检查")
    parser.add_argument("--version", action="version", version="PinWeave " + __version__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="检查线束，导出报告")
    check.add_argument("file", type=Path, help="JSON 工程配置")
    check.add_argument("--case", "-c", action="append", help="可多次指定，默认按配置检查全部案例")
    check.add_argument("--out", "-o", type=Path, help="写入 index.html、wiring.csv 和 report.json")
    check.add_argument("--json", action="store_true", help="将机器可读结果输出到标准输出")
    check.add_argument("--live", action="store_true", help="从两端保存的 EDA 工程副本实时取数，含对照案例")
    check.add_argument("--eda", help="与 --live 配合使用，指定 EDA 客户端可执行文件")
    inspect = commands.add_parser("inspect", help="列出网表中的位号，或追溯指定连接器的网络")
    inspect.add_argument("netlist", type=Path)
    inspect.add_argument("--ref", help="连接器位号，如 J1")
    live = commands.add_parser("capture", help="通过嘉立创 EDA 桌面客户端读取工程副本")
    live.add_argument("project", type=Path, help=".eprj3 索引文件")
    live.add_argument("--schematic", "-s", help="指定原理图名称，省略可列出名称")
    live.add_argument("--eda", help="EDA 客户端可执行文件路径")
    live.add_argument("--out", "-o", type=Path, help="另存为新的精简网表 JSON 文件")
    init = commands.add_parser("init", help="从两份网表创建待填写的接口约定")
    init.add_argument("left", type=Path)
    init.add_argument("right", type=Path)
    init.add_argument("--left-ref", required=True)
    init.add_argument("--right-ref", required=True)
    init.add_argument("--out", "-o", required=True, type=Path, help="新的配置文件，放在网表共同目录下")
    demo = commands.add_parser("demo", help="在仓库中运行九个案例，报告以改版案例开头")
    demo.add_argument("--out", "-o", default=Path("out"), type=Path)
    return parser


def starter(args):
    root = args.out.parent.resolve()
    ports, contracts, pins = {}, {}, {}
    for key, path, ref in [("A", args.left, args.left_ref), ("B", args.right, args.right_ref)]:
        if not path.resolve().is_relative_to(root):
            raise InputError("配置文件应位于两份网表的共同上级目录中")
        nl = Netlist.read(path)
        pins[key] = nl.contacts(ref)
        ports[key] = {"netlist": path.resolve().relative_to(root).as_posix(),
                      "ref": ref, "contract": key, "title": path.stem}
        # An empty declaration is important. Inserting default roles or
        # inferring them from a name could falsely certify an unknown board.
        contracts[key] = {}
        print(f"{key} 端 {ref}")
        print_contacts(nl, ref)
    shared = [p for p in pins["A"] if p in pins["B"]]
    wires = [{"id": f"W{i:02}", "a": p, "b": p} for i, p in enumerate(shared, 1)]
    return {"version": 1, "title": "新线束", "contracts": contracts, "ports": ports,
            "cables": {"draft": wires},
            "cases": {"draft": {"title": "同号接线草案", "a": "A", "b": "B", "cable": "draft"}}}


def print_contacts(nl, ref):
    for p in nl.contacts(ref).values():
        print(f"  {ref}.{p['pin']:<6}  {p['net'] or '未连接':<18}  {'  '.join(p['peers']) or '—'}")


def show(packet):
    for case in packet["cases"]:
        result = case["result"]
        counts = result["counts"]
        print(f"{result['state']:<6}  {case['id']:<11} {case['title']}   "
              f"通过 {counts['PASS']}   冲突 {counts['FAIL']}   待核 {counts['REVIEW']}   "
              f"空位 {len(result['unwired'])}")
        for line in result["lines"]:
            for issue in line["issues"]:
                print(f"  {line['id']}  {case['a']['ref']}.{line['a']} → "
                      f"{case['b']['ref']}.{line['b']}   {issue['code']}  {issue['text']}")
        for issue in result["unwired"]:
            print(f"  {issue['code']}  {issue['text']}")
        if "delta" in case:
            delta = case["delta"]
            print(f"  对照 {delta['id']}   {len(delta['pins'])} 个针位变化   "
                  f"{len(delta['wires'])} 根线有变化")
            for pin in delta["pins"]:
                old = (pin["old"] or {}).get("net", "—")
                new = (pin["new"] or {}).get("net", "—")
                note = {"added": "新增针位", "removed": "移除针位", "rename": "网络改名",
                        "contract": "约定变化", "endpoints": "同网端点变化"}[pin["reason"]]
                print(f"    {pin['side'].upper()}.{pin['pin']}  {old} → {new}  {note}")
        plan = case["plan"]
        print("  " + plan["note"])
        for key in ("candidate", "alternative"):
            if key in plan:
                trial = plan[key]
                changes = "  ".join(f"{m['id']} B.{m['from']} → B.{m['to']}" for m in trial["moves"])
                print(f"  {changes}   复验 {trial['recheck']['state']}")


def run(args):
    if args.command == "inspect":
        nl = Netlist.read(args.netlist)
        if args.ref:
            print_contacts(nl, args.ref)
        else:
            for ref in sorted(nl.pins, key=natural):
                print(f"{ref:<14}  {len(nl.pins[ref]):>4} 脚  {nl.parts[ref]}")
        return 0
    if args.command == "capture":
        if bool(args.schematic) != bool(args.out):
            raise InputError("导出时请同时指定 --schematic 和 --out，或都省略以列出原理图")
        if args.out and args.out.suffix.lower() != ".json":
            raise InputError("请使用新的 .json 文件作为输出")
        names = [args.schematic] if args.schematic else []
        out = capture(args.project, names, args.eda)
        print("EDA", out["version"], " · ".join(out["available"]))
        if args.out:
            nl = out["netlists"][args.schematic]
            save(args.out, dump(nl.compact()))
            print(f"已导出 {len(nl.pins)} 个元件 · {nl.digest[:16]} · {args.out}")
        return 0
    if args.command == "init":
        if args.out.suffix.lower() != ".json":
            raise InputError("请指定 .json 配置文件")
        spec = starter(args)
        Project(args.out, spec).case("draft")
        save(args.out, dump(spec))
        print("已生成同号接线草案。请按实物修改 cables，并依据接口资料填写 contracts。")
        return 0
    demo = args.command == "demo"
    if demo:
        path = Path(__file__).resolve().parents[1] / "examples" / "harness.json"
        if not path.exists():
            raise InputError("demo 需要配套样例，请从项目完整源码目录运行")
    else:
        path = args.file
    project = Project(path)
    if demo:
        keys = ["revision", *(k for k in project.cases if k != "revision")]
    else:
        keys = args.case
        if keys and len(keys) != len(set(keys)):
            raise InputError("请勿重复指定同一案例")
        if args.eda and not args.live:
            raise InputError("--eda 需要同时指定 --live")
        if args.live:
            project.use_live(keys, args.eda)
    packet = report(project, keys)
    if args.out:
        write_packet(packet, args.out, project.input_paths())
    if not demo and args.json:
        print(dump(packet), end="")
    else:
        if not demo and args.live:
            for source in dict.fromkeys(case[side]["source"] for case in packet["cases"] for side in ("a", "b")):
                print("实时采集  " + source)
        show(packet)
        if args.out:
            print(f"\n离线报告  {args.out / 'index.html'}")
    if demo:
        print("演示包含预设故障输入，退出码仅表示报告生成成功。检查任务请用 check。")
        return 0
    return EXIT_CODES[packet["state"]]


def main(argv=None):
    args = arguments().parse_args(argv)
    for target in (sys.stdout, sys.stderr):
        if hasattr(target, "reconfigure"):
            target.reconfigure(encoding="utf-8", errors="replace")
    try:
        return run(args)
    except FileExistsError as exc:
        print(f"ERROR  输出已存在，请指定新文件。{exc.filename}", file=sys.stderr)
    except (InputError, OSError, UnicodeError) as exc:
        print(f"ERROR  {exc}", file=sys.stderr)
    return 2
