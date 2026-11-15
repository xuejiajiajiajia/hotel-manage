#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""查出是谁占着端口，需要时把它结束掉。

启动时提示“端口已经被占用”，多半是上一次的后端或前端没关干净。

用法：
    python tools/port.py               # 看系统用的两个端口（5000 后端、5173 前端）被谁占着
    python tools/port.py 8080 3306     # 看指定的端口
    python tools/port.py --kill        # 看完之后问一句，确认了就结束这些进程
    python tools/port.py --kill -y     # 不问，直接结束

结束进程时连同它启动的子进程一起结束（npm 背后是 node）。
只处理“正在监听这个端口”的进程，不会碰别的。
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
from dataclasses import dataclass

from start import BACKEND_PORT, FRONTEND_PORT  # 同目录下的启动工具：端口只在那里定义一次

DEFAULT_PORTS = (BACKEND_PORT, FRONTEND_PORT)
WINDOWS = os.name == "nt"


@dataclass(frozen=True)
class Listener:
    port: int
    pid: int
    name: str  # 程序名，如 node.exe
    command: str  # 完整的命令行；取不到时为空


def _run(command: list[str], encoding: str) -> str:
    """运行一个系统命令并取回输出；命令不存在或失败时返回空串。"""
    try:
        result = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.decode(encoding, "replace")


# ---- 谁在监听 ----

def listening_pids(ports: list[int]) -> dict[int, set[int]]:
    """每个端口上正在监听的进程编号。"""
    return _listening_windows(ports) if WINDOWS else _listening_posix(ports)


def _listening_windows(ports: list[int]) -> dict[int, set[int]]:
    found: dict[int, set[int]] = {port: set() for port in ports}
    # 不加 -p TCP：那样只列 IPv4，而前端的开发服务器监听的是 IPv6 的 [::1]
    for line in _run(["netstat", "-ano"], "mbcs").splitlines():
        parts = line.split()
        # 形如：TCP  [::1]:5173  [::]:0  LISTENING  26644
        if len(parts) != 5 or parts[0] != "TCP" or parts[3] != "LISTENING":
            continue
        port_text = parts[1].rsplit(":", 1)[-1]
        if port_text.isdigit() and int(port_text) in found and parts[4].isdigit():
            found[int(port_text)].add(int(parts[4]))
    return found


def _listening_posix(ports: list[int]) -> dict[int, set[int]]:
    found: dict[int, set[int]] = {port: set() for port in ports}
    for port in ports:
        output = _run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"], "utf-8")
        found[port].update(int(pid) for pid in output.split() if pid.isdigit())
    return found


# ---- 这些进程是什么 ----

def describe(pids: set[int]) -> dict[int, tuple[str, str]]:
    """进程编号 → (程序名, 命令行)。"""
    if not pids:
        return {}
    return _describe_windows(pids) if WINDOWS else _describe_posix(pids)


def _describe_windows(pids: set[int]) -> dict[int, tuple[str, str]]:
    condition = " OR ".join(f"ProcessId={pid}" for pid in sorted(pids))
    script = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        f"Get-CimInstance Win32_Process -Filter '{condition}' | "
        "ForEach-Object { '{0}|{1}|{2}' -f $_.ProcessId, $_.Name, $_.CommandLine }"
    )
    info: dict[int, tuple[str, str]] = {}
    for line in _run(["powershell", "-NoProfile", "-Command", script], "utf-8").splitlines():
        pid, _, rest = line.partition("|")
        name, _, command = rest.partition("|")
        if pid.strip().isdigit():
            info[int(pid)] = (name.strip(), command.strip())
    for pid in pids - info.keys():  # PowerShell 不可用时退而求其次：只有程序名
        row = _run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], "mbcs").strip()
        info[pid] = (row.split(",")[0].strip('"') if row.startswith('"') else "", "")
    return info


def _describe_posix(pids: set[int]) -> dict[int, tuple[str, str]]:
    info: dict[int, tuple[str, str]] = {}
    for pid in pids:
        name = _run(["ps", "-p", str(pid), "-o", "comm="], "utf-8").strip()
        command = _run(["ps", "-p", str(pid), "-o", "args="], "utf-8").strip()
        info[pid] = (name, command)
    return info


def find(ports: list[int]) -> list[Listener]:
    by_port = listening_pids(ports)
    info = describe({pid for pids in by_port.values() for pid in pids})
    return [
        Listener(port, pid, *info.get(pid, ("", "")))
        for port in ports
        for pid in sorted(by_port[port])
    ]


# ---- 结束进程 ----

def kill(pid: int) -> bool:
    """结束进程，连同它的子进程。成功返回 True。"""
    if WINDOWS:
        result = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        return result.returncode == 0
    try:
        os.kill(pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return False
    return True


# ---- 命令行 ----

def show(ports: list[int], listeners: list[Listener]) -> None:
    for port in ports:
        owners = [item for item in listeners if item.port == port]
        if not owners:
            print(f"端口 {port}：空闲")
            continue
        for item in owners:
            print(f"端口 {port}：被 {item.name or '未知程序'}（PID {item.pid}）占用")
            if item.command:
                print(f"    {item.command}")


def main() -> int:
    parser = argparse.ArgumentParser(description="查出占用端口的进程，需要时结束它")
    parser.add_argument("ports", nargs="*", type=int, help=f"端口号，可以给多个；不给就看 {DEFAULT_PORTS[0]} 和 {DEFAULT_PORTS[1]}")
    parser.add_argument("--kill", action="store_true", help="结束占用这些端口的进程（连同子进程）")
    parser.add_argument("-y", "--yes", action="store_true", help="和 --kill 一起用：不确认，直接结束")
    args = parser.parse_args()

    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")

    ports = list(dict.fromkeys(args.ports or DEFAULT_PORTS))
    if any(not 0 < port < 65536 for port in ports):
        print("端口号应在 1 到 65535 之间")
        return 2

    listeners = find(ports)
    show(ports, listeners)
    if not listeners:
        return 0
    if not args.kill:
        print("\n要结束这些进程：python tools\\port.py --kill" + ("" if not args.ports else " " + " ".join(map(str, ports))))
        return 0

    pids = sorted({item.pid for item in listeners})
    if not args.yes:
        try:
            if not sys.stdin.isatty():
                raise EOFError
            answer = input(f"\n结束上面 {len(pids)} 个进程？输入 y 确认：").strip().lower()
        except EOFError:
            print("\n没有终端可以确认，什么都没动。确定要结束的话加上 -y")
            return 1
        if answer not in ("y", "yes"):
            print("已取消，什么都没动。")
            return 0

    failed = [pid for pid in pids if not kill(pid)]
    for pid in pids:
        print(f"PID {pid}：{'没能结束（可能需要用管理员身份运行终端）' if pid in failed else '已结束'}")
    still = find(ports)
    if still:
        print("\n仍被占用：")
        show(ports, still)
        return 1
    print("\n端口都空出来了。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
