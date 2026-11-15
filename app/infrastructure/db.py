"""数据库连接与事务。

两种模式连的是两个不同的库：

    正常模式  真实库，例如 hotel_manage
    推演模式  推演库，名字是真实库名加 _sim，例如 hotel_manage_sim

推演库是真实库的一份副本，由 sandbox.py 创建和丢弃。用哪个模式由每次请求
自己决定（前端通过请求头选择），所以这里只负责“按给定的模式连上对应的库”，
不保存任何“当前是什么模式”的状态。
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from enum import Enum
from typing import Any

import pymysql
import pymysql.cursors
from pymysql.constants import CLIENT

import config
from application.errors import SandboxNotFound

from .errors import translate

SANDBOX_SUFFIX = "_sim"
_IDENTIFIER = re.compile(r"[A-Za-z0-9_]+")
_UNKNOWN_DATABASE = 1049  # MySQL 错误码：库不存在


class Mode(str, Enum):
    NORMAL = "normal"
    SIM = "sim"


def sandbox_name(database: str) -> str:
    """真实库名对应的推演库名。"""
    return database + SANDBOX_SUFFIX


def database_name(mode: Mode, settings: dict | None = None) -> str:
    """mode 这个模式下应该连哪个库。"""
    settings = settings or config.db_settings()
    name = settings["database"]
    if not _IDENTIFIER.fullmatch(name):
        raise ValueError(f"库名 {name!r} 含有不支持的字符，只能用字母、数字、下划线")
    return sandbox_name(name) if Mode(mode) is Mode.SIM else name


def open_connection(settings: dict, database: str | None) -> pymysql.connections.Connection:
    """打开一个连接。database 为 None 时不选库，用于建库、删库。"""
    return pymysql.connect(
        host=settings["host"],
        port=settings["port"],
        user=settings["user"],
        password=settings["password"],
        database=database,
        charset=settings.get("charset", "utf8mb4"),
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
        # UPDATE 返回“匹配到的行数”而不是“实际改动的行数”：
        # 这样把一行更新成原来的值也算 1，才能用返回值判断这一行存不存在
        client_flag=CLIENT.FOUND_ROWS,
    )


class Database:
    """一个数据库连接。每个请求用一个，用完关闭。

    默认每条语句自动提交；需要几条语句要么全成功、要么全不变时，
    放进 with db.transaction(): 里。

    数据库的报错在这里统一翻译成业务异常（见 errors.py）：调用方拿到的是
    AlreadyExists、InUse、RoomNotAvailable 之类，看不到 PyMySQL 的异常。
    """

    def __init__(self, connection: pymysql.connections.Connection, mode: Mode, name: str) -> None:
        self._connection = connection
        self.mode = mode
        self.name = name
        self._depth = 0  # 当前嵌套了几层事务

    # ---- 执行 ----

    def query(self, sql: str, params: tuple | dict | None = None) -> list[dict[str, Any]]:
        """执行查询，返回所有行，每行是一个字典。"""
        with self._cursor(sql, params) as cursor:
            return list(cursor.fetchall())

    def query_one(self, sql: str, params: tuple | dict | None = None) -> dict[str, Any] | None:
        """执行查询，返回第一行；没有结果返回 None。"""
        with self._cursor(sql, params) as cursor:
            return cursor.fetchone()

    def execute(self, sql: str, params: tuple | dict | None = None) -> int:
        """执行增删改，返回行数。UPDATE 返回的是匹配到的行数，值没变也算。"""
        with self._cursor(sql, params) as cursor:
            return cursor.rowcount

    def insert(self, sql: str, params: tuple | dict | None = None) -> int:
        """执行 INSERT，返回数据库分配的自增编号。"""
        with self._cursor(sql, params) as cursor:
            return cursor.lastrowid

    @contextmanager
    def _cursor(self, sql: str, params: tuple | dict | None) -> Iterator[pymysql.cursors.Cursor]:
        """执行一条语句并交出游标；数据库报错在这里翻译成业务异常。"""
        with self._connection.cursor() as cursor:
            try:
                cursor.execute(sql, params)
            except pymysql.MySQLError as exc:
                translated = translate(exc)
                if translated is exc:
                    raise
                raise translated from exc
            yield cursor

    # ---- 事务 ----

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """一个事务：with 块正常结束就提交，抛异常就回滚。

        可以嵌套。只有最外层真正开始和提交；内层出了异常会一路抛到最外层，
        由最外层整体回滚。
        """
        outermost = self._depth == 0
        if outermost:
            self._connection.begin()
        self._depth += 1
        try:
            yield
        except BaseException:
            self._depth -= 1
            if outermost:
                self._connection.rollback()
            raise
        else:
            self._depth -= 1
            if outermost:
                self._connection.commit()

    @property
    def in_transaction(self) -> bool:
        return self._depth > 0

    # ---- 生命周期 ----

    def close(self) -> None:
        if self._connection.open:
            self._connection.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def connect(mode: Mode | str = Mode.NORMAL, settings: dict | None = None) -> Database:
    """按模式连上对应的库。推演模式而推演库不存在时抛 SandboxNotFound。"""
    mode = Mode(mode)
    settings = settings or config.db_settings()
    name = database_name(mode, settings)
    try:
        connection = open_connection(settings, name)
    except pymysql.err.OperationalError as exc:
        if mode is Mode.SIM and exc.args and exc.args[0] == _UNKNOWN_DATABASE:
            raise SandboxNotFound() from None
        raise
    return Database(connection, mode, name)


class MySQLUnitOfWork:
    """领域层 UnitOfWork 接口的实现：with uow: 就是一个事务。"""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._active: list = []

    def __enter__(self) -> MySQLUnitOfWork:
        manager = self._db.transaction()
        manager.__enter__()
        self._active.append(manager)
        return self

    def __exit__(self, exc_type, exc, tb) -> bool | None:
        return self._active.pop().__exit__(exc_type, exc, tb)
