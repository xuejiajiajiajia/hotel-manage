#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""推演库的命令行工具：创建、拨时间、查看、丢弃。

推演库是真实库的一份副本。在里面可以往前拨时间、照常做各种操作，
丢弃之后一切消失，真实库不受影响。全局只有一个推演库。

用法：
    python tools/sandbox.py start          # 创建推演库（已有则丢弃重建）
    python tools/sandbox.py status         # 看推演库在不在、现在的推演时间
    python tools/sandbox.py advance 2d     # 往前拨 2 天
    python tools/sandbox.py advance 3h30m  # 往前拨 3 小时 30 分
    python tools/sandbox.py end            # 丢弃推演库

时长的写法：数字加单位，d 天、h 小时、m 分钟、s 秒，可以连写，如 1d12h。
推演时间只能往前拨；想回到起点就 end 之后再 start。
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "app"))

from application.errors import SandboxNotFound  # noqa: E402  （先设置 sys.path 再导入）
from domain.errors import DomainError  # noqa: E402
from infrastructure.clock import SystemClock  # noqa: E402
from infrastructure.sandbox import Sandbox, SandboxStatus  # noqa: E402

UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def parse_duration(text: str) -> timedelta:
    """把 2d、3h30m 这样的写法变成时长。"""
    text = text.strip().lower()
    parts = re.findall(r"(\d+)([dhms])", text)
    if not parts or "".join(number + unit for number, unit in parts) != text:
        raise argparse.ArgumentTypeError(
            f"看不懂时长 {text!r}。写法是数字加单位（d 天、h 小时、m 分钟、s 秒），如 2d、3h30m"
        )
    return timedelta(seconds=sum(int(number) * UNITS[unit] for number, unit in parts))


def describe(offset: timedelta) -> str:
    seconds = int(offset.total_seconds())
    if seconds == 0:
        return "还没有拨过"
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    parts = [(days, "天"), (hours, "小时"), (minutes, "分"), (secs, "秒")]
    return "比真实时间快 " + " ".join(f"{value} {unit}" for value, unit in parts if value)


def show(sandbox: Sandbox, status: SandboxStatus) -> None:
    print(f"    推演库      ：{sandbox.name}（真实库 {sandbox.source} 的副本）")
    print(f"    创建于      ：{status.created_at}")
    print(f"    真实时间    ：{SystemClock().now()}")
    print(f"    推演时间    ：{status.now}（{describe(status.offset)}）")


def main() -> int:
    parser = argparse.ArgumentParser(description="推演库：创建、拨时间、查看、丢弃")
    commands = parser.add_subparsers(dest="command", required=True, metavar="命令")
    commands.add_parser("start", help="创建推演库；已有则丢弃后从真实库的当前状态重建")
    commands.add_parser("status", help="查看推演库的状态")
    advance = commands.add_parser("advance", help="把推演时间往前拨，如 2d、3h30m")
    advance.add_argument("duration", type=parse_duration, metavar="时长")
    commands.add_parser("end", help="丢弃推演库")
    args = parser.parse_args()

    sandbox = Sandbox()

    if args.command == "start":
        replaced = sandbox.exists()
        status = sandbox.create()
        print("已丢弃原来的推演库并重新创建。" if replaced else "推演库已创建。")
        show(sandbox, status)
        return 0

    if args.command == "status":
        status = sandbox.status()
        if status is None:
            print(f"推演尚未开始（没有 {sandbox.name} 这个库）。用 start 创建。")
            return 1
        print("推演进行中。")
        show(sandbox, status)
        return 0

    if args.command == "advance":
        status = sandbox.advance(args.duration)
        print("推演时间已往前拨。")
        show(sandbox, status)
        return 0

    if sandbox.discard():
        print(f"推演库 {sandbox.name} 已丢弃，真实库没有被改动。")
    else:
        print("本来就没有推演库，什么都没做。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SandboxNotFound as exc:
        print(f"{exc.message}。用 start 创建推演库。")
        sys.exit(1)
    except DomainError as exc:
        print(exc.message)
        sys.exit(1)
