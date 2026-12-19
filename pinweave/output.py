"""Emit a portable review packet. All user content is treated as data."""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import os
import tempfile
from pathlib import Path

from . import __version__
from .netlist import InputError


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def safe_cell(value):
    s = str(value)
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")) else s


def wire_csv(packet):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["案例", "接线版本", "案例结论", "线号", "A 端", "A 网络", "B 端", "B 网络",
                     "端子锁定", "单线结论", "问题代码", "核对说明"])
    for case in packet["cases"]:
        views = [("原始", case["result"])]
        for key, name in [("candidate", "候选 1"), ("alternative", "候选 2")]:
            if key in case["plan"]:
                views.append((name, case["plan"][key]["recheck"]))
        for view, result in views:
            header = [case["id"], view, result["state"]]
            for line in result["lines"]:
                row = [*header, line["id"]]
                for side in ("a", "b"):
                    port = case[side]
                    pin = line[side]
                    row += [f"{port['ref']}.{pin}", port["contacts"].get(pin, {}).get("net", "")]
                row += ["是" if line["locked"] else "否", line["state"],
                        " | ".join(i["code"] for i in line["issues"]),
                        " / ".join(i["text"] for i in line["issues"])]
                writer.writerow(map(safe_cell, row))
            for issue in result["unwired"]:
                row = [*header, "", "", "", "", "", "", "FAIL", issue["code"], issue["text"]]
                index = 4 if issue["side"] == "a" else 6
                port = case[issue["side"]]
                row[index:index+2] = [port["ref"] + "." + issue["pin"],
                                      port["contacts"][issue["pin"]]["net"]]
                writer.writerow(map(safe_cell, row))
    return "\ufeff" + stream.getvalue()


def html(packet):
    here = Path(__file__).parent
    template = (here / "view.html").read_text("utf-8")
    css = (here / "view.css").read_text("utf-8")
    js = (here / "view.js").read_text("utf-8")
    notice = (here.parent / "LICENSE").read_text("utf-8").strip()
    data = json.dumps(packet, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    data = data.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    digest = base64.b64encode(hashlib.sha256(js.encode("utf-8")).digest()).decode("ascii")
    return (template.replace("{{NOTICE}}", notice).replace("{{DIGEST}}", digest).replace("{{VERSION}}", __version__)
            .replace("{{CSS}}", css).replace("{{SCRIPT}}", js).replace("{{DATA}}", data))


def save(path, text, replace=False):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.is_symlink():
        raise InputError(f"不写入链接文件 {path.name}")
    if not replace:
        with path.open("x", encoding="utf-8", newline="") as f:
            f.write(text)
        return
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False,
                                     encoding="utf-8", newline="") as f:
        tmp = Path(f.name)
        try:
            f.write(text)
        except Exception:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def write_packet(packet, out, protected=()):
    files = {"report.json": dump(packet), "wiring.csv": wire_csv(packet), "index.html": html(packet)}
    out = Path(out)
    for name in files:
        path = out / name
        if path.resolve() in protected or path.is_symlink():
            raise InputError(f"{name} 与输入文件重名或指向链接，请更换输出目录")
    for name, content in files.items():
        save(out / name, content, replace=True)
