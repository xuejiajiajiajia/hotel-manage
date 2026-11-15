"""预订：新建、修改、取消、标记未到、办理入住。

新建和修改都要先问可用性：这个房型这几晚还够不够。
办理入住交给领域层的 FrontDesk，一次开出这次要的所有房间。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from domain.availability import Availability
from domain.front_desk import FrontDesk
from domain.repositories import (
    GuestRepository,
    ReservationRepository,
    RoomRepository,
    RoomTypeRepository,
    StayRepository,
    UnitOfWork,
)
from domain.reservation import Reservation
from domain.values import ReservationStatus, StayPeriod

from ._support import require
from .clock import FrozenClock
from .queries import ReservationInfo, ReservationQueries


@dataclass(frozen=True)
class CheckInResult:
    stay_ids: list[int]  # 每间房一张入住单，顺序和所选房间一致
    released: int  # 订了没用上、被释放的间数


class ReservationUseCases:
    def __init__(
        self,
        reservations: ReservationRepository,
        guests: GuestRepository,
        room_types: RoomTypeRepository,
        rooms: RoomRepository,
        stays: StayRepository,
        queries: ReservationQueries,
        availability: Availability,
        front_desk: FrontDesk,
        uow: UnitOfWork,
        clock: FrozenClock,
    ) -> None:
        self._reservations = reservations
        self._guests = guests
        self._room_types = room_types
        self._rooms = rooms
        self._stays = stays
        self._queries = queries
        self._availability = availability
        self._front_desk = front_desk
        self._uow = uow
        self._clock = clock

    def list_all(self, status: ReservationStatus | str | None = None) -> list[ReservationInfo]:
        return self._queries.reservations(ReservationStatus(status) if status is not None else None)

    def create(self, guest_id: int, type_id: int, arrive: date, leave: date, room_count: int = 1) -> int:
        """新建预订。房量不够时抛 NoAvailability，并指出是哪一晚。"""
        today = self._clock.today()
        with self._uow:
            require(self._guests.get(guest_id), f"客人 {guest_id} 不存在")
            require(self._room_types.get(type_id), f"房型 {type_id} 不存在")
            reservation = Reservation.book(guest_id, type_id, StayPeriod(arrive, leave), room_count, today)
            self._availability.ensure(type_id, reservation.period, room_count, today)
            return self._reservations.add(reservation)

    def reschedule(self, res_id: int, arrive: date, leave: date, room_count: int) -> None:
        """改日期或间数。只有「已预订」可以改；改完要重新看房量够不够。"""
        today = self._clock.today()
        with self._uow:
            reservation = self._get(res_id)
            reservation.reschedule(StayPeriod(arrive, leave), room_count, today)
            # 这张预订自己原来占着的房不算在“已订”里
            self._availability.ensure(
                reservation.type_id, reservation.period, room_count, today, exclude_res_id=res_id
            )
            self._reservations.save(reservation)

    def cancel(self, res_id: int) -> None:
        with self._uow:
            reservation = self._get(res_id)
            reservation.cancel()
            self._reservations.save(reservation)

    def mark_no_show(self, res_id: int) -> None:
        """客人没来。抵店日当天起才能标记。"""
        with self._uow:
            reservation = self._get(res_id)
            reservation.mark_no_show(self._clock.today())
            self._reservations.save(reservation)

    def check_in(
        self,
        res_id: int,
        room_nos: Sequence[str],
        operator_id: int,
        expect_leave: date | None = None,
        deposit: Decimal | int | str = 0,
        guest_ids: Sequence[int] | None = None,
    ) -> CheckInResult:
        """预订客人到店：一次开出 room_nos 里的所有房间。

        开的间数可以少于预订的间数，没用上的当场释放，之后不能再凭这张预订开房。
        只要有一间不满足条件，整次入住都不办理。
        """
        with self._uow:
            reservation = self._get(res_id)
            room_type = require(self._room_types.get(reservation.type_id), "预订的房型已不存在")
            rooms = [require(self._rooms.get(room_no), f"房间 {room_no} 不存在") for room_no in room_nos]

            stays = self._front_desk.check_in_reservation(
                reservation,
                rooms,
                room_type,
                operator_id,
                self._clock.now(),
                expect_leave=expect_leave,
                deposit=deposit,
                guest_ids=guest_ids,
            )

            for room in rooms:
                self._rooms.save(room)
            self._reservations.save(reservation)
            stay_ids = [self._stays.add(stay) for stay in stays]
            return CheckInResult(stay_ids, reservation.room_count - reservation.opened_count)

    def _get(self, res_id: int) -> Reservation:
        return require(self._reservations.get(res_id), f"预订单 {res_id} 不存在")
