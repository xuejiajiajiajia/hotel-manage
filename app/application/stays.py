"""入住单：散客开房、记消费、续住、补押金、看账单、退房。

开房和续住交给领域层的 FrontDesk，它保证不会占掉别人订好的房。
凭预订入住在 reservations.py。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from domain.front_desk import FrontDesk
from domain.repositories import (
    GuestRepository,
    RoomRepository,
    RoomTypeRepository,
    StayRepository,
    UnitOfWork,
)
from domain.stay import Charge, Stay
from domain.values import Bill, StayStatus

from ._support import require
from .clock import FrozenClock
from .queries import StayInfo, StayQueries


@dataclass(frozen=True)
class StayDetail:
    info: StayInfo  # 显示用的信息：客人、房型、经办人等
    charges: list[Charge]  # 消费明细，按发生时间排列


class StayUseCases:
    def __init__(
        self,
        stays: StayRepository,
        rooms: RoomRepository,
        room_types: RoomTypeRepository,
        guests: GuestRepository,
        queries: StayQueries,
        front_desk: FrontDesk,
        uow: UnitOfWork,
        clock: FrozenClock,
    ) -> None:
        self._stays = stays
        self._rooms = rooms
        self._room_types = room_types
        self._guests = guests
        self._queries = queries
        self._front_desk = front_desk
        self._uow = uow
        self._clock = clock

    # ---- 看 ----

    def list_all(self, status: StayStatus | str | None = None) -> list[StayInfo]:
        return self._queries.stays(StayStatus(status) if status is not None else None)

    def detail(self, stay_id: int) -> StayDetail:
        info = require(self._queries.stay(stay_id), f"入住单 {stay_id} 不存在")
        return StayDetail(info, self._get(stay_id).charges)

    def bill(self, stay_id: int) -> Bill:
        """在住的：如果现在退房，账单是多少，不改任何数据。已退房的：结算时的账单。"""
        return self._get(stay_id).bill_at(self._clock.now())

    # ---- 开房 ----

    def open_room(
        self,
        guest_id: int,
        room_no: str,
        operator_id: int,
        expect_leave: date,
        deposit: Decimal | int | str = 0,
    ) -> int:
        """散客开房。房间不是空闲、或住店期间该房型被订满时会被拒绝。"""
        with self._uow:
            require(self._guests.get(guest_id), f"客人 {guest_id} 不存在")
            room = require(self._rooms.get(room_no), f"房间 {room_no} 不存在")
            room_type = require(self._room_types.get(room.type_id), "这间房的房型已不存在")

            stay = self._front_desk.open_room(
                room, room_type, guest_id, operator_id, self._clock.now(), expect_leave, deposit
            )

            self._rooms.save(room)
            return self._stays.add(stay)

    # ---- 住店期间 ----

    def add_charge(self, stay_id: int, item_name: str, amount: Decimal | int | str) -> int:
        """记一笔消费，时间取现在。返回这笔消费的编号。"""
        with self._uow:
            stay = self._get(stay_id)
            charge = stay.add_charge(item_name, amount, self._clock.now())
            self._stays.save(stay)
            return charge.charge_id  # type: ignore[return-value]  save 之后编号已回填

    def remove_charge(self, stay_id: int, charge_id: int) -> None:
        """撤销一笔记错的消费。"""
        with self._uow:
            stay = self._get(stay_id)
            stay.remove_charge(charge_id)
            self._stays.save(stay)

    def change_expect_leave(self, stay_id: int, expect_leave: date) -> None:
        """续住或提前离店。续住时多出的那几晚要有空余。"""
        with self._uow:
            stay = self._get(stay_id)
            room = require(self._rooms.get(stay.room_no), f"房间 {stay.room_no} 不存在")
            self._front_desk.extend_stay(stay, room, expect_leave, self._clock.today())
            self._stays.save(stay)

    def add_deposit(self, stay_id: int, amount: Decimal | int | str) -> None:
        """补交押金，累加到已交的押金上。"""
        with self._uow:
            stay = self._get(stay_id)
            stay.add_deposit(amount)
            self._stays.save(stay)

    # ---- 退房 ----

    def check_out(self, stay_id: int) -> Bill:
        """退房结算：入住单变为已退房，房间变为待清扫。返回账单。"""
        with self._uow:
            stay = self._get(stay_id)
            room = require(self._rooms.get(stay.room_no), f"房间 {stay.room_no} 不存在")

            bill = stay.check_out(self._clock.now())
            room.vacate()

            self._stays.save(stay)
            self._rooms.save(room)
            return bill

    def _get(self, stay_id: int) -> Stay:
        return require(self._stays.get(stay_id), f"入住单 {stay_id} 不存在")
