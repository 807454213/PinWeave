"""Cable topology, constrained assignment and baseline comparison."""

from __future__ import annotations

from collections import Counter

from .matching import minimum_move
from .netlist import fingerprint, natural
from .rules import assessed, compare, problem, worst


def audit(case, wires):
    """Evaluate a physical cable, including pins not mentioned by any wire."""
    contacts = {side: case[side]["contacts"] for side in ("a", "b")}
    counts = {side: Counter(w[side] for w in wires) for side in contacts}
    topology = []
    for side, pins in contacts.items():
        for pin in pins:
            if not counts[side][pin]:
                topology.append({**problem("MISSING", f"{side.upper()} 端 {case[side]['ref']}.{pin} 没有接线"),
                                 "side": side, "pin": pin})
    lines = []
    for wire in wires:
        issues = []
        for side, pins in contacts.items():
            pin = wire[side]
            loc = f"{side.upper()} 端 {case[side]['ref']}.{pin}"
            if pin not in pins:
                issues.append(problem("NO_PIN", f"{loc} 在网表中不存在"))
            if counts[side][pin] > 1:
                issues.append(problem("OCCUPIED", f"{loc} 被 {counts[side][pin]} 根线占用"))
        if all(wire[s] in contacts[s] for s in contacts):
            issues += compare(contacts["a"][wire["a"]], contacts["b"][wire["b"]])["issues"]
        lines.append({**wire, **assessed(issues)})
    values = [line["state"] for line in lines]
    counts_by_state = {status: values.count(status) for status in ("PASS", "FAIL", "REVIEW")}
    return {"state": worst(values + [issue["state"] for issue in topology]),
            "counts": counts_by_state, "lines": lines, "unwired": topology}


def regular(result):
    return not result["unwired"] and not any(
        issue["code"] in {"NO_PIN", "OCCUPIED"}
        for line in result["lines"] for issue in line["issues"]
    )


def compatibility(case):
    return {ap: {bp: compare(a, b) for bp, b in case["b"]["contacts"].items()}
            for ap, a in case["a"]["contacts"].items()}


def _candidate(case, slots, choice):
    wires = [{**w, "b": slots[j]} for w, j in zip(case["wires"], choice)]
    after = audit(case, wires)
    if after["state"] != "PASS":
        raise RuntimeError("换线方案未通过独立复核")
    moves = []
    for old, new in zip(case["wires"], wires):
        if old["b"] != new["b"]:
            if old["locked"]:
                raise RuntimeError("候选换线违反端子锁定约束")
            moves.append({"id": old["id"], "a": old["a"], "from": old["b"], "to": new["b"]})
    return {"moves": moves, "recheck": after}


def plan(case, result, pairs):
    if not regular(result):
        return {"kind": "topology", "note": "线束没有一一对应。请先处理漏接、重复占脚或错误针号。"}
    if result["state"] == "PASS":
        return {"kind": "unchanged", "note": "现有连接满足已声明的约束，无需换位。"}
    wires, slots = case["wires"], list(case["b"]["contacts"])
    current = [slots.index(w["b"]) for w in wires]

    def solve(states):
        return minimum_move([
            [pairs[w["a"]][pin]["state"] in states and (not w["locked"] or w["b"] == pin)
             for pin in slots]
            for w in wires
        ], current)

    answer = solve({"PASS"})
    if answer["kind"] == "impossible":
        # A lack of evidence is different from a proven contradiction.
        optimistic = solve({"PASS", "REVIEW"})
        if optimistic["kind"] != "impossible":
            return {"kind": "review", "note": "现有资料不足以验证完整接法。请逐线复核接口声明和同网关系。"}
        ids = [wires[i]["id"] for i in optimistic["rows"]]
        options = [slots[i] for i in optimistic["columns"]]
        if len(ids) == 1:
            wire = wires[optimistic["rows"][0]]
            if wire["locked"]:
                note = f"{wire['id']} 锁定在 B.{wire['b']}，该连接有冲突。移动其他端子不能消除这处冲突。"
            else:
                current_issues = pairs[wire["a"]][wire["b"]]["issues"]
                note = f"{wire['id']} 在 B 端没有兼容的针位。"
                if any(issue["code"] == "VOLTAGE" for issue in current_issues):
                    note += "换位无法改变电压。请核对供电、上拉来源和接收范围。"
                else:
                    note += "请核对两端的信号功能、方向和同网连接。"
        else:
            note = (f"{'、'.join(ids)} 共 {len(ids)} 根线，只能使用 B 端的 "
                    f"{'、'.join(options)} 号针位，可用针位不足。")
        return {"kind": "impossible", "note": note, "wire_ids": ids, "eligible_pins": options}
    candidate = _candidate(case, slots, answer["choice"])
    count = len(candidate["moves"])
    summary = {"kind": answer["kind"], "count": count, "candidate": candidate,
               "note": f"只需移动 B 端 {count} 根线。候选已逐线复验，实际接线前仍须核对针号。"}
    if "alternative" in answer:
        summary["alternative"] = _candidate(case, slots, answer["alternative"])
        summary["note"] = f"最少移动 {count} 根线，存在多个同优方案。列出两例，请核对机械约束。"
    return summary


def diff(old, case, current):
    """Compare physical positions, evidence and wire outcomes independently."""
    changes = []
    for side in ("a", "b"):
        before = old[side]["contacts"]
        now = case[side]["contacts"]
        for pin in sorted(set(before) | set(now), key=natural):
            left, right = before.get(pin), now.get(pin)
            if left == right:
                continue
            if not left or not right:
                reason = "added" if right else "removed"
            elif left["peers"] != right["peers"]:
                reason = "endpoints"
            elif left["rule"] != right["rule"]:
                reason = "contract"
            else:
                reason = "rename"
            changes.append({"side": side, "pin": pin, "reason": reason,
                            "old": left, "new": right})
    baseline = audit(old, old["wires"])
    prev = {line["id"]: line for line in baseline["lines"]}
    next_lines = {line["id"]: line for line in current["lines"]}
    transitions = []
    for wid in sorted(set(prev) | set(next_lines), key=natural):
        was, now = prev.get(wid, {}), next_lines.get(wid, {})
        if was != now:
            transitions.append({"id": wid, "was": was, "now": now})
    sources = {s: {k: old[s][k] for k in ("ref", "source", "digest", "title")} for s in ("a", "b")}
    return {"id": old["id"], "title": old["title"], "state": baseline["state"], "sources": sources,
            "pins": changes, "wires": transitions}


def analyze(project, key):
    case = project.case(key)
    result = audit(case, case["wires"])
    matrix = compatibility(case) if regular(result) else {}
    item = {**case, "result": result, "plan": plan(case, result, matrix)}
    if case["baseline"]:
        item["delta"] = diff(project.case(case["baseline"]), case, result)
    item["fingerprint"] = fingerprint(item)
    # Include the pairwise results for offline what-if trials. These are not
    # final changes and do not update the submitted cable or the original file.
    item["matrix"] = matrix
    return item


def report(project, keys=None):
    items = [analyze(project, name) for name in (keys or project.cases)]
    return {"format": "pinweave-report/1", "title": project.title, "cases": items,
            "state": worst(case["result"]["state"] for case in items)}
