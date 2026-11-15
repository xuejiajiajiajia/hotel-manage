"""需要数据库的测试的公共准备：一个独立的测试库。

基础设施层和应用层的测试对着真实的 MySQL 跑，但不碰开发用的库：它们用 sql/ 下的脚本另建
一个 hotel_manage_test（库名是配置里的库名加 _test），整轮测试结束后连同
它的推演库一起删掉。

连不上 MySQL 或找不到 mysql 客户端时，用到这些夹具的测试全部跳过；
领域层的测试不用它们，不受影响。
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pymysql
import pytest

import config
from infrastructure.db import connect, open_connection, sandbox_name
from infrastructure.sandbox import Sandbox

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = PROJECT_ROOT / "sql"
sys.path.insert(0, str(PROJECT_ROOT / "tools"))


def _run_scripts(settings: dict, source_name: str, mysql: Path) -> None:
    """把三个脚本里的库名换成测试库名，交给 mysql 客户端执行。

    脚本里有 DELIMITER，那是 mysql 客户端的命令，所以必须经由客户端。
    """
    for name in ("initial.sql", "default_data.sql", "demo_data.sql"):
        text = (SQL_DIR / name).read_text(encoding="utf-8").replace(source_name, settings["database"])
        env = dict(os.environ, MYSQL_PWD=settings["password"])
        result = subprocess.run(
            [
                str(mysql),
                f"--host={settings['host']}",
                f"--port={settings['port']}",
                f"--user={settings['user']}",
                "--default-character-set=utf8mb4",
            ],
            input=text.encode("utf-8"),
            capture_output=True,
            env=env,
        )
        if result.returncode != 0:
            raise RuntimeError(f"执行 {name} 失败：{result.stderr.decode('utf-8', 'replace')}")


def _drop(settings: dict, *names: str) -> None:
    connection = open_connection(settings, None)
    try:
        with connection.cursor() as cursor:
            for name in names:
                cursor.execute(f"DROP DATABASE IF EXISTS `{name}`")
    finally:
        connection.close()


@pytest.fixture(scope="session")
def settings():
    """指向测试库的连接配置。测试库在这里建好，整轮测试结束后删除。"""
    import init_db  # tools/init_db.py：借用它找 mysql 客户端和解析库名的函数

    base = config.db_settings()
    source_name = init_db.db_name_from_initial(init_db.read_initial())
    test_settings = dict(base, database=base["database"] + "_test")
    try:
        open_connection(base, None).close()
        mysql = init_db.find_mysql()
    except (pymysql.MySQLError, SystemExit) as exc:
        pytest.skip(f"没有可用的 MySQL，跳过需要数据库的测试：{exc}")

    names = (test_settings["database"], sandbox_name(test_settings["database"]))
    _drop(test_settings, *names)
    _run_scripts(test_settings, source_name, mysql)
    yield test_settings
    _drop(test_settings, *names)


class FixedClock:
    """测试用的“真实时间”：固定在一个时刻，可以手动往后挪。"""

    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def now(self) -> datetime:
        return self.moment

    def tick(self, **delta) -> None:
        self.moment += timedelta(**delta)


@pytest.fixture
def real_clock():
    # 取今天中午：演练数据是相对导入当天的，固定在当天才对得上
    return FixedClock(datetime.now().replace(hour=12, minute=0, second=0, microsecond=0))


@pytest.fixture
def sandbox(settings, real_clock):
    """一个推演管理对象。每个测试开始和结束时都保证没有推演库。"""
    manager = Sandbox(settings, real_clock)
    manager.discard()
    yield manager
    manager.discard()


@pytest.fixture
def db(settings):
    """连到测试库（正常模式）的连接。"""
    with connect("normal", settings) as database:
        yield database


class _Rollback(Exception):
    """只用来让事务回滚。"""


@pytest.fixture
def tx(db):
    """测试库的连接，放在一个最后一定回滚的事务里：测试里怎么改都不会留下痕迹。

    测试里再开的 with db.transaction() / with uow 会成为内层事务，不会真正提交。
    """
    manager = db.transaction()
    manager.__enter__()
    try:
        yield db
    finally:
        try:
            manager.__exit__(_Rollback, _Rollback(), None)
        except _Rollback:
            pass


@pytest.fixture
def sim(settings, sandbox):
    """已经创建好的推演库，以及连到它的连接。"""
    sandbox.create()
    with connect("sim", settings) as database:
        yield database
