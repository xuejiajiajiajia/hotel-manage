"""客人档案管理。"""

from __future__ import annotations

from domain.guest import Guest
from domain.repositories import GuestRepository, UnitOfWork
from domain.values import Gender, MemberLevel

from ._support import require
from .queries import GuestInfo, GuestQueries


class GuestUseCases:
    def __init__(self, guests: GuestRepository, queries: GuestQueries, uow: UnitOfWork) -> None:
        self._guests = guests
        self._queries = queries
        self._uow = uow

    def search(self, keyword: str | None = None) -> list[GuestInfo]:
        """keyword 在姓名、电话、证件号里模糊查找；不给则全部。"""
        return self._queries.guests(keyword)

    def create(
        self,
        name: str,
        gender: Gender | str,
        phone: str,
        id_card: str | None = None,
        member_level: MemberLevel | str = MemberLevel.NORMAL,
    ) -> int:
        with self._uow:
            return self._guests.add(Guest(name, gender, phone, id_card, member_level))  # type: ignore[arg-type]

    def update(
        self,
        guest_id: int,
        name: str,
        gender: Gender | str,
        phone: str,
        id_card: str | None = None,
        member_level: MemberLevel | str = MemberLevel.NORMAL,
    ) -> None:
        with self._uow:
            guest = require(self._guests.get(guest_id), f"客人 {guest_id} 不存在")
            guest.update(name, gender, phone, id_card, member_level)
            self._guests.save(guest)

    def delete(self, guest_id: int) -> None:
        """有预订或入住记录的客人删不掉（数据库外键）。"""
        with self._uow:
            self._guests.remove(guest_id)
