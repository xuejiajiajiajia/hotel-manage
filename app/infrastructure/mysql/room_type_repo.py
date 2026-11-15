"""房型的存取：room_type 表。"""

from __future__ import annotations

from domain.errors import NotFound
from domain.room_type import RoomType

from ..db import Database

_COLUMNS = "type_id, type_name, bed_count, max_guests, price, description"


def _to_room_type(row: dict) -> RoomType:
    return RoomType(
        name=row["type_name"],
        bed_count=row["bed_count"],
        max_guests=row["max_guests"],
        price=row["price"],
        description=row["description"],
        type_id=row["type_id"],
    )


class MySQLRoomTypeRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, type_id: int) -> RoomType | None:
        row = self._db.query_one(f"SELECT {_COLUMNS} FROM room_type WHERE type_id = %s", (type_id,))
        return _to_room_type(row) if row else None

    def list_all(self) -> list[RoomType]:
        rows = self._db.query(f"SELECT {_COLUMNS} FROM room_type ORDER BY type_id")
        return [_to_room_type(row) for row in rows]

    def add(self, room_type: RoomType) -> int:
        room_type.type_id = self._db.insert(
            "INSERT INTO room_type (type_name, bed_count, max_guests, price, description) "
            "VALUES (%s, %s, %s, %s, %s)",
            (room_type.name, room_type.bed_count, room_type.max_guests, room_type.price, room_type.description),
        )
        return room_type.type_id

    def save(self, room_type: RoomType) -> None:
        matched = self._db.execute(
            "UPDATE room_type SET type_name = %s, bed_count = %s, max_guests = %s, price = %s, description = %s "
            "WHERE type_id = %s",
            (
                room_type.name,
                room_type.bed_count,
                room_type.max_guests,
                room_type.price,
                room_type.description,
                room_type.type_id,
            ),
        )
        if not matched:
            raise NotFound(f"房型 {room_type.type_id} 不存在")

    def remove(self, type_id: int) -> None:
        if not self._db.execute("DELETE FROM room_type WHERE type_id = %s", (type_id,)):
            raise NotFound(f"房型 {type_id} 不存在")
