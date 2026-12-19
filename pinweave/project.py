"""A versioned JSON workbook holds the engineer's statements and wiring cases."""

from __future__ import annotations

from pathlib import Path

from .bridge import capture
from .netlist import InputError, Netlist, label, load, number, obj
from .rules import validate_rule


class Project:
    def __init__(self, path, data=None):
        self.path = Path(path).resolve()
        self.root = self.path.parent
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
        self._live = None
        for key, contract in self.contracts.items():
            for net, rule in obj(contract, key).items():
                validate_rule(rule, f"{key}.{label(net, '网络', 512)}")

    @staticmethod
    def lookup(table, key, label_text):
        if not isinstance(key, str) or key not in table:
            raise InputError(f"找不到{label_text} {key!r}。可选项有 {'、'.join(table)}")
        return table[key]

    def _file(self, value, field, suffixes):
        filename = label(value, field, 512)
        relative = Path(filename)
        if (relative.anchor or ".." in relative.parts or ":" in filename
                or relative.suffix.lower() not in suffixes):
            raise InputError(f"{field} 须使用配置文件所在目录内的相对路径，格式为 {'、'.join(sorted(suffixes))}")
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise InputError(f"{field} 路径超出项目目录")
        return path

    def _netlist_path(self, key, definition):
        return self._file(definition.get("netlist"), f"{key}.netlist", {".json", ".net", ".enet", ".txt"})

    def input_paths(self):
        paths = {self.path, *self._netlists}
        for key, port in self.ports.items():
            if isinstance(port, dict) and "netlist" in port:
                paths.add(self._netlist_path(key, port))
        return paths

    def _definition(self, key):
        definition = self.lookup(self.ports, key, "端口")
        return obj(definition, key, {"title", "netlist", "ref", "contract", "eda"})

    def use_live(self, keys=None, executable=None):
        """Request fresh data for every selected port and its comparison baseline.

        The switch is explicit. No path or command in the JSON can trigger
        the client in offline mode, nor can it choose a client executable.
        """
        groups = {}
        for key in keys or self.cases:
            row = obj(self.lookup(self.cases, key, "案例"), key)
            scope = [row]
            if "baseline" in row:
                scope.append(obj(self.lookup(self.cases, row["baseline"], "对照案例"), "对照案例"))
            for case in scope:
                for side in ("a", "b"):
                    ident = case.get(side)
                    source = self._definition(ident).get("eda")
                    field = f"ports.{ident}.eda"
                    obj(source, field, {"project", "schematic"})
                    project = self._file(source.get("project"), field + ".project", {".eprj3"})
                    name = label(source.get("schematic"), field + ".schematic")
                    groups.setdefault(project, {}).setdefault(name, set()).add(ident)
        snapshots = {}
        for project, names in groups.items():
            block = capture(project, list(names), executable)
            for name, ports in names.items():
                for ident in ports:
                    source = f"{project.name} / {name} · EDA {block['version']}"
                    snapshots[ident] = block["netlists"][name], source
        self._ports.clear()
        self._live = snapshots

    def port(self, key):
        definition = self._definition(key)
        if key in self._ports:
            return self._ports[key]
        ref = label(definition.get("ref"), f"{key}.ref", 96)
        title = label(definition.get("title", key), f"{key}.title")
        contract = self.lookup(self.contracts, definition.get("contract"), "接口约定")
        if self._live is not None:
            if key not in self._live:
                raise InputError(f"未采集端口 {key}，无法进行实时检查")
            nl, source = self._live[key]
        else:
            path = self._netlist_path(key, definition)
            if path not in self._netlists:
                self._netlists[path] = Netlist.read(path)
            nl, source = self._netlists[path], path.name
        if len(nl.pins.get(ref, {})) > 128:
            raise InputError(f"{ref} 超过当前单接口 128 针的上限")
        contacts = nl.contacts(ref)
        for p in contacts.values():
            p["rule"] = contract.get(p["net"], {})
        port = {"id": key, "title": title, "ref": ref, "part": nl.parts[ref],
                "source": source, "digest": nl.digest, "contract": definition["contract"],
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
