#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""一条命令启动整个系统：先检查环境，再同时启动后端和前端，最后打开浏览器。

用法：
    python tools/start.py              # 检查、启动、打开浏览器；按 Ctrl+C 两个一起停
    python tools/start.py --check      # 只检查，不启动，也不改任何东西
    python tools/start.py --no-browser # 启动但不自动打开浏览器

启动前检查这些，哪一项不对就用一句话说明该怎么办：
    1. 后端的依赖装了没有（uv sync）
    2. 连不连得上 MySQL
    3. 数据库初始化了没有（tools/init_db.py）
    4. 演练数据是不是今天导入的：它的日期是相对导入那天的，隔了几天
       “今日抵店”“超期未退”就对不上了。这一项只提醒，不拦着启动
    5. Node.js 和前端的依赖（缺 node_modules 时自动 npm install）
    6. 5000、5173 两个端口有没有被占用

这个工具不会删库、不会重建数据库：需要重建时它只告诉你命令，由你自己运行。
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_DIR = PROJECT_ROOT / "app"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
sys.path.insert(0, str(APP_DIR))

BACKEND_PORT = 5000
FRONTEND_PORT = 5173
BACKEND_URL = f"http://127.0.0.1:{BACKEND_PORT}/api/clock"
FRONTEND_URL = f"http://localhost:{FRONTEND_PORT}/"
READY_TIMEOUT = 90  # 秒。第一次启动前端要预构建依赖，会慢一些

TABLE_COUNT = 7  # initial.sql 里的表数
DEMO_STAY_ID = 1  # 演练数据里的第一张入住单，入住时间是导入那天的前两天
DEMO_STAY_DAYS_AGO = 2

INIT_COMMAND = "python tools\\init_db.py --seed"
RESEED_COMMAND = "python tools\\init_db.py --seed -y"


# ------------------------------------------------------------
# 输出
# ------------------------------------------------------------

def say(mark: str, text: str) -> None:
    print(f"  {mark} {text}", flush=True)


def ok(text: str) -> None:
    say("[ 好 ]", text)


def warn(text: str) -> None:
    say("[提醒]", text)


def fail(text: str) -> None:
    say("[不行]", text)


class CheckFailed(Exception):
    """某一项检查没通过。消息里写明该怎么办。"""


# ------------------------------------------------------------
# 检查
# ------------------------------------------------------------

def check_python_packages() -> None:
    missing = []
    for name in ("flask", "pymysql", "cryptography"):
        try:
            __import__(name)
        except ImportError:
            missing.append(name)
    if missing:
        raise CheckFailed(
            f"后端缺少依赖：{'、'.join(missing)}。先运行 uv sync，再用 uv run python tools\\start.py 启动"
        )
    ok("后端依赖已安装")


