"""Compare two pins using explicit interface contracts, never net-name guesses."""

from __future__ import annotations

import math

from .netlist import InputError, label, obj

ROLES = {
    "supply": "供电", "load": "受电", "ground": "地",
    "out": "输出", "in": "输入", "bus": "双向总线",
}

MATES = {
    "supply": "load", "load": "supply", "ground": "ground",
    "out": "in", "in": "out", "bus": "bus",
}

STATES = {"PASS": 0, "REVIEW": 1, "FAIL": 2}


def worst(states):
    return max(states, key=STATES.get, default="PASS")


def validate_rule(rule, location):
    obj(rule, location, {"role", "signal", "via", "drive", "accept"})
    role = rule.get("role")
    if not isinstance(role, str) or role not in ROLES:
        raise InputError(f"{location} 的 role 须为 {', '.join(ROLES)} 之一")
    if "signal" in rule:
        label(rule["signal"], location + ".signal", 96)
    if "via" in rule:
        via = rule["via"]
        if not isinstance(via, list) or not via:
            raise InputError(f"{location}.via 须为非空的同网端点数组")
        for item in via:
            if "." not in label(item, location + ".via"):
                raise InputError(f"{location}.via 请用位号.针号，例如 H1.3")
    for key, allowed in [("drive", {"supply", "out", "bus"}),
                         ("accept", {"load", "in", "bus"})]:
        if key not in rule:
            continue
        if role not in allowed:
            raise InputError(f"{location} 的 {role} 不适用 {key}")
        bounds = rule[key]
        if (not isinstance(bounds, list) or len(bounds) != 2
                or not all(type(n) in (int, float) and -1e6 <= n <= 1e6
                           and math.isfinite(n) for n in bounds)
                or bounds[0] > bounds[1]):
            raise InputError(f"{location}.{key} 应为 [最小值, 最大值]，单位 V")


def problem(code, text, state="FAIL"):
    return {"code": code, "text": text, "state": state}


def assessed(issues):
    return {"state": worst(x["state"] for x in issues), "issues": issues}


def _evidence(contact, side):
    rule = contact["rule"]
    net = contact["net"]
    if not net:
        return [problem("OPEN_PIN", f"{side} 端针脚未接网络")]
    if not rule:
        return [problem("NO_RULE", f"{side} 端 {net} 尚未声明用途", "REVIEW")]
    issues = []
    if contact.get("shared"):
        # Pairwise matches cannot establish the safety of joined conductors.
        shared = "、".join(contact["shared"])
        issues.append(problem("SHARED_NET", f"{side} 端 {net} 还连接本接口的 {shared} 号针，"
                              "请复核并联关系和驱动来源", "REVIEW"))
    if not rule.get("signal"):
        issues.append(problem("NO_SIGNAL", f"{side} 端 {net} 缺少通道名称", "REVIEW"))
    missing = sorted(set(rule.get("via", [])) - set(contact["peers"]))
    if missing:
        issues.append(problem("ANCHOR", f"{side} 端 {net} 未连至约定的 {'、'.join(missing)}"))
    elif not contact["peers"]:
        issues.append(problem("ISOLATED", f"{side} 端 {net} 无其他同网引脚", "REVIEW"))
    return issues


def _volts(r):
    return f"{r[0]:g}–{r[1]:g} V" if r[0] != r[1] else f"{r[0]:g} V"


def _voltage(drive, accept, path):
    if not drive or not accept:
        return [problem("NO_RANGE", f"{path} 的输出或接收电压范围不完整", "REVIEW")]
    if drive[0] < accept[0] or drive[1] > accept[1]:
        text = f"{path} 提供 {_volts(drive)}，超出允许的 {_volts(accept)}"
        return [problem("VOLTAGE", text)]
    return []


def compare(a, b):
    """The same predicate is used for the original cable and every repair edge."""
    issues = _evidence(a, "A") + _evidence(b, "B")
    x, y = a["rule"], b["rule"]
    if not x or not y:
        return assessed(issues)
    u, v = x["role"], y["role"]
    roles = {u, v}
    if MATES[u] != v:
        if "ground" in roles and roles & {"supply", "load"}:
            issues.append(problem("POWER_GND", "供电回路接到地，请核对两端极性"))
        elif u == v and u in {"supply", "out"}:
            issues.append(problem("DRIVE_CLASH", "两个输出直接相连，存在驱动冲突"))
        elif u == v and u in {"load", "in"}:
            issues.append(problem("NO_DRIVER", "两端均为输入，缺少驱动源"))
        else:
            issues.append(problem("ROLE", f"{ROLES[u]}与{ROLES[v]}的角色不匹配"))
        return assessed(issues)

    if x.get("signal") and y.get("signal") and x["signal"] != y["signal"]:
        issues.append(problem("SIGNAL", f"信号功能不同，{x['signal']} 与 {y['signal']}"))
    if u in {"supply", "out"}:
        issues += _voltage(x.get("drive"), y.get("accept"), "A → B")
    elif v in {"supply", "out"}:
        issues += _voltage(y.get("drive"), x.get("accept"), "B → A")
    elif u == "bus":
        # One external pull-up domain. Two declared sources require review
        # even if both ranges fit. This is not an electrical bus simulation.
        sources = [(side, r["drive"]) for side, r in (("A", x), ("B", y)) if "drive" in r]
        if not sources:
            issues.append(problem("NO_PULLUP", "未声明总线上拉电压来源", "REVIEW"))
        if len(sources) > 1:
            issues.append(problem("MULTI_PULLUP", "两端均声明上拉，请复核电压域及等效阻值", "REVIEW"))
        for side, drive in sources:
            for end, rule in (("A", x), ("B", y)):
                issues += _voltage(drive, rule.get("accept"), f"{side} 端上拉 → {end}")
    return assessed(issues)
