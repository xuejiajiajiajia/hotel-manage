"""查看房量：某段日期里各房型还剩几间，某个房型每一晚的明细。

规则本身在领域层的 Availability；这里只是带上“今天”去问它，
再配上房型的名称和价格，方便页面直接显示。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from domain.availability import Availability, NightAvailability
from domain.repositories import RoomTypeRepository
from domain.values import StayPeriod

from ._support import require
from .clock import FrozenClock


@dataclass(frozen=True)
class TypeAvailability:
    type_id: int
    type_name: str
    price: Decimal  # 房型的当前价格
    remaining: int  # 这段日期里还能卖几间；可能为负


class AvailabilityUseCases:
    def __init__(self, availability: Availability, room_types: RoomTypeRepository, clock: FrozenClock) -> None:
        self._availability = availability
        self._room_types = room_types
        self._clock = clock

    def by_type(self, arrive: date, leave: date, exclude_res_id: int | None = None) -> list[TypeAvailability]:
        """这段日期里每个房型还能卖几间，取最紧张的一晚。

        exclude_res_id：修改某张预订时传它的编号，不把它自己算进“已订”。
        """
        period = StayPeriod(arrive, leave)
        remaining = self._availability.remaining_by_type(period, self._clock.today(), exclude_res_id)
        return [
            TypeAvailability(room_type.type_id, room_type.name, room_type.price, remaining[room_type.type_id])
            for room_type in self._room_types.list_all()
            if room_type.type_id is not None
        ]

    def nightly(self, type_id: int, arrive: date, leave: date) -> list[NightAvailability]:
        """某个房型在这段日期里每一晚的可售、已订、在住、剩余。"""
        require(self._room_types.get(type_id), f"房型 {type_id} 不存在")
        return self._availability.nightly(type_id, StayPeriod(arrive, leave), self._clock.today())
