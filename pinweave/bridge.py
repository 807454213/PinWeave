"""Isolated, read-only extraction from a saved .eprj3 folder project."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .netlist import InputError, Netlist, decode


def _timeout(action):
    message = (f"EDA {action} 响应超时，未取得本次有效结果。"
               "请先检查客户端是否有未处理的对话框，保存工作并确认 doctor 恢复正常。")
    if action in {"open", "session"}:
        message += "操作可能仍在进行，请用 session list 核实临时会话。"
    return InputError(message)


def _run(exe, *args, timeout=45):
    try:
        proc = subprocess.run(
            [exe, *args], capture_output=True, check=False, timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise _timeout(args[0]) from exc
    except OSError as exc:
        raise InputError(f"无法调用 EDA 的 {args[0]}。请打开桌面客户端并检查版本和 PATH") from exc
    if not proc.stdout.strip():
        if b"REQUEST_TIMEOUT" in proc.stderr:
            raise _timeout(args[0])
        raise InputError(f"EDA 的 {args[0]} 没有返回数据，请检查客户端和当前模式")
    result = decode(proc.stdout, f"EDA {args[0]}")
    if not isinstance(result, dict):
        raise InputError("EDA 没有返回命令状态")
    if proc.returncode or result.get("ok") is not True:
        error = result.get("error") or {}
        if not isinstance(error, dict):
            raise InputError(f"EDA {args[0]} 调用失败")
        if error.get("code") == "REQUEST_TIMEOUT":
            raise _timeout(args[0])
        raise InputError(f"EDA {error.get('code', args[0])} · {error.get('message', '调用失败')}")
    return result.get("value")


def _snapshot(path: Path, tmp: Path) -> Path:
    """Copy only project data, and refuse links out of the selected folder."""
    if path.suffix.lower() != ".eprj3" or not path.is_file() or path.is_symlink():
        raise InputError("请选择已保存的 .eprj3 工程索引文件")
    root = path.parent.resolve()
    copy_root = tmp / path.stem
    if not path.stem or path.stem in {".", ".."}:
        raise InputError("工程名称无效")
    copy_root.mkdir()
    files = [path]
    for area in ("sch", "pcb", "panel"):
        directory = root / area
        if directory.is_symlink() or getattr(directory, "is_junction", lambda: False)():
            raise InputError(f"工程目录 {area} 不能是链接")
        if not directory.is_dir():
            continue
        for folder, folders, leaves in os.walk(directory, followlinks=False):
            for name in folders + leaves:
                item = Path(folder) / name
                if item.is_symlink() or getattr(item, "is_junction", lambda: False)():
                    raise InputError(f"工程内包含链接 {item.name}")
                if not item.resolve().is_relative_to(root):
                    raise InputError("文件超出工程目录")
                if item.is_file() and item.suffix.lower() in {
                    ".esch2", ".ecfg", ".evar", ".epcb2", ".epan2"
                }:
                    files.append(item)
    if not any(p.suffix.lower() == ".esch2" for p in files):
        raise InputError("未发现 sch 子目录中的 .esch2 图页，请保留完整的工程目录")
    files = [p.resolve() for p in files]
    before = [(p.stat().st_size, p.stat().st_mtime_ns) for p in files]
    for src in files:
        dst = copy_root / src.relative_to(root)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    if before != [(p.stat().st_size, p.stat().st_mtime_ns) for p in files]:
        raise InputError("复制时文件发生变化。请保存工程，等待落盘后重试")
    return copy_root / path.name


def _check_export(data, names):
    if (not isinstance(data, dict) or data.get("state") != "ready"
            or not isinstance(data.get("results"), list)):
        raise InputError("EDA 没有返回就绪的工程。请确认版本、模式与工程文件")
    if (not all(isinstance(row, dict) for row in data["results"])
            or [r.get("name") for r in data["results"]] != names):
        raise InputError("导出的原理图与请求不一致")
    snapshots = {}
    for row in data["results"]:
        name = row["name"]
        if not all(isinstance(row.get(k), str) for k in ("first", "second")):
            raise InputError(f"{name} 未取得两次网表记录")
        first, second = [Netlist.parse(decode(row[k], name), name)
                         for k in ("first", "second")]
        if first.pins != second.pins or first.parts != second.parts:
            raise InputError(f"{name} 两次读数不同，拒绝使用未稳定网表")
        snapshots[name] = second
    return {"version": data.get("version"), "available": data.get("available", []),
            "netlists": snapshots}


def capture(project, names=(), executable=None):
    """Use only a session opened here. Return names on an empty selection."""
    names = list(names)
    if len(set(names)) != len(names):
        raise InputError("不能重复指定同一份原理图")
    exe = (executable or shutil.which("lceda-pro") or shutil.which("easyeda-pro"))
    if not exe:
        raise InputError("找不到嘉立创 EDA 专业版。请设置 PATH 或传入 --eda 可执行文件路径")
    doctor = _run(exe, "doctor")
    if not isinstance(doctor, dict) or not doctor.get("connected") or doctor.get("versionMatch") is not True:
        raise InputError("请先启动与命令行版本匹配的嘉立创 EDA 专业版桌面客户端")
    mode = _run(exe, "mode", "query")
    if not isinstance(mode, dict) or mode.get("mode") not in {"HALF_OFFLINE", "OFFLINE"}:
        raise InputError("本地工程采集需要半离线或全离线模式。工具不会切换模式")
    script = Path(__file__).with_name("read_eda.js")
    payload = json.dumps({"names": names}, ensure_ascii=False)
    with tempfile.TemporaryDirectory(prefix="pinweave-") as temp:
        copy = _snapshot(Path(project), Path(temp))
        info = _run(exe, "open", "--path", copy.as_posix(), "--headless", "true", timeout=90)
        sid = info.get("sessionId") if isinstance(info, dict) else None
        if not sid:
            raise InputError("没有获得临时 EDA 会话")
        try:
            limit = time.monotonic() + 60
            while True:
                data = _run(exe, "invoke", "--session", str(sid),
                            "--code-file", script.resolve().as_posix(), "--args", payload,
                            "--timeout", "180000", timeout=195)
                if not isinstance(data, dict) or data.get("state") != "booting":
                    return _check_export(data, names)
                if time.monotonic() >= limit:
                    raise InputError("工程未能加载。请核对工程结构及客户端状态")
                time.sleep(0.4)
        finally:
            result = _run(exe, "session", "close", "--session", str(sid), "--destroy", "true")
            if not isinstance(result, dict) or result.get("status") != "closed":
                raise InputError("未能确认临时 EDA 会话已关闭")
