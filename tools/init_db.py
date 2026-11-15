#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""数据库初始化小工具：登录 MySQL，按顺序执行 sql/ 下的脚本。

用法：
    python tools/init_db.py              # 交互式：问登录信息，再执行
    python tools/init_db.py --seed       # 顺带导入演练数据
    python tools/init_db.py --dry-run    # 只检查连接和文件，不动数据库
    python tools/init_db.py --yes        # 跳过“会删库”的确认（慎用）
    python tools/init_db.py --no-input --seed --yes   # 不提问，全部用配置里的值

没有控制台时（管道、脚本、IDE 的运行面板）会自动按 --no-input 处理：
连接信息直接用 app/config.py 的值，不再停下来等输入。

执行顺序固定为：
    initial.sql -> default_data.sql ->（可选）demo_data.sql

说明：
    - 连接信息直接复用 app/config.py（.env 或默认值），不再单独维护一份；
    - 密码通过环境变量 MYSQL_PWD 传给 mysql 客户端，不写在命令行里；
    - 库名从 initial.sql 里解析，并与 DATABASE_URL 里的库名核对。
"""

from __future__ import annotations

import argparse
import getpass
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = PROJECT_ROOT / "sql"

sys.path.insert(0, str(PROJECT_ROOT / "app"))
from config import db_settings  # noqa: E402  （先设置 sys.path 再导入）

# 本机常见的 mysql.exe 位置；也可以用环境变量 MYSQL_BIN 指定
MYSQL_CANDIDATES = [
    Path(r"D:\MYSQL\MySQL_Server_8.0\bin\mysql.exe"),
]

# (文件名, 说明, 是否属于“必要”)
PLAN = [
    ("initial.sql", "建库、7 张表、3 个视图、存储过程、触发器", True),
    ("default_data.sql", "默认数据：房型、客房、操作员", True),
    ("demo_data.sql", "演练数据：客人、预订、入住单、消费", False),
]


def db_name_from_initial() -> str | None:
    """从 initial.sql 的 CREATE DATABASE 语句里取出库名。"""
    path = SQL_DIR / "initial.sql"
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    match = re.search(
        r"CREATE\s+DATABASE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?([A-Za-z0-9_]+)`?",
        text,
        re.IGNORECASE,
    )
    return match.group(1) if match else None


def decode(raw: bytes) -> str:
    """mysql 客户端输出的编码可能是 UTF-8，也可能是系统 GBK。"""
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def find_mysql() -> Path:
    env = os.environ.get("MYSQL_BIN")
    if env and Path(env).is_file():
        return Path(env)

    found = shutil.which("mysql")
    if found:
        return Path(found)

    for candidate in MYSQL_CANDIDATES:
        if candidate.is_file():
            return candidate

    raise SystemExit(
        "找不到 mysql.exe。\n"
        "请把 MySQL 的 bin 目录加入 PATH，或设置环境变量 MYSQL_BIN 指向 mysql.exe。"
    )


# 是否允许提问。main() 里根据 --no-input 和 stdin 是否为终端决定。
# getpass 在 Windows 上直接读控制台，没有控制台时会一直卡住且不报错，
# 所以非交互环境下必须完全跳过提问。
INTERACTIVE = True


def stdin_is_console() -> bool:
    """stdin 是不是一个真的能打字的终端。

    Windows 上 isatty() 对 NUL 设备也返回 True，所以再用 GetConsoleMode
    确认一次：只有真正的控制台句柄才会成功。
    """
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    if os.name != "nt":
        return True
    import ctypes
    import msvcrt

    try:
        handle = msvcrt.get_osfhandle(sys.stdin.fileno())
    except (OSError, ValueError):
        return False
    mode = ctypes.c_uint()
    return bool(
        ctypes.windll.kernel32.GetConsoleMode(
            ctypes.c_void_p(handle), ctypes.byref(mode)
        )
    )


def ask(label: str, default: str | None = None, secret: bool = False) -> str:
    global INTERACTIVE
    if not INTERACTIVE:
        return default or ""
    shown = f" [{default}]" if default else ""
    try:
        if secret:
            value = getpass.getpass(f"{label}{shown}: ")
        else:
            value = input(f"{label}{shown}: ").strip()
    except EOFError:
        # 输入流已经结束，后面的问题也不会有人回答
        INTERACTIVE = False
        print("（没有输入，使用默认值）")
        return default or ""
    return value or (default or "")


def run_mysql(
    mysql: Path,
    host: str,
    port: str,
    user: str,
    password: str,
    sql: str,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess:
    args = [
        str(mysql),
        f"--host={host}",
        f"--port={port}",
        f"--user={user}",
        "--default-character-set=utf8mb4",
        "--batch",
        "--skip-column-names",
        "--execute",
        sql,
    ]
    env = os.environ.copy()
    env["MYSQL_PWD"] = password
    return subprocess.run(args, capture_output=True, env=env, cwd=cwd)


def run_file(mysql, conn, filename: str) -> None:
    path = SQL_DIR / filename
    if not path.is_file():
        raise SystemExit(f"缺少脚本：{path}")

    started = time.time()
    # 在 sql/ 目录下用相对文件名执行：项目路径含中文时，mysql 客户端
    # 无法正确解析 source 后面的绝对路径。
    result = run_mysql(
        mysql, *conn, sql=f"source {filename}", cwd=SQL_DIR
    )
    elapsed = time.time() - started

    if result.returncode != 0:
        raise SystemExit(
            f"\n执行 {filename} 失败：\n{decode(result.stderr).strip()}\n"
            "数据库可能只建了一半，修好问题后建议重新执行一次。"
        )
    print(f"    OK  {filename}（{elapsed:.1f}s）")


def main() -> int:
    parser = argparse.ArgumentParser(description="登录 MySQL 并按顺序执行 sql/ 下的脚本")
    parser.add_argument("--host", help="MySQL 主机，默认 127.0.0.1")
    parser.add_argument("--port", help="MySQL 端口，默认 3306")
    parser.add_argument("--user", help="MySQL 账号，默认 root")
    parser.add_argument("--seed", action="store_true", help="执行完后导入演练数据")
    parser.add_argument("--dry-run", action="store_true", help="只检查连接和文件，不执行")
    parser.add_argument("--yes", action="store_true", help="跳过删库确认")
    parser.add_argument(
        "--no-input",
        action="store_true",
        help="不提问，连接信息全部用 app/config.py 的值（没有控制台时自动启用）",
    )
    args = parser.parse_args()

    global INTERACTIVE
    INTERACTIVE = not args.no_input and stdin_is_console()
    if not INTERACTIVE:
        # 输出被管道接走时默认是块缓冲，中途出错会什么都看不到
        sys.stdout.reconfigure(line_buffering=True)

    print("=" * 56)
    print("宾馆客房管理系统 · 数据库初始化")
    print("=" * 56)

    settings = db_settings()
    sql_db = db_name_from_initial()
    if sql_db and sql_db != settings["database"]:
        raise SystemExit(
            f"配置不一致：DATABASE_URL 指向 {settings['database']}，"
            f"但 initial.sql 建的是 {sql_db}。\n"
            "请把 .env（或 app/config.py 的默认值）里的库名改成一致。"
        )
    target_db = sql_db or settings["database"]

    mysql = find_mysql()
    print(f"mysql 客户端：{mysql}")
    print(f"SQL 目录    ：{SQL_DIR}")
    print(
        f"连接配置    ：{settings['user']}@{settings['host']}:{settings['port']}"
        f"/{settings['database']}（来自 app/config.py）"
    )
    if not INTERACTIVE:
        print("非交互模式  ：不提问，连接信息使用上面的配置")
    print()

    host = args.host or ask("MySQL 主机", settings["host"])
    port = args.port or ask("MySQL 端口", str(settings["port"]))
    user = args.user or ask("MySQL 账号", settings["user"])
    password = (
        ask("MySQL 密码（回车使用 DATABASE_URL 里的密码）", secret=True)
        or settings["password"]
    )

    conn = (host, port, user, password)

    print("\n连接测试 ...", end=" ", flush=True)
    result = run_mysql(mysql, *conn, sql="SELECT VERSION();")
    if result.returncode != 0:
        raise SystemExit(
            "\n连接失败：\n" + decode(result.stderr).strip()
        )
    print("OK（MySQL " + decode(result.stdout).strip() + "）")

    files = [name for name, _, required in PLAN if required]
    if args.seed:
        files.append("demo_data.sql")
    elif INTERACTIVE:
        answer = input("是否导入演练数据（客人/预订/入住/消费）? [y/N]: ").strip().lower()
        if answer in ("y", "yes"):
            files.append("demo_data.sql")

    missing = [name for name in files if not (SQL_DIR / name).is_file()]
    if missing:
        raise SystemExit("缺少脚本：" + "、".join(missing))

    print("\n将执行：")
    for name in files:
        print(f"    - {name}")
    print(f"\n目标库名：{target_db}（与 initial.sql、DATABASE_URL 一致）")

    if not args.dry_run and not args.yes:
        print("\n注意：initial.sql 开头会 DROP 并重建数据库，库里原有数据会丢失。")
        if not INTERACTIVE:
            print("非交互模式下不会自动删库：确认要重建请加 --yes。已取消。")
            return 1
        if input('确认继续请输入 yes：').strip().lower() != "yes":
            print("已取消。")
            return 1

    if args.dry_run:
        print("\n--dry-run：只做检查，不执行任何脚本。")
        return 0

    print("\n开始执行 ...")
    started = time.time()
    for name in files:
        run_file(mysql, conn, name)
    print(f"\n全部完成，用时 {time.time() - started:.1f}s。")

    print("\n自检：")
    check = run_mysql(
        mysql,
        *conn,
        sql=(
            "SELECT TABLE_TYPE, COUNT(*) FROM information_schema.TABLES "
            f"WHERE TABLE_SCHEMA = '{target_db}' GROUP BY TABLE_TYPE;"
        ),
    )
    if check.returncode != 0:
        print("    统计失败：" + decode(check.stderr).strip())
        return 0

    lines = [line for line in decode(check.stdout).splitlines() if line.strip()]
    if not lines:
        print(f"    库 {target_db} 里没有找到对象，检查 initial.sql 里的库名是否一致。")
        return 0
    for line in lines:
        kind, count = line.split("\t")
        print(f"    {kind}: {count}")

    print("\n下一步：")
    print("    启动应用即可，连接信息已经和 app/config.py 对齐")
    return 0


if __name__ == "__main__":
    sys.exit(main())