"""推演库的管理：创建、前进、丢弃。

推演库是真实库的一份完整副本，全局只有一个。在里面可以往前拨时间、照常做
各种操作，看账目和房态会变成什么样；丢弃之后一切消失，真实库从头到尾没被
碰过。

    create   把真实库此刻的结构和数据复制成推演库，偏移量为零
    advance  把推演时间往前拨，只能向前
    discard  删除推演库
    status   推演库在不在、什么时候建的、现在的推演时间

没有“往回拨”：想回到起点就丢弃再创建。推演的结果也不会合并回真实库。

推演时间的偏移量记在推演库自己的 sim_clock 表里。这张表只存在于推演库，
真实库的结构里没有任何和推演有关的东西。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import pymysql

import config
from application.clock import Clock
from application.errors import SandboxNotFound
from domain.errors import ValidationError

from .clock import CLOCK_TABLE, SystemClock
from .db import Mode, database_name, open_connection


@dataclass(frozen=True)
class SandboxStatus:
    created_at: datetime  # 创建时的真实时间
    offset: timedelta  # 已经往前拨了多少
    now: datetime  # 当前的推演时间


class Sandbox:
    def __init__(self, settings: dict | None = None, real_clock: Clock | None = None) -> None:
        self._settings = settings or config.db_settings()
        self._real = real_clock or SystemClock()
        self.source = database_name(Mode.NORMAL, self._settings)
        self.name = database_name(Mode.SIM, self._settings)

    # ---- 查询 ----

    def exists(self) -> bool:
        with self._server() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS n FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s",
                (self.name,),
            )
            return cursor.fetchone()["n"] > 0

    def status(self) -> SandboxStatus | None:
        """推演库的状态；不存在返回 None。"""
        if not self.exists():
            return None
        with self._server() as cursor:
            return self._read_status(cursor)

    # ---- 操作 ----

    def create(self) -> SandboxStatus:
        """把真实库复制成推演库。已有推演库则先丢弃，从真实库的当前状态重新开始。"""
        src, dst = self.source, self.name
        with self._server() as cursor:
            cursor.execute(
                "SELECT DEFAULT_CHARACTER_SET_NAME AS cs, DEFAULT_COLLATION_NAME AS co "
                "FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s",
                (src,),
            )
            schema = cursor.fetchone()
            if schema is None:
                raise ValidationError(f"数据库 {src} 不存在，请先运行 tools/init_db.py 初始化")

            cursor.execute(f"DROP DATABASE IF EXISTS `{dst}`")
            cursor.execute(
                f"CREATE DATABASE `{dst}` DEFAULT CHARACTER SET {schema['cs']} COLLATE {schema['co']}"
            )
            cursor.execute(f"USE `{dst}`")
            try:
                # 复制期间不检查外键：表的创建和数据的写入顺序就不用讲究了
                cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
                self._copy_tables(cursor, src, dst)
                self._copy_views(cursor, src)
                self._copy_routines(cursor, src)
                # 触发器放在数据之后建，复制数据时不会被它拦下
                self._copy_triggers(cursor, src)
                self._create_clock(cursor)
            except BaseException:
                cursor.execute(f"DROP DATABASE IF EXISTS `{dst}`")  # 不留下建到一半的推演库
                raise
            finally:
                cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
            return self._read_status(cursor)

    def advance(self, delta: timedelta) -> SandboxStatus:
        """把推演时间往前拨 delta。只能向前。"""
        seconds = int(delta.total_seconds())
        if seconds <= 0:
            raise ValidationError("推演时间只能往前拨；想回到起点请丢弃后重新创建")
        if not self.exists():
            raise SandboxNotFound()
        with self._server() as cursor:
            cursor.execute(
                f"UPDATE `{self.name}`.{CLOCK_TABLE} SET offset_seconds = offset_seconds + %s WHERE id = 1",
                (seconds,),
            )
            return self._read_status(cursor)

    def discard(self) -> bool:
        """删除推演库。原本就不存在时返回 False。"""
        existed = self.exists()
        with self._server() as cursor:
            cursor.execute(f"DROP DATABASE IF EXISTS `{self.name}`")
        return existed

    # ---- 内部 ----

    def _server(self) -> pymysql.cursors.Cursor:
        """一个不选库的连接上的游标。用作 with 的对象，结束时连同连接一起关闭。"""
        return _ServerCursor(open_connection(self._settings, None))

    def _read_status(self, cursor) -> SandboxStatus:
        cursor.execute(
            f"SELECT offset_seconds, created_at FROM `{self.name}`.{CLOCK_TABLE} WHERE id = 1"
        )
        row = cursor.fetchone()
        if row is None:
            raise SandboxNotFound("推演库里没有时钟记录，请丢弃后重新创建推演")
        offset = timedelta(seconds=int(row["offset_seconds"]))
        return SandboxStatus(created_at=row["created_at"], offset=offset, now=self._real.now() + offset)

    @staticmethod
    def _copy_tables(cursor, src: str, dst: str) -> None:
        cursor.execute(
            "SELECT TABLE_NAME AS name FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA = %s AND TABLE_TYPE = 'BASE TABLE' ORDER BY TABLE_NAME",
            (src,),
        )
        for table in [row["name"] for row in cursor.fetchall()]:
            # SHOW CREATE TABLE 给出的语句里表名、外键引用的表名都不带库名，
            # 而且包含主键、唯一键、外键、CHECK 约束和自增的当前值
            cursor.execute(f"SHOW CREATE TABLE `{src}`.`{table}`")
            cursor.execute(cursor.fetchone()["Create Table"])
            cursor.execute(f"INSERT INTO `{dst}`.`{table}` SELECT * FROM `{src}`.`{table}`")

    @staticmethod
    def _copy_views(cursor, src: str) -> None:
        cursor.execute(
            "SELECT TABLE_NAME AS name, VIEW_DEFINITION AS body FROM information_schema.VIEWS "
            "WHERE TABLE_SCHEMA = %s ORDER BY TABLE_NAME",
            (src,),
        )
        for view in cursor.fetchall():
            # 存下来的视图定义里每个表名都带着原库名，去掉之后才会指向推演库
            body = view["body"].replace(f"`{src}`.", "")
            cursor.execute(f"CREATE VIEW `{view['name']}` AS {body}")

    @staticmethod
    def _copy_routines(cursor, src: str) -> None:
        cursor.execute(
            "SELECT ROUTINE_NAME AS name, ROUTINE_TYPE AS kind FROM information_schema.ROUTINES "
            "WHERE ROUTINE_SCHEMA = %s ORDER BY ROUTINE_NAME",
            (src,),
        )
        for routine in cursor.fetchall():
            kind = routine["kind"]  # PROCEDURE 或 FUNCTION
            cursor.execute(f"SHOW CREATE {kind} `{src}`.`{routine['name']}`")
            statement = cursor.fetchone()[f"Create {kind.capitalize()}"]
            cursor.execute(statement.replace(f"`{src}`.", ""))

    @staticmethod
    def _copy_triggers(cursor, src: str) -> None:
        cursor.execute(
            "SELECT TRIGGER_NAME AS name FROM information_schema.TRIGGERS "
            "WHERE TRIGGER_SCHEMA = %s ORDER BY TRIGGER_NAME",
            (src,),
        )
        for trigger in [row["name"] for row in cursor.fetchall()]:
            cursor.execute(f"SHOW CREATE TRIGGER `{src}`.`{trigger}`")
            statement = cursor.fetchone()["SQL Original Statement"]
            cursor.execute(statement.replace(f"`{src}`.", ""))

    def _create_clock(self, cursor) -> None:
        cursor.execute(
            f"""
            CREATE TABLE {CLOCK_TABLE} (
                id             TINYINT  NOT NULL            COMMENT '固定为 1：这张表只有一行',
                offset_seconds BIGINT   NOT NULL DEFAULT 0  COMMENT '推演时间比真实时间快多少秒',
                created_at     DATETIME NOT NULL            COMMENT '推演库创建时的真实时间',
                PRIMARY KEY (id),
                CONSTRAINT ck_sim_clock_single CHECK (id = 1),
                CONSTRAINT ck_sim_clock_forward CHECK (offset_seconds >= 0)
            ) COMMENT='推演时钟：只存在于推演库'
            """
        )
        cursor.execute(
            f"INSERT INTO {CLOCK_TABLE} (id, offset_seconds, created_at) VALUES (1, 0, %s)",
            (self._real.now(),),
        )


class _ServerCursor:
    """with 结束时把游标和连接一起关掉。"""

    def __init__(self, connection: pymysql.connections.Connection) -> None:
        self._connection = connection
        self._cursor = connection.cursor()

    def __enter__(self):
        return self._cursor

    def __exit__(self, *exc: object) -> None:
        self._cursor.close()
        self._connection.close()
