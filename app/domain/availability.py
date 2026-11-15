"""领域服务：某个房型在某段日期里还剩几间可以卖。

这条规则要同时看客房、预订、入住单三个聚合，放在其中任何一个里都不合适，
所以单独成一个服务。它只依赖仓储接口。

    剩余 = 可售房数（不含维修中的）
         - 日期有重叠、还在留房的预订所占的间数
         - 日期有重叠、现在住着人的房间数

已知的简化：一张订了多间的预订单，只要开出第一间就变成「已入住」，
剩下还没开的那几间不再计入“已订”。课程设计的规模下可以接受。
"""

from __future__ import annotations

from datetime import date

from .errors import NoAvailability
from .repositories import ReservationRepository, RoomRepository, StayRepository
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

        exclude_res_id：修改某张预订、或凭它开房时，不把它自己算进“已订”。
        """
        sellable = sum(1 for room in self._rooms.list_by_type(type_id) if room.is_sellable)

        reserved = sum(
            res.room_count
            for res in self._reservations.list_holding_by_type(type_id)
            if res.res_id != exclude_res_id and res.period.overlaps(period)
        )

        occupied = sum(
            1
            for stay in self._stays.list_in_house_by_type(type_id)
            if stay.occupancy(today).overlaps(period)
        )

        return sellable - reserved - occupied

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
