"""Read the connectivity in a JLCEDA 2.0 JSON export.

The stable keys here are (designator, pin number).  Dictionary order, gge IDs,
the component's own pin label and the visual order are not pin numbers.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class InputError(ValueError):
    """Input is not usable. No pass/fail decision can be made."""


def _unique(items):
    answer = {}
    for key, val in items:
        if key in answer:
            raise InputError(f"JSON 对象含重复字段 {key!r}，请消除歧义")
        answer[key] = val
    return answer


def _constant(value):
    raise InputError(f"JSON 不允许使用 {value}")


def decode(text: str | bytes, source="JSON"):
    try:
        return json.loads(text, object_pairs_hook=_unique, parse_constant=_constant)
    except (ValueError, RecursionError) as exc:
        raise InputError(f"{source} 无法解析。{exc}") from exc


def load(path: Path):
    if path.stat().st_size > 64 * 1024 * 1024:
        raise InputError(f"{path.name} 超过 64 MiB，请按原理图拆分")
    return decode(path.read_bytes(), path.name)


def obj(value: Any, where: str, allowed=None) -> dict:
    if not isinstance(value, dict):
        raise InputError(f"{where} 应为 JSON 对象")
    if allowed is not None:
        extra = sorted(set(value) - set(allowed))
        if extra:
            raise InputError(f"{where} 有未知字段 {', '.join(extra)}")
    return value


def label(value: Any, where: str, limit=200) -> str:
    if (not isinstance(value, str) or not value or value != value.strip()
            or len(value) > limit or not value.isprintable()):
        raise InputError(f"{where} 须为不含首尾空格的可打印文本，长度 1–{limit}")
    return value


def number(value: Any) -> str:
    if type(value) is int:
        value = str(value)
    return label(value, "针号", 48)


def natural(text: str):
    pieces = re.split(r"([0-9]+)", text)
    return tuple((1, int(p), len(p)) if p.isascii() and p.isdigit()
                 else (0, p.casefold(), p) for p in pieces)


def fingerprint(data) -> str:
    packed = json.dumps(data, ensure_ascii=False, sort_keys=True,
                        allow_nan=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(packed).hexdigest()


@dataclass
class Netlist:
    pins: dict[str, dict[str, str]]
    parts: dict[str, str]
    nets: dict[str, list[tuple[str, str]]]
    source: str

    @property
    def digest(self):
        return fingerprint(self.pins)

    @classmethod
    def parse(cls, data, source="JLCEDA"):
        root = obj(data, source)
        components = obj(root.get("components"), f"{source} 的 components")
        if not components:
            raise InputError(f"{source} 没有元件，请导出 JLCEDA 格式的原理图网表")
        pins, parts = {}, {}
        nets = defaultdict(list)
        for cid, component in components.items():
            row = obj(component, cid)
            props = obj(row.get("props"), f"{cid}.props")
            ref = label(props.get("Designator"), f"{cid}.Designator", 96)
            if ref in pins:
                raise InputError(f"{source} 位号 {ref} 重复，不能合并不同器件")
            contact_map = obj(row.get("pinInfoMap"), f"{ref}.pinInfoMap")
            part = props.get("Manufacturer Part") or props.get("Supplier Part") or ""
            parts[ref] = label(part, f"{ref} 型号", 256) if part else ""
            pins[ref] = {}
            for key, details in contact_map.items():
                pin = obj(details, f"{ref} 引脚 {key}")
                num = number(pin.get("number", key))
                if num in pins[ref]:
                    raise InputError(f"{ref}.{num} 涉及多个引脚，无法唯一定位")
                net = pin.get("net")
                if net != "":
                    net = label(net, f"{ref}.{num} 网络名", 512)
                pins[ref][num] = net
                if net:
                    nets[net].append((ref, num))
        return cls(pins, parts, dict(nets), source)

    @classmethod
    def read(cls, path):
        path = Path(path)
        return cls.parse(load(path), path.name)

    def contacts(self, ref: str) -> dict:
        if ref not in self.pins:
            preview = "、".join(sorted(self.pins, key=natural)[:12])
            raise InputError(f"{self.source} 找不到位号 {ref}。可用位号有 {preview}")
        if not self.pins[ref]:
            raise InputError(f"{self.source} 的 {ref} 没有可检查的引脚")
        contacts = {}
        for pin in sorted(self.pins[ref], key=natural):
            net = self.pins[ref][pin]
            peers = sorted((f"{r}.{p}" for r, p in self.nets.get(net, [])
                            if (r, p) != (ref, pin)), key=natural)
            contacts[pin] = {"pin": pin, "net": net, "peers": peers}
            shared = sorted((p for r, p in self.nets.get(net, []) if r == ref and p != pin),
                            key=natural)
            if shared:
                contacts[pin]["shared"] = shared
        return contacts

    def compact(self):
        """Retain only fields needed for offline review, no account or project IDs."""
        return {
            "version": "2.0.0",
            "components": {
                ref: {
                    "props": {"Designator": ref, "Manufacturer Part": self.parts[ref]},
                    "pinInfoMap": {n: {"number": n, "net": v} for n, v in group.items()},
                }
                for ref, group in self.pins.items()
            },
        }
