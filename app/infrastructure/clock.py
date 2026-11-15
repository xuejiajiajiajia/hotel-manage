"""时钟的两个实现。

    SystemClock   正常模式：服务器的系统时间
    SandboxClock  推演模式：系统时间加上推演库里记的偏移量

两者都只能读。往前拨时间是 sandbox.py 的事。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from application.clock import Clock
from application.errors import SandboxNotFound

from .db import Database, Mode

CLOCK_TABLE = "sim_clock"  # 只存在于推演库里的单行表


class SystemClock:
    """真实时间。"""

    def now(self) -> datetime:
        # 数据库的 DATETIME 只存到秒，这里也截到秒，存进去再读出来才相等
        return datetime.now().replace(microsecond=0)


class SandboxClock:
    """推演时间 = 真实时间 + 偏移量。偏移量存在推演库的 sim_clock 表里。

    所以真实时间照常流逝，推演时间也跟着走；往前拨只是把偏移量加大。
    """

    def __init__(self, db: Database, real: Clock | None = None) -> None:
        if db.mode is not Mode.SIM:
            raise ValueError("SandboxClock 只能用在推演库的连接上")
        self._db = db
        self._real = real or SystemClock()

    def offset(self) -> timedelta:
        row = self._db.query_one(f"SELECT offset_seconds FROM {CLOCK_TABLE} WHERE id = 1")
        if row is None:
            raise SandboxNotFound("推演库里没有时钟记录，请丢弃后重新创建推演")
        return timedelta(seconds=int(row["offset_seconds"]))

    def now(self) -> datetime:
        return self._real.now() + self.offset()


def clock_for(db: Database) -> Clock:
    """这个连接所在的模式该用哪个时钟。"""
    return SandboxClock(db) if db.mode is Mode.SIM else SystemClock()
