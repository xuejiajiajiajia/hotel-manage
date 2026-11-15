#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""数据库初始化小工具：登录 MySQL，按顺序执行 sql/ 下的脚本。

常用：
    python tools/init_db.py              # 建库 + 默认数据；连接信息用配置，连得上就不提问
    python tools/init_db.py --seed       # 顺带导入演练数据（--no-seed 则不导入也不问）
    python tools/init_db.py --status     # 只看库里现在有什么，不改任何东西
    python tools/init_db.py --dry-run    # 只检查连接和文件，列出将要做的事

其它参数：
    -y, --yes            库已存在时不再确认，直接删掉重建（慎用）
    -i, --interactive    逐项询问主机 / 端口 / 账号 / 密码
    --host --port --user 临时覆盖配置里的连接信息
    --no-input           任何情况下都不提问

行为说明：
    - 连接信息来自 app/config.py（环境变量 > .env > 默认值）。密码不对且有终端时
      会当场问密码，连上后可以选择把它存进 .env，下次就不用再输。
    - 库不存在时直接创建；库已存在时先列出会被清空的数据，输入 yes 才继续。
    - 没有终端时（管道、脚本、IDE 的运行面板）自动按 --no-input 处理，
      此时要重建已有的库必须显式加 --yes。
    - 执行顺序固定：initial.sql -> default_data.sql ->（可选）demo_data.sql
    - 密码通过环境变量 MYSQL_PWD 传给 mysql 客户端，不写在命令行里。
    - mysql 客户端按 MYSQL_BIN 环境变量 -> PATH -> 常见安装目录 的顺序查找。

退出码：0 成功；1 取消、连接失败或执行出错；2 库里的对象和 initial.sql 对不上。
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
from glob import glob
from pathlib import Path
from urllib.parse import quote

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = PROJECT_ROOT / "sql"

sys.path.insert(0, str(PROJECT_ROOT / "app"))
import config  # noqa: E402  （先设置 sys.path 再导入）

# mysql 客户端的常见安装位置（支持通配符）；也可以用环境变量 MYSQL_BIN 指定
MYSQL_CANDIDATES = [
    r"C:\Program Files\MySQL\MySQL Server *\bin\mysql.exe",
    r"C:\Program Files (x86)\MySQL\MySQL Server *\bin\mysql.exe",
    r"D:\MYSQL\MySQL_Server_*\bin\mysql.exe",
    r"C:\xampp\mysql\bin\mysql.exe",
    "/usr/local/mysql/bin/mysql",
    "/opt/homebrew/bin/mysql",
]

# (文件名, 说明, 是否属于“必要”)
PLAN = [
    ("initial.sql", "建库、表、视图、存储过程、触发器", True),
    ("default_data.sql", "默认数据：房型、客房、操作员", True),
    ("demo_data.sql", "演练数据：客人、预订、入住单、消费", False),
]

# 是否允许提问。main() 里根据 --no-input 和 stdin 是否为终端决定。
# getpass 在 Windows 上直接读控制台，没有控制台时会一直卡住且不报错，
# 所以非交互环境下必须完全跳过提问。
INTERACTIVE = True


# ------------------------------------------------------------
# 终端交互
# ------------------------------------------------------------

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
    """提一个问题；不能提问时直接返回默认值。"""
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


def confirm(question: str, default: bool = False) -> bool:
    """是/否问题；不能提问时返回 default。"""
    hint = "[Y/n]" if default else "[y/N]"
    answer = ask(f"{question} {hint}").lower()
    if not answer:
        return default
    return answer in ("y", "yes", "是")


# ------------------------------------------------------------
# mysql 客户端
# ------------------------------------------------------------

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
    if env:
        if Path(env).is_file():
            return Path(env)
        print(f"提示：MYSQL_BIN 指向的文件不存在，改为自动查找：{env}")

    found = shutil.which("mysql")
    if found:
        return Path(found)

    for pattern in MYSQL_CANDIDATES:
        # 同一目录下装了多个版本时取版本号最大的
        matches = sorted(glob(pattern), reverse=True)
        if matches:
            return Path(matches[0])

    raise SystemExit(
        "找不到 mysql 客户端（mysql.exe）。\n"
        "  - 还没装 MySQL：先安装 MySQL Server；\n"
        "  - 已经装了：把它的 bin 目录加入 PATH，或者在项目根目录的 .env 里加一行\n"
        r"        MYSQL_BIN=C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe"
    )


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


def query(mysql: Path, conn: tuple, sql: str) -> list[list[str]]:
    """执行一条查询，返回按制表符拆好的行；出错时抛 RuntimeError。"""
    result = run_mysql(mysql, *conn, sql=sql)
    if result.returncode != 0:
        raise RuntimeError(decode(result.stderr).strip())
    return [
        line.split("\t")
        for line in decode(result.stdout).splitlines()
        if line.strip()
    ]


