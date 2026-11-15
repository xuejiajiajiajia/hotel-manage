"""领域服务：某个房型在某段日期里还剩几间可以卖。

这条规则要同时看客房、预订、入住单三个聚合，放在其中任何一个里都不合适，
所以单独成一个服务。它只依赖仓储接口。

规则是逐晚算的：

    某一晚的剩余 = 可售房数（不含维修中的）
                 - 当晚还留着房的预订所占的间数
                 - 当晚住着人的房间数

    一段日期的剩余 = 其中最紧张的那一晚的剩余

之所以要逐晚算，而不是把这段日期里碰到的预订全加起来：两张互不重叠的预订
可以先后用同一间房。共 2 间房，A 订 20 日一晚，B 订 22 日一晚，C 想住 20 到
23 日：每一晚都只被占 1 间，C 订得下；全加起来会得出 0 间而错误地拒绝。

对外的几个方法各回答一个问题：

    nightly             这个房型在这段日期里，每一晚的可售 / 已订 / 在住 / 剩余
    remaining           这个房型在这段日期里还能卖几间
    remaining_by_type   所有房型在这段日期里各还能卖几间
    ensure              预订用：不够就报错
    ensure_can_open     开房、续住用：住进去会不会占掉别人订好的房
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .errors import NoAvailability
from .repositories import (
    ReservationRepository,
    RoomRepository,
    RoomTypeRepository,
    StayRepository,
)
from .reservation import Reservation
from .values import StayPeriod


@dataclass(frozen=True)
class NightAvailability:
    """某个房型在某一晚的房量。"""

    night: date
    sellable: int  # 可售房数，不含维修中的
    reserved: int  # 预订还留着的间数
    occupied: int  # 住着人的间数

    @property
    def remaining(self) -> int:
        """还能卖几间。可能为负：房间转入维修后，已有的预订可能超出可售数。"""
        return self.sellable - self.reserved - self.occupied


class Availability:
    def __init__(
        self,
        rooms: RoomRepository,
        reservations: ReservationRepository,
        stays: StayRepository,
        room_types: RoomTypeRepository,
    ) -> None:
        self._rooms = rooms
        self._reservations = reservations
        self._stays = stays
        self._room_types = room_types

    # ---- 查询 ----

    def nightly(
        self,
        type_id: int,
        period: StayPeriod,
        today: date,
        exclude_res_id: int | None = None,
    ) -> list[NightAvailability]:
        """period 里每一晚的房量，按日期先后排列。

        exclude_res_id：修改某张预订时，不把它自己算进“已订”。
        """
        sellable = sum(1 for room in self._rooms.list_by_type(type_id) if room.is_sellable)
        holds = [
            (res.period, res.held_rooms)
            for res in self._reservations.list_holding_by_type(type_id)
            if res.res_id != exclude_res_id
        ]
        occupancies = [
            stay.occupancy(today) for stay in self._stays.list_in_house_by_type(type_id)
        ]
        return [
            NightAvailability(
                night=night,
                sellable=sellable,
                reserved=sum(count for held_period, count in holds if held_period.covers(night)),
                occupied=sum(1 for occupancy in occupancies if occupancy.covers(night)),
            )
            for night in period.each_night()
        ]

    def remaining(
        self,
        type_id: int,
        period: StayPeriod,
        today: date,
        exclude_res_id: int | None = None,
    ) -> int:
        """period 这段日期里，该房型还能再卖出几间：取最紧张的那一晚。"""
        return _tightest(self.nightly(type_id, period, today, exclude_res_id)).remaining

    def remaining_by_type(
        self, period: StayPeriod, today: date, exclude_res_id: int | None = None
    ) -> dict[int, int]:
        """所有房型在 period 里各还能卖几间。键是房型编号。

        exclude_res_id：修改某张预订时，不把它自己算进“已订”。
        """
        return {
            room_type.type_id: self.remaining(room_type.type_id, period, today, exclude_res_id)
            for room_type in self._room_types.list_all()
            if room_type.type_id is not None
        }

    # ---- 校验 ----

    def ensure(
        self,
        type_id: int,
        period: StayPeriod,
        room_count: int,
        today: date,
        exclude_res_id: int | None = None,
    ) -> None:
        """新建或修改预订时用：不够 room_count 间就抛 NoAvailability。"""
        tightest = _tightest(self.nightly(type_id, period, today, exclude_res_id))
        if tightest.remaining < room_count:
            raise NoAvailability(
                f"该房型 {tightest.night} 当晚只剩 {max(tightest.remaining, 0)} 间，"
                f"不够 {room_count} 间"
            )

    def ensure_can_open(
        self,
        type_id: int,
        period: StayPeriod,
        room_count: int,
        today: date,
        reservation: Reservation | None = None,
    ) -> None:
        """开房、续住时用：再住进 room_count 间这个房型的房，会不会占掉别人订好的房。

        散客（reservation 为 None）要求 period 里每一晚都至少还剩 room_count 间。
        凭预订开房时，预订日期之内的晚上不用查：客人用的是他自己订下的房，
        只是从“预订留着”变成“住着人”。超出预订日期的那几晚没有人替他留房，
        仍然要有空余。
        """
        nights = self.nightly(type_id, period, today)
        if reservation is not None:
            nights = [n for n in nights if not reservation.period.covers(n.night)]
        if not nights:
            return
        tightest = _tightest(nights)
        if tightest.remaining < room_count:
            raise NoAvailability(
                f"该房型 {tightest.night} 当晚只剩 {max(tightest.remaining, 0)} 间没被订走，"
                f"不能住到 {period.leave}"
            )


def _tightest(nights: list[NightAvailability]) -> NightAvailability:
    """剩余最少的那一晚；并列时取最早的。"""
    return min(nights, key=lambda night: night.remaining)
