"""值对象：没有编号、不可变、按值比较。

枚举的取值就是数据库里存的中文，和 initial.sql 的 CHECK 约束保持一致。
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from enum import Enum

from .errors import ValidationError

CENT = Decimal("0.01")


def money(value: Decimal | int | str | float, field: str = "金额") -> Decimal:
    """把输入规整成两位小数的金额；不是数字就报 ValidationError。"""
    try:
        # float 先转 str，避免 0.1 变成 0.1000000000000000055…
        amount = Decimal(str(value)) if isinstance(value, float) else Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(f"{field}不是有效的数字") from None
    if not amount.is_finite():
        raise ValidationError(f"{field}不是有效的数字")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


class RoomStatus(str, Enum):
    VACANT = "空闲"
    OCCUPIED = "已入住"
    DIRTY = "待清扫"
    MAINTENANCE = "维修"


class ReservationStatus(str, Enum):
    BOOKED = "已预订"
    CHECKED_IN = "已入住"
    CANCELLED = "已取消"
    NO_SHOW = "未到"


class StayStatus(str, Enum):
    IN_HOUSE = "在住"
    CHECKED_OUT = "已退房"


class Role(str, Enum):
    ADMIN = "管理员"
    FRONT_DESK = "前台"


class Gender(str, Enum):
    MALE = "男"
    FEMALE = "女"


class MemberLevel(str, Enum):
    NORMAL = "普通"
    SILVER = "银卡"
    GOLD = "金卡"


@dataclass(frozen=True)
class StayPeriod:
    """一段住店日期：抵店日（含）到离店日（不含）。

    11-20 抵、11-22 离，占用的是 20、21 两晚，22 日当天房间可以再卖。
    """

    arrive: date
    leave: date

    def __post_init__(self) -> None:
        if self.leave <= self.arrive:
            raise ValidationError("离店日期必须晚于抵店日期")

    @property
    def nights(self) -> int:
        return (self.leave - self.arrive).days

    def covers(self, night: date) -> bool:
        """night 这一晚在不在这段日期里。离店日当晚不算。"""
        return self.arrive <= night < self.leave

    def each_night(self) -> Iterator[date]:
        """依次给出占用的每一晚（用当晚的日期表示）。"""
        night = self.arrive
        while night < self.leave:
            yield night
            night += timedelta(days=1)

    def overlaps(self, other: StayPeriod) -> bool:
        """两段日期有没有共同的晚上。首尾相接（一方离店日 = 另一方抵店日）不算重叠。"""
        return self.arrive < other.leave and other.arrive < self.leave


def nights_between(checkin: datetime, leave: datetime) -> int:
    """计费晚数：按日期差算，不足一晚按一晚。

    当天入住当天退算 1 晚；14 日任意时刻入住、16 日任意时刻退算 2 晚。
    和原 sp_checkout 里的 GREATEST(DATEDIFF(离店, 入住), 1) 是同一条规则。
    """
    return max((leave.date() - checkin.date()).days, 1)


@dataclass(frozen=True)
class Bill:
    """一张入住单的账单。所有金额都由 nights、room_price、charges、deposit 推出。"""

    nights: int
    room_price: Decimal
    charges: Decimal
    deposit: Decimal

    def __post_init__(self) -> None:
        if self.nights < 1:
            raise ValidationError("计费晚数至少为 1")

    @property
    def room_fee(self) -> Decimal:
        return (self.room_price * self.nights).quantize(CENT)

    @property
    def total(self) -> Decimal:
        return self.room_fee + self.charges

    @property
    def balance(self) -> Decimal:
        """押金减去合计。正数是应退给客人的，负数是客人还要补的。"""
        return self.deposit - self.total

    @property
    def refund(self) -> Decimal:
        return max(self.balance, Decimal("0.00"))

    @property
    def amount_due(self) -> Decimal:
        return max(-self.balance, Decimal("0.00"))