def explain(error: str, host: str, port: str) -> str:
    """把 mysql 的报错翻译成下一步该做什么。"""
    if "ERROR 1045" in error:
        return (
            "账号或密码不对。把正确的连接串写进项目根目录的 .env：\n"
            "    DATABASE_URL=mysql+pymysql://root:你的密码@127.0.0.1:3306/hotel_manage?charset=utf8mb4\n"
            "或者在终端里运行本工具，它会当场问密码。"
        )
    if "ERROR 2003" in error or "ERROR 2002" in error:
        return (
            f"连不上 {host}:{port}，MySQL 服务多半没启动。\n"
            "Windows：打开“服务”（services.msc），找到 MySQL 开头的服务并启动；\n"
            "端口不是 3306 的话用 --port 指定，或改 .env 里的 DATABASE_URL。"
        )
    if "ERROR 2005" in error:
        return f"找不到主机 {host}，检查 --host 或 DATABASE_URL 里的主机名。"
    if "ERROR 1044" in error or "ERROR 1142" in error or "ERROR 1227" in error:
        return "这个账号权限不够（需要能建库、建存储过程和触发器），换 root 试试。"
    return ""


# ------------------------------------------------------------
# 读取 initial.sql 与保存 .env
# ------------------------------------------------------------

def read_initial() -> str:
    path = SQL_DIR / "initial.sql"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def db_name_from_initial(text: str) -> str | None:
    """从 initial.sql 的 CREATE DATABASE 语句里取出库名。"""
    match = re.search(
        r"CREATE\s+DATABASE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?([A-Za-z0-9_]+)`?",
        text,
        re.IGNORECASE,
    )
    return match.group(1) if match else None


def expected_objects(text: str) -> dict[str, int]:
    """数一数 initial.sql 里各建了多少个对象，用来和库里实际的数量核对。"""
    code = "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("--")
    )

    def count(pattern: str) -> int:
        return len(re.findall(pattern, code, re.IGNORECASE | re.MULTILINE))

    return {
        "表": count(r"^\s*CREATE\s+TABLE\b"),
        "视图": count(r"^\s*CREATE\s+(?:OR\s+REPLACE\s+)?VIEW\b"),
        "存储过程": count(r"^\s*CREATE\s+PROCEDURE\b"),
        "触发器": count(r"^\s*CREATE\s+TRIGGER\b"),
    }


def save_env(host: str, port: str, user: str, password: str, settings: dict) -> None:
    """把能连上的连接串写进 .env 的 DATABASE_URL，其它行原样保留。"""
    url = (
        f"mysql+pymysql://{quote(user, safe='')}:{quote(password, safe='')}"
        f"@{host}:{port}/{settings['database']}?charset={settings['charset']}"
    )
    path = config.ENV_FILE
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    new_line = f"DATABASE_URL={url}"
    for i, line in enumerate(lines):
        if line.strip().startswith("DATABASE_URL="):
            lines[i] = new_line
            break
    else:
        lines.append(new_line)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"已保存到 {path}（该文件不会进 git）")


# ------------------------------------------------------------
# 查看库的状态
# ------------------------------------------------------------

def db_exists(mysql: Path, conn: tuple, db: str) -> bool:
    rows = query(
        mysql,
        conn,
        f"SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = '{db}';",
    )
    return bool(rows) and rows[0][0] != "0"


def table_rows(mysql: Path, conn: tuple, db: str) -> list[tuple[str, int]]:
    """每张表的准确行数。"""
    tables = query(
        mysql,
        conn,
        "SELECT TABLE_NAME FROM information_schema.TABLES "
        f"WHERE TABLE_SCHEMA = '{db}' AND TABLE_TYPE = 'BASE TABLE' ORDER BY TABLE_NAME;",
    )
    names = [row[0] for row in tables]
    if not names:
        return []
    sql = " UNION ALL ".join(
        f"SELECT '{name}', COUNT(*) FROM `{db}`.`{name}`" for name in names
    )
    return [(row[0], int(row[1])) for row in query(mysql, conn, sql + ";")]


