"""预订单的存取：reservation 表。

库里的 arrive_date、leave_date 两列，对应领域对象里的一个住店日期 period。
预订单不能删除，只能取消，所以没有 remove。
"""

from __future__ import annotations

from domain.errors import NotFound
from domain.reservation import Reservation
from domain.values import ReservationStatus, StayPeriod

from ..db import Database

_COLUMNS = "res_id, guest_id, type_id, arrive_date, leave_date, room_count, res_status, opened_count"


def _to_reservation(row: dict) -> Reservation:
    return Reservation(
        guest_id=row["guest_id"],
        type_id=row["type_id"],
        period=StayPeriod(row["arrive_date"], row["leave_date"]),
        room_count=row["room_count"],
        status=row["res_status"],
        opened_count=row["opened_count"],
        res_id=row["res_id"],
    )


class MySQLReservationRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def get(self, res_id: int) -> Reservation | None:
        row = self._db.query_one(f"SELECT {_COLUMNS} FROM reservation WHERE res_id = %s", (res_id,))
        return _to_reservation(row) if row else None

    def list_holding_by_type(self, type_id: int) -> list[Reservation]:
        """这个房型下所有还在留房的预订，也就是状态为「已预订」的。"""
        rows = self._db.query(
            f"SELECT {_COLUMNS} FROM reservation WHERE type_id = %s AND res_status = %s ORDER BY res_id",
            (type_id, ReservationStatus.BOOKED.value),
        )
        return [_to_reservation(row) for row in rows]

    def add(self, reservation: Reservation) -> int:
        reservation.res_id = self._db.insert(
            "INSERT INTO reservation (guest_id, type_id, arrive_date, leave_date, room_count, res_status, opened_count) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                reservation.guest_id,
                reservation.type_id,
                reservation.period.arrive,
                reservation.period.leave,
                reservation.room_count,
                reservation.status.value,
                reservation.opened_count,
            ),
        )
        return reservation.res_id

    def save(self, reservation: Reservation) -> None:
        matched = self._db.execute(
            "UPDATE reservation SET guest_id = %s, type_id = %s, arrive_date = %s, leave_date = %s, "
            "room_count = %s, res_status = %s, opened_count = %s WHERE res_id = %s",
            (
                reservation.guest_id,
                reservation.type_id,
                reservation.period.arrive,
                reservation.period.leave,
                reservation.room_count,
                reservation.status.value,
                reservation.opened_count,
                reservation.res_id,
            ),
        )
        if not matched:
            raise NotFound(f"预订单 {reservation.res_id} 不存在")
