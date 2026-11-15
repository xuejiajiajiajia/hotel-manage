"""客房的存取：room 表。房号是主键，不能改。"""

from __future__ import annotations

from domain.errors import NotFound
from domain.room import Room

from ..db import Database

_COLUMNS = "room_no, floor_no, type_id, room_status, note"


def _to_room(row: dict) -> Room:
    return Room(
        room_no=row["room_no"],
        floor_no=row["floor_no"],
        type_id=row["type_id"],
        status=row["room_status"],
        note=row["note"],
    )


class MySQLRoomRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, room_no: str) -> Room | None:
        row = self._db.query_one(f"SELECT {_COLUMNS} FROM room WHERE room_no = %s", (room_no,))
        return _to_room(row) if row else None

    def list_by_type(self, type_id: int) -> list[Room]:
        rows = self._db.query(f"SELECT {_COLUMNS} FROM room WHERE type_id = %s ORDER BY room_no", (type_id,))
        return [_to_room(row) for row in rows]

    def add(self, room: Room) -> None:
        self._db.execute(
            "INSERT INTO room (room_no, floor_no, type_id, room_status, note) VALUES (%s, %s, %s, %s, %s)",
            (room.room_no, room.floor_no, room.type_id, room.status.value, room.note),
        )

    def save(self, room: Room) -> None:
        matched = self._db.execute(
            "UPDATE room SET floor_no = %s, type_id = %s, room_status = %s, note = %s WHERE room_no = %s",
            (room.floor_no, room.type_id, room.status.value, room.note, room.room_no),
        )
        if not matched:
            raise NotFound(f"房间 {room.room_no} 不存在")

    def remove(self, room_no: str) -> None:
        if not self._db.execute("DELETE FROM room WHERE room_no = %s", (room_no,)):
            raise NotFound(f"房间 {room_no} 不存在")
