"""房型管理和客房管理。

增删改房型、客房只有管理员能做；报修、修好、清扫完成是前台的日常工作，
两种角色都可以。这些由 api 层把关。
"""

from __future__ import annotations

from decimal import Decimal

from domain.repositories import RoomRepository, RoomTypeRepository, UnitOfWork
from domain.room import Room
from domain.room_type import RoomType

from ._support import require
from .queries import Occupancy, RoomInfo, RoomQueries, RoomTypeInfo


class RoomTypeUseCases:
    def __init__(self, room_types: RoomTypeRepository, queries: RoomQueries, uow: UnitOfWork) -> None:
        self._room_types = room_types
        self._queries = queries
        self._uow = uow

    def list_all(self) -> list[RoomTypeInfo]:
        return self._queries.room_types()

    def create(
        self,
        name: str,
        bed_count: int,
        max_guests: int,
        price: Decimal | int | str,
        description: str | None = None,
    ) -> int:
        with self._uow:
            return self._room_types.add(RoomType(name, bed_count, max_guests, price, description))  # type: ignore[arg-type]

    def update(
        self,
        type_id: int,
        name: str,
        bed_count: int,
        max_guests: int,
        price: Decimal | int | str,
        description: str | None = None,
    ) -> None:
        """改房型，包括调价。已经开出的入住单按开房时的价格算，不受影响。"""
        with self._uow:
            room_type = require(self._room_types.get(type_id), f"房型 {type_id} 不存在")
            room_type.update(name, bed_count, max_guests, price, description)
            self._room_types.save(room_type)

    def delete(self, type_id: int) -> None:
        """还有客房或预订在用的房型删不掉（数据库外键）。"""
        with self._uow:
            self._room_types.remove(type_id)


class RoomUseCases:
    def __init__(self, rooms: RoomRepository, queries: RoomQueries, uow: UnitOfWork) -> None:
        self._rooms = rooms
        self._queries = queries
        self._uow = uow

    # ---- 看 ----

    def list_all(self) -> list[RoomInfo]:
        return self._queries.rooms()

    def occupancy(self) -> Occupancy:
        return self._queries.occupancy()

    # ---- 资料维护 ----

    def create(self, room_no: str, floor_no: int, type_id: int, note: str | None = None) -> None:
        with self._uow:
            self._rooms.add(Room(room_no, floor_no, type_id, note=note))

    def update(self, room_no: str, floor_no: int, type_id: int, note: str | None = None) -> None:
        """改楼层、房型、备注。房号不能改；有客人在住时不能换房型。"""
        with self._uow:
            room = self._get(room_no)
            room.update(floor_no, type_id, note)
            self._rooms.save(room)

    def delete(self, room_no: str) -> None:
        """有客人在住的不能删；有过入住记录的也删不掉（数据库外键）。"""
        with self._uow:
            self._get(room_no).ensure_removable()
            self._rooms.remove(room_no)

    # ---- 房态 ----

    def mark_clean(self, room_no: str) -> None:
        """清扫完成：待清扫 → 空闲。"""
        with self._uow:
            room = self._get(room_no)
            room.mark_clean()
            self._rooms.save(room)

    def start_maintenance(self, room_no: str, note: str | None = None) -> None:
        """报修：空闲或待清扫 → 维修。"""
        with self._uow:
            room = self._get(room_no)
            room.start_maintenance(note)
            self._rooms.save(room)

    def finish_maintenance(self, room_no: str) -> None:
        """修好了：维修 → 空闲。"""
        with self._uow:
            room = self._get(room_no)
            room.finish_maintenance()
            self._rooms.save(room)

    def _get(self, room_no: str) -> Room:
        return require(self._rooms.get(room_no), f"房间 {room_no} 不存在")