def show_status(mysql: Path, conn: tuple, db: str, expected: dict[str, int]) -> bool:
    """打印库里的对象，并和 initial.sql 核对；全部对得上返回 True。"""
    if not db_exists(mysql, conn, db):
        print(f"    库 {db} 还不存在。运行 python tools/init_db.py 创建。")
        return False

    rows = table_rows(mysql, conn, db)
    views = query(
        mysql,
        conn,
        "SELECT TABLE_NAME FROM information_schema.TABLES "
        f"WHERE TABLE_SCHEMA = '{db}' AND TABLE_TYPE = 'VIEW' ORDER BY TABLE_NAME;",
    )
    procedures = query(
        mysql,
        conn,
        "SELECT ROUTINE_NAME FROM information_schema.ROUTINES "
        f"WHERE ROUTINE_SCHEMA = '{db}' AND ROUTINE_TYPE = 'PROCEDURE' ORDER BY ROUTINE_NAME;",
    )
    triggers = query(
        mysql,
        conn,
        "SELECT TRIGGER_NAME FROM information_schema.TRIGGERS "
        f"WHERE TRIGGER_SCHEMA = '{db}' ORDER BY TRIGGER_NAME;",
    )

    actual = {
        "表": len(rows),
        "视图": len(views),
        "存储过程": len(procedures),
        "触发器": len(triggers),
    }
    details = {
        "表": "、".join(f"{name}({count})" for name, count in rows),
        "视图": "、".join(row[0] for row in views),
        "存储过程": "、".join(row[0] for row in procedures),
        "触发器": "、".join(row[0] for row in triggers),
    }

    ok = True
    for kind, count in actual.items():
        want = expected.get(kind, 0)
        mark = "OK " if count == want else "!! "
        note = "" if count == want else f"（initial.sql 里是 {want} 个）"
        ok = ok and count == want
        print(f"    {mark}{kind} {count} 个{note}：{details[kind] or '无'}")
    print("    （表名后括号里是行数）")
    if not ok:
        print("    对象数量和 initial.sql 对不上，建议重新执行一次初始化。")
    return ok


# ------------------------------------------------------------
# 执行脚本
# ------------------------------------------------------------

def run_file(mysql: Path, conn: tuple, filename: str) -> None:
    started = time.time()
    # 在 sql/ 目录下用相对文件名执行：项目路径含中文时，mysql 客户端
    # 无法正确解析 source 后面的绝对路径。
    result = run_mysql(mysql, *conn, sql=f"source {filename}", cwd=SQL_DIR)
    elapsed = time.time() - started

    if result.returncode != 0:
        error = decode(result.stderr).strip()
        hint = explain(error, conn[0], conn[1])
        raise SystemExit(
            f"\n执行 {filename} 失败：\n{error}\n"
            + (hint + "\n" if hint else "")
            + "数据库可能只建了一半，修好问题后重新执行一次即可。"
        )
    print(f"    OK  {filename}（{elapsed:.1f}s）")


def connect(mysql: Path, args, settings: dict) -> tuple[tuple, str]:
    """确定连接信息并连上；返回 (连接参数, MySQL 版本)。"""
    host = args.host or settings["host"]
    port = str(args.port or settings["port"])
    user = args.user or settings["user"]
    password = settings["password"]
    typed = False  # 连接信息里有没有用户当场输入的内容

    if args.interactive:
        host = ask("MySQL 主机", host)
        port = ask("MySQL 端口", port)
        user = ask("MySQL 账号", user)
        entered = ask("MySQL 密码（回车使用配置里的密码）", secret=True)
        if entered:
            password = entered
        typed = True

    for attempt in range(3):
        print(f"连接 {user}@{host}:{port} ...", end=" ", flush=True)
        result = run_mysql(mysql, host, port, user, password, sql="SELECT VERSION();")
        if result.returncode == 0:
            version = decode(result.stdout).strip()
            print(f"OK（MySQL {version}）")
            break

        error = decode(result.stderr).strip()
        print("失败")
        if "ERROR 1045" in error and INTERACTIVE and attempt < 2:
            print(f"账号 {user} 的密码不对。")
            entered = ask("请输入 MySQL 密码", secret=True)
            if INTERACTIVE:  # ask() 里遇到 EOF 会把它关掉
                password = entered
                typed = True
                continue
        hint = explain(error, host, port)
        raise SystemExit(f"\n{error}\n" + (f"\n{hint}" if hint else ""))
    else:
        raise SystemExit("\n密码连续输错，已退出。")

    changed = (host, port, user, password) != (
        settings["host"],
        str(settings["port"]),
        settings["user"],
        settings["password"],
    )
    if typed and changed and INTERACTIVE:
        if confirm("把这次的连接信息保存到 .env，下次不用再输？", default=True):
            save_env(host, port, user, password, settings)

    return (host, port, user, password), version


