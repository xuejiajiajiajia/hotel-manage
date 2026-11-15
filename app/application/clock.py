"""时钟：整个系统里唯一能回答“现在是什么时间”的地方。

规则：
    - 用例只从这里取时间，不直接调用 datetime.now()、date.today()；
    - 数据库对象不自己取时间，时间由应用传入；
    - 前端不用浏览器时间，用后端在响应里给出的时间。

时间是“酒店当地时间”，不带时区，精确到秒，全系统不做时区换算。

时钟只能读。改时间（推演时往前拨）是另一回事，由推演管理负责，
用例拿不到那个能力。
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """当前时间。不带时区，微秒为 0。"""
        ...


class FrozenClock:
    """把另一个时钟的读数固定下来：第一次读取之后，每次都返回同一个值。

    一次请求用一个：用例里所有操作共用同一个“现在”。否则一次开三间房，
    三张入住单的入住时间会差几毫秒；请求恰好跨过零点时，前后两步还会
    算成不同的日期。
    """

    def __init__(self, source: Clock) -> None:
        self._source = source
        self._now: datetime | None = None

    def now(self) -> datetime:
        if self._now is None:
            self._now = self._source.now()
        return self._now

    def today(self) -> date:
        """今天的日期。和 now() 来自同一次读取，两者一定对得上。"""
        return self.now().date()
