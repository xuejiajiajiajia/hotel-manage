"""只读查询：列表页、房态图、报表需要的数据，以及取得它们的接口。

和仓储的分工：

    仓储（domain/repositories.py）  为“改数据”服务。取出完整的领域对象，
                                   调用它的方法，再存回去。
    查询（本文件）                  为“看数据”服务。一次查出页面要显示的
                                   信息，常常跨几张表（入住单 + 客人姓名 +
                                   房型名），不还原成领域对象。

这里只定义“需要什么”：返回的数据结构和查询接口。怎么查是基础设施层的事
（infrastructure/mysql/queries.py），那里会用到数据库的三个视图。

这些结构是普通的 Python 对象：金额是 Decimal，日期是 date / datetime，状态是
领域层的枚举，字段按领域层的叫法命名（stay_id、status）。它们和 HTTP、JSON
无关；怎么变成接口的返回值是 API 层的事。

查询只读，不做业务判断，也不需要知道“现在是什么时间”。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol

from domain.values import (
    Gender,
    MemberLevel,
    ReservationStatus,
    Role,
    RoomStatus,
    StayStatus,
)


# ------------------------------------------------------------
# 返回的数据结构
# ------------------------------------------------------------

@dataclass(frozen=True)
class RoomTypeInfo:
    type_id: int
    name: str
    bed_count: int
    max_guests: int
    price: Decimal
    description: str | None
    room_count: int  # 属于这个房型的客房数


@dataclass(frozen=True)
class RoomInfo:
    """一间房，连同它的房型；有人住着时带上是谁、住到哪天。"""

    room_no: str
    floor_no: int
    type_id: int
    type_name: str
    price: Decimal  # 房型的当前价格
    status: RoomStatus
    note: str | None
    stay_id: int | None  # 以下三项只有住着人的房间才有
    guest_name: str | None
    expect_leave: date | None


@dataclass(frozen=True)
class Occupancy:
    """全店房态的统计。"""

    total: int
    occupied: int
    vacant: int
    dirty: int
    maintenance: int
    rate: Decimal  # 入住率，百分数，如 40.0 表示 40%


@dataclass(frozen=True)
class GuestInfo:
    guest_id: int
    name: str
    gender: Gender
    phone: str
    id_card: str | None
    member_level: MemberLevel


@dataclass(frozen=True)
class UserInfo:
    """操作员。不含密码。"""

    user_id: int
    account: str
    real_name: str
    role: Role


@dataclass(frozen=True)
class ReservationInfo:
    res_id: int
    guest_id: int
    guest_name: str
    phone: str
    type_id: int
    type_name: str
    price: Decimal  # 房型的当前价格
    arrive: date
    leave: date
    room_count: int
    opened_count: int
    status: ReservationStatus


@dataclass(frozen=True)
class StayInfo:
    stay_id: int
    guest_id: int
    guest_name: str
    phone: str
    member_level: MemberLevel
    room_no: str
    type_id: int
    type_name: str
    room_price: Decimal  # 开房时的房价
    res_id: int | None  # 来自哪张预订单；散客为 None
    operator_id: int
    operator_name: str
    checkin_time: datetime
    expect_leave: date
    actual_leave: datetime | None
    deposit: Decimal
    charges_total: Decimal  # 各笔消费之和
    status: StayStatus


@dataclass(frozen=True)
class RevenueItem:
    """一张已退房的入住单带来的收入。"""

    stay_id: int
    room_no: str
    guest_name: str
    type_id: int
    type_name: str
    checkin_time: datetime
    checkout_time: datetime
    room_price: Decimal
    nights: int
    room_fee: Decimal
    charges: Decimal
    total: Decimal


# ------------------------------------------------------------
# 查询接口
# ------------------------------------------------------------

class RoomQueries(Protocol):
    def room_types(self) -> list[RoomTypeInfo]:
        """所有房型，各带客房数。按房型编号排列。"""
        ...

    def rooms(self) -> list[RoomInfo]:
        """所有客房。按楼层、房号排列。"""
        ...

    def occupancy(self) -> Occupancy: ...


class GuestQueries(Protocol):
    def guests(self, keyword: str | None = None) -> list[GuestInfo]:
        """客人列表，按编号排列。keyword 在姓名、电话、证件号里模糊查找；不给则全部。"""
        ...


class UserQueries(Protocol):
    def users(self) -> list[UserInfo]:
        """所有操作员，按编号排列。"""
        ...


class ReservationQueries(Protocol):
    def reservations(self, status: ReservationStatus | None = None) -> list[ReservationInfo]:
        """预订列表，按抵店日从早到晚排列。status 不给则全部。"""
        ...


class StayQueries(Protocol):
    def stays(self, status: StayStatus | None = None) -> list[StayInfo]:
        """入住单列表，按入住时间从新到旧排列。status 不给则全部。"""
        ...

    def stay(self, stay_id: int) -> StayInfo | None:
        """一张入住单的显示信息；不存在返回 None。消费明细要另从仓储取入住单。"""
        ...


class ReportQueries(Protocol):
    def revenue(self, date_from: date, date_to: date) -> list[RevenueItem]:
        """退房日期在 date_from 到 date_to 之间（两头都算）的入住单的收入，按退房时间排列。

        只有已退房的入住单才算收入。
        """
        ...