def main() -> int:
    parser = argparse.ArgumentParser(
        description="登录 MySQL 并按顺序执行 sql/ 下的脚本（建库 + 默认数据）",
        epilog="连接信息来自 app/config.py：环境变量 DATABASE_URL > .env > 代码默认值。",
    )
    parser.add_argument("--host", help="MySQL 主机（默认用配置里的）")
    parser.add_argument("--port", help="MySQL 端口（默认用配置里的）")
    parser.add_argument("--user", help="MySQL 账号（默认用配置里的）")
    seed = parser.add_mutually_exclusive_group()
    seed.add_argument("--seed", action="store_true", help="导入演练数据")
    seed.add_argument("--no-seed", action="store_true", help="不导入演练数据，也不询问")
    parser.add_argument("--status", action="store_true", help="只查看库的当前状态，不做任何修改")
    parser.add_argument("--dry-run", action="store_true", help="只检查连接和文件，不执行")
    parser.add_argument("-y", "--yes", action="store_true", help="库已存在时不确认，直接删掉重建")
    parser.add_argument("-i", "--interactive", action="store_true", help="逐项询问主机、端口、账号、密码")
    parser.add_argument(
        "--no-input",
        action="store_true",
        help="任何情况下都不提问（没有终端时自动启用）",
    )
    args = parser.parse_args()

    global INTERACTIVE
    INTERACTIVE = not args.no_input and stdin_is_console()
    if not INTERACTIVE:
        # 输出被管道接走时默认是块缓冲，中途出错会什么都看不到
        sys.stdout.reconfigure(line_buffering=True)
        if args.interactive:
            raise SystemExit("--interactive 需要在终端里运行（当前没有可输入的终端）。")

    print("=" * 56)
    print("宾馆客房管理系统 · 数据库初始化")
    print("=" * 56)

    settings = config.db_settings()
    initial = read_initial()
    sql_db = db_name_from_initial(initial)
    if sql_db and sql_db != settings["database"]:
        raise SystemExit(
            f"配置不一致：DATABASE_URL 指向 {settings['database']}，"
            f"但 initial.sql 建的是 {sql_db}。\n"
            "请把 .env（或 app/config.py 的默认值）里的库名改成一致。"
        )
    target_db = sql_db or settings["database"]
    if not re.fullmatch(r"[A-Za-z0-9_]+", target_db):
        raise SystemExit(f"库名 {target_db!r} 含有不支持的字符，只能用字母、数字、下划线。")
    expected = expected_objects(initial)

    mysql = find_mysql()
    print(f"mysql 客户端：{mysql}")
    print(f"目标库      ：{target_db}")
    if not INTERACTIVE:
        print("非交互模式  ：不提问，连接信息使用配置里的值")
    print()

    conn, _version = connect(mysql, args, settings)

    # ---- 只看状态 ----
    if args.status:
        print(f"\n库 {target_db} 的当前状态：")
        ok = show_status(mysql, conn, target_db, expected)
        sandbox_db = target_db + "_sim"
        if db_exists(mysql, conn, sandbox_db):
            print(f"\n推演库 {sandbox_db} 存在：有一场推演正在进行。")
            print("    查看用 python tools/sandbox.py status，丢弃用 python tools/sandbox.py end")
        return 0 if ok else 2

    # ---- 决定执行哪些脚本 ----
    files = [name for name, _, required in PLAN if required]
    if args.seed:
        files.append("demo_data.sql")
    elif not args.no_seed and INTERACTIVE:
        if confirm("是否导入演练数据（客人/预订/入住/消费）?"):
            files.append("demo_data.sql")

    missing = [name for name in files if not (SQL_DIR / name).is_file()]
    if missing:
        raise SystemExit("缺少脚本：" + "、".join(str(SQL_DIR / name) for name in missing))

    notes = {name: note for name, note, _ in PLAN}
    print("\n将执行：")
    for name in files:
        print(f"    - {name:<17}{notes[name]}")
    if "demo_data.sql" not in files:
        print("    （不导入演练数据；需要的话加 --seed）")

    # ---- 库已存在时要确认 ----
    exists = db_exists(mysql, conn, target_db)
    if exists:
        rows = [(name, count) for name, count in table_rows(mysql, conn, target_db) if count]
        print(f"\n注意：库 {target_db} 已存在，继续会把它删掉重建。")
        if rows:
            print("    会被清空的数据：" + "、".join(f"{n} {c} 行" for n, c in rows))
        else:
            print("    里面目前没有数据。")
    else:
        print(f"\n库 {target_db} 还不存在，将新建。")

    if args.dry_run:
        print("\n--dry-run：只做检查，没有执行任何脚本。")
        return 0

    if exists and not args.yes:
        if not INTERACTIVE:
            print("非交互模式下不会自动删库：确认要重建请加 --yes。已取消。")
            return 1
        if ask("确认继续请输入 yes").lower() != "yes":
            print("已取消。")
            return 1

    # ---- 执行 ----
    print("\n开始执行 ...")
    started = time.time()
    for name in files:
        run_file(mysql, conn, name)
    print(f"全部完成，用时 {time.time() - started:.1f}s。")

    print("\n自检：")
    if not show_status(mysql, conn, target_db, expected):
        return 2

    print("\n数据库已就绪。随时可以用 --status 再看一眼。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n已中断。")
        sys.exit(1)
    except RuntimeError as exc:
        # query() 抛出的 mysql 报错
        print(f"\n查询失败：\n{exc}")
        sys.exit(1)