def check_database() -> None:
    """连得上、库在、表齐。演练数据的新旧只提醒。"""
    import pymysql

    import config
    from infrastructure.clock import SystemClock
    from infrastructure.db import open_connection

    settings = config.db_settings()
    where = f"{settings['host']}:{settings['port']}"
    try:
        connection = open_connection(settings, None)
    except pymysql.MySQLError as exc:
        code = exc.args[0] if exc.args else None
        if code == 1045:
            raise CheckFailed(
                f"MySQL 拒绝了账号 {settings['user']} 的登录：密码不对。"
                "把正确的连接串写进项目根目录的 .env（模板见 docs\\.env.example）"
            ) from None
        raise CheckFailed(
            f"连不上 MySQL（{where}）。请确认 MySQL 服务已经启动；"
            "地址或端口不同的话，在项目根目录的 .env 里改 DATABASE_URL"
        ) from None

    name = settings["database"]
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS n FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = %s AND TABLE_TYPE = 'BASE TABLE'",
                (name,),
            )
            tables = cursor.fetchone()["n"]
            if tables == 0:
                raise CheckFailed(f"数据库 {name} 还没有初始化。运行：{INIT_COMMAND}")
            if tables < TABLE_COUNT:
                raise CheckFailed(
                    f"数据库 {name} 只有 {tables} 张表，应为 {TABLE_COUNT} 张，结构不完整。"
                    f"重建（会清空现有数据）：{RESEED_COMMAND}"
                )
            ok(f"MySQL 可以连接，数据库 {name} 已初始化")

            cursor.execute(f"SELECT COUNT(*) AS n FROM `{name}`.sys_user")
            if cursor.fetchone()["n"] == 0:
                raise CheckFailed(f"数据库里没有操作员账号，登录不了。重新初始化：{RESEED_COMMAND}")

            cursor.execute(
                f"SELECT checkin_time FROM `{name}`.check_in WHERE checkin_id = %s", (DEMO_STAY_ID,)
            )
            row = cursor.fetchone()
    finally:
        connection.close()

    if row is None:
        warn(f"没有演练数据，系统是空的但可以登录。想要演示用的数据：{RESEED_COMMAND}（会清空现有数据）")
        return
    today = SystemClock().now().date()
    imported = row["checkin_time"].date() + timedelta(days=DEMO_STAY_DAYS_AGO)
    age = (today - imported).days
    if age == 0:
        ok("演练数据是今天导入的")
    elif age > 0:
        warn(
            f"演练数据是 {age} 天前导入的，“今日抵店”“超期未退”这些状态已经和今天对不上。"
            f"演示前想恢复成刚导入的样子：{RESEED_COMMAND}（会清空现有数据）"
        )


def find_npm() -> str:
    npm = shutil.which("npm")
    if npm is None:
        raise CheckFailed("没找到 npm。请先安装 Node.js 20 或更高版本（https://nodejs.org），装好后重新打开终端")
    return npm


def check_frontend(npm: str, install: bool) -> None:
    if not (FRONTEND_DIR / "package.json").is_file():
        raise CheckFailed(f"没找到前端目录 {FRONTEND_DIR}。请确认代码是完整的")
    ok("Node.js 已安装")
    if (FRONTEND_DIR / "node_modules").is_dir():
        ok("前端依赖已安装")
        return
    if not install:
        raise CheckFailed("前端依赖还没安装。直接运行 python tools\\start.py 会自动安装，或者在 frontend 目录里运行 npm install")
    say("[ .. ]", "前端依赖还没安装，正在运行 npm install（第一次要一两分钟）")
    result = subprocess.run([npm, "install"], cwd=FRONTEND_DIR)
    if result.returncode != 0:
        raise CheckFailed("npm install 失败，请看上面的报错。多半是网络问题，可以稍后重试")
    ok("前端依赖安装完成")


def port_in_use(port: int) -> bool:
    for host in ("127.0.0.1", "::1"):
        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                probe.settimeout(0.5)
                if probe.connect_ex((host, port)) == 0:
                    return True
        except OSError:
            continue
    return False


def check_ports() -> None:
    busy = [str(port) for port in (BACKEND_PORT, FRONTEND_PORT) if port_in_use(port)]
    if busy:
        raise CheckFailed(
            f"端口 {'、'.join(busy)} 已经被占用。多半是上一次启动的后端或前端还没关。"
            "看是谁占的：python tools\\port.py；确认后结束它：python tools\\port.py --kill"
        )
    ok(f"端口 {BACKEND_PORT}、{FRONTEND_PORT} 空闲")


def run_checks(install: bool) -> str | None:
    """逐项检查。全部通过返回 npm 的路径，否则返回 None。"""
    print("检查环境：", flush=True)
    npm = None
    passed = True
    steps = (
        check_python_packages,
        check_database,
        lambda: check_frontend(find_npm(), install),
        check_ports,
    )
    for step in steps:
        try:
            step()
        except CheckFailed as exc:
            fail(str(exc))
            passed = False
            if step is check_python_packages:
                break  # 后面的检查要用到这些依赖
    if passed:
        npm = find_npm()
    return npm


# ------------------------------------------------------------
# 启动与停止
# ------------------------------------------------------------

