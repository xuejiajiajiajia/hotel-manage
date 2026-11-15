"""客人档案的存取：guest 表。"""

from __future__ import annotations

from domain.errors import NotFound
from domain.guest import Guest

from ..db import Database

_COLUMNS = "guest_id, id_card, guest_name, gender, phone, member_level"


def _to_guest(row: dict) -> Guest:
    return Guest(
        name=row["guest_name"],
        gender=row["gender"],
        phone=row["phone"],
        id_card=row["id_card"],
        member_level=row["member_level"],
        guest_id=row["guest_id"],
    )


class MySQLGuestRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, guest_id: int) -> Guest | None:
        row = self._db.query_one(f"SELECT {_COLUMNS} FROM guest WHERE guest_id = %s", (guest_id,))
        return _to_guest(row) if row else None

    def find_by_id_card(self, id_card: str) -> Guest | None:
        row = self._db.query_one(f"SELECT {_COLUMNS} FROM guest WHERE id_card = %s", (id_card,))
        return _to_guest(row) if row else None

    def add(self, guest: Guest) -> int:
        guest.guest_id = self._db.insert(
            "INSERT INTO guest (id_card, guest_name, gender, phone, member_level) VALUES (%s, %s, %s, %s, %s)",
            (guest.id_card, guest.name, guest.gender.value, guest.phone, guest.member_level.value),
        )
        return guest.guest_id

    def save(self, guest: Guest) -> None:
        matched = self._db.execute(
            "UPDATE guest SET id_card = %s, guest_name = %s, gender = %s, phone = %s, member_level = %s "
            "WHERE guest_id = %s",
            (guest.id_card, guest.name, guest.gender.value, guest.phone, guest.member_level.value, guest.guest_id),
        )
        if not matched:
            raise NotFound(f"客人 {guest.guest_id} 不存在")

    def remove(self, guest_id: int) -> None:
        if not self._db.execute("DELETE FROM guest WHERE guest_id = %s", (guest_id,)):
            raise NotFound(f"客人 {guest_id} 不存在")
