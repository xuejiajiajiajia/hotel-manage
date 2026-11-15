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
"""

from __future__ import annotations

from datetime import date

from .errors import NoAvailability
from .repositories import ReservationRepository, RoomRepository, StayRepository
from .reservation import Reservation
from .values import StayPeriod


class Availability:
    def __init__(
        self,
        rooms: RoomRepository,
        reservations: ReservationRepository,
        stays: StayRepository,
    ) -> None:
        self._rooms = rooms
        self._reservations = reservations
        self._stays = stays

    def remaining(
        self,
        type_id: int,
        period: StayPeriod,
        today: date,
        exclude_res_id: int | None = None,
    ) -> int:
        """period 这段日期里，该房型还能再卖出几间。

        exclude_res_id：修改某张预订时，不把它自己算进“已订”。

        结果可能是负数：房间转入维修后，已有的预订可能超出可售数。
        """
        sellable = sum(1 for room in self._rooms.list_by_type(type_id) if room.is_sellable)
        reservations = [
            res
            for res in self._reservations.list_holding_by_type(type_id)
            if res.res_id != exclude_res_id
        ]
        occupancies = [
            stay.occupancy(today) for stay in self._stays.list_in_house_by_type(type_id)
        ]

        busiest = max(
            _reserved_on(night, reservations) + _occupied_on(night, occupancies)
            for night in period.each_night()
        )
        return sellable - busiest

    def ensure(
        self,
        type_id: int,
        period: StayPeriod,
        room_count: int,
        today: date,
        exclude_res_id: int | None = None,
    ) -> None:
        """不够 room_count 间就抛 NoAvailability。"""
        left = self.remaining(type_id, period, today, exclude_res_id)
        if left < room_count:
            shown = max(left, 0)
            raise NoAvailability(
                f"{period.arrive} 至 {period.leave} 该房型只剩 {shown} 间，"
                f"不够 {room_count} 间"
            )


def _reserved_on(night: date, reservations: list[Reservation]) -> int:
    """night 这一晚，这些预订一共还留着几间房。"""
    return sum(res.held_rooms for res in reservations if res.period.covers(night))


def _occupied_on(night: date, occupancies: list[StayPeriod]) -> int:
    """night 这一晚，有几间房住着人。occupancies 是各在住入住单的占房日期。"""
    return sum(1 for occupancy in occupancies if occupancy.covers(night))