def spawn(command: list[str], cwd: Path, label: str) -> subprocess.Popen:
    """启动一个子进程，把它的输出一行行加上来源转到这个终端。"""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", FORCE_COLOR="0", NO_COLOR="1")
    options: dict = {}
    if os.name == "nt":
        # 独立的进程组：Ctrl+C 只到这个工具，由它来决定怎么停两个子进程
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    process = subprocess.Popen(
        command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **options
    )

    def pump() -> None:
        assert process.stdout is not None
        for raw in process.stdout:
            line = raw.decode("utf-8", "replace").rstrip()
            if line:
                print(f"[{label}] {line}", flush=True)

    threading.Thread(target=pump, daemon=True).start()
    return process


def stop(process: subprocess.Popen) -> None:
    """停掉子进程，连同它自己又启动的进程（npm 背后是 node）。"""
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
    else:
        import signal

        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def responds(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2):
            return True
    except urllib.error.HTTPError:
        return True  # 有回应就算起来了
    except (urllib.error.URLError, OSError):
        return False


def wait_until_ready(processes: dict[str, subprocess.Popen]) -> bool:
    waiting = {"后端": BACKEND_URL, "前端": FRONTEND_URL}
    deadline = time.monotonic() + READY_TIMEOUT
    while waiting and time.monotonic() < deadline:
        for label, process in processes.items():
            if process.poll() is not None:
                print(f"\n{label}没能启动（退出码 {process.returncode}），请看上面标着 [{label}] 的输出。", flush=True)
                return False
        for label in [label for label, url in waiting.items() if responds(url)]:
            del waiting[label]
        time.sleep(0.5)
    if waiting:
        print(f"\n等了 {READY_TIMEOUT} 秒，{'、'.join(waiting)}还没有就绪，请看上面的输出。", flush=True)
        return False
    return True


def start(npm: str, open_browser: bool) -> int:
    print("\n启动：", flush=True)
    processes: dict[str, subprocess.Popen] = {}
    try:
        processes["后端"] = spawn([sys.executable, str(APP_DIR / "app.py")], PROJECT_ROOT, "后端")
        # --strictPort：端口被占时直接失败，不悄悄换一个端口（否则打开的地址就不对了）
        processes["前端"] = spawn(
            [npm, "run", "dev", "--", "--port", str(FRONTEND_PORT), "--strictPort"], FRONTEND_DIR, "前端"
        )

        if not wait_until_ready(processes):
            return 1

        address = FRONTEND_URL.rstrip("/")
        print(
            "\n" + "=" * 56 + "\n"
            f"  系统已启动：{address}\n"
            "  演示账号：admin / admin123（管理员），front01 / 123456（前台）\n"
            "  按 Ctrl+C 停止（后端和前端一起停）\n" + "=" * 56 + "\n",
            flush=True,
        )
        if open_browser:
            webbrowser.open(address)

        while True:
            for label, process in processes.items():
                if process.poll() is not None:
                    print(f"\n{label}已退出（退出码 {process.returncode}），其余部分也一并停止。", flush=True)
                    return 1
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n正在停止……", flush=True)
        return 0
    finally:
        for process in processes.values():
            stop(process)
        if processes:
            print("已停止。", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="检查环境并启动宾馆客房管理系统（后端 + 前端）")
    parser.add_argument("--check", action="store_true", help="只检查环境，不启动，也不安装任何东西")
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    args = parser.parse_args()

    for stream in (sys.stdout, sys.stderr):  # 输出被重定向时不因为个别字符编码不了而崩掉
        stream.reconfigure(errors="replace")

    npm = run_checks(install=not args.check)
    if npm is None:
        print("\n有检查没通过，按上面的提示处理后再运行一次。", flush=True)
        return 1
    if args.check:
        print("\n检查全部通过，可以启动：python tools\\start.py", flush=True)
        return 0
    return start(npm, open_browser=not args.no_browser)


if __name__ == "__main__":
    sys.exit(main())
