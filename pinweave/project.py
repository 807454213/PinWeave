"""A versioned JSON workbook holds the engineer's statements and wiring cases."""

from __future__ import annotations

from pathlib import Path

from .netlist import InputError, Netlist, label, load, number, obj
from .rules import validate_rule


class Project:
    def __init__(self, path, data=None):
        self.root = Path(path).resolve().parent
        self.data = load(Path(path)) if data is None else data
        obj(self.data, "配置", {"version", "title", "ports", "contracts", "cables", "cases"})
        if type(self.data.get("version")) is not int or self.data["version"] != 1:
            raise InputError("仅支持配置 version 1")
        self.title = label(self.data.get("title"), "项目名")
        for group in ("contracts", "ports", "cables", "cases"):
            entries = obj(self.data.get(group), group)
            if not entries:
                raise InputError(f"{group} 不能为空")
            for key in entries:
                label(key, group, 80)
        self.contracts = self.data["contracts"]
        self.ports = self.data["ports"]
        self.cables = self.data["cables"]
        self.cases = self.data["cases"]
        self._netlists = {}
        self._ports = {}
        for key, contract in self.contracts.items():
            for net, rule in obj(contract, key).items():
                validate_rule(rule, f"{key}.{label(net, '网络', 512)}")

    @staticmethod
    def lookup(table, key, label_text):
        if not isinstance(key, str) or key not in table:
            raise InputError(f"找不到{label_text} {key!r}。可选项有 {'、'.join(table)}")
        return table[key]

    def port(self, key):
        definition = self.lookup(self.ports, key, "端口")
        if key in self._ports:
            return self._ports[key]
        obj(definition, key, {"title", "netlist", "ref", "contract"})
        ref = label(definition.get("ref"), f"{key}.ref", 96)
        title = label(definition.get("title", key), f"{key}.title")
        contract = self.lookup(self.contracts, definition.get("contract"), "接口约定")
        filename = label(definition.get("netlist"), f"{key}.netlist", 512)
        relative = Path(filename)
        if (relative.is_absolute() or relative.drive or ".." in relative.parts
                or relative.suffix.lower() not in {".json", ".net", ".enet", ".txt"}):
            raise InputError("网表须使用配置文件所在目录内的相对路径")
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise InputError("网表路径超出项目目录")
        if path not in self._netlists:
            self._netlists[path] = Netlist.read(path)
        nl = self._netlists[path]
        if len(nl.pins.get(ref, {})) > 128:
            raise InputError(f"{ref} 超过当前单接口 128 针的上限")
        contacts = nl.contacts(ref)
        for p in contacts.values():
            p["rule"] = contract.get(p["net"], {})
        port = {"id": key, "title": title, "ref": ref, "part": nl.parts[ref],
                "source": path.name, "digest": nl.digest, "contract": definition["contract"],
                "contacts": contacts}
        self._ports[key] = port
        return port

    def case(self, key):
        row = self.lookup(self.cases, key, "案例")
        obj(row, key, {"title", "a", "b", "cable", "baseline"})
        if "baseline" in row:
            self.lookup(self.cases, row["baseline"], "对照案例")
            if row["baseline"] == key:
                raise InputError("对照案例不能是自身")
        cable = self.lookup(self.cables, row.get("cable"), "线束")
        if not isinstance(cable, list) or len(cable) > 256:
            raise InputError("线束须为不超过 256 根线的数组")
        wires, ids = [], set()
        for index, wire in enumerate(cable, 1):
            obj(wire, f"第 {index} 根线", {"id", "a", "b", "locked"})
            wid = label(wire.get("id"), "线号", 64)
            if wid in ids:
                raise InputError(f"线号 {wid} 重复")
            ids.add(wid)
            locked = wire.get("locked", False)
            if type(locked) is not bool:
                raise InputError(f"{wid} 的 locked 必须是布尔值")
            wires.append({"id": wid, "a": number(wire.get("a")), "b": number(wire.get("b")),
                          "locked": locked})
        return {"id": key, "title": label(row.get("title", key), "案例名"),
                "a": self.port(row.get("a")), "b": self.port(row.get("b")),
                "wires": wires, "cable": row["cable"], "baseline": row.get("baseline")}
