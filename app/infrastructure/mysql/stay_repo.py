"""入住单的存取：check_in 表，连同它的消费明细 charge 表。

消费明细是入住单的内部成员，不单独存取：读入住单时一并读出，保存入住单时
让库里的明细和对象里的 charges 保持一致。

列名对照：checkin_id ↔ stay_id，user_id ↔ operator_id，ci_status ↔ status。
入住单不能删除，只能退房，所以没有 remove。
"""

from __future__ import annotations

from domain.errors import NotFound
from domain.stay import Charge, Stay
from domain.values import StayStatus

from ..db import Database

_COLUMNS = (
    "c.checkin_id, c.guest_id, c.room_no, c.user_id, c.checkin_time, c.expect_leave, "
    "c.actual_leave, c.deposit, c.ci_status, c.room_price, c.res_id"
)


def _to_charge(row: dict) -> Charge:
    return Charge(
        item_name=row["item_name"],
        amount=row["amount"],
        charge_time=row["charge_time"],
        charge_id=row["charge_id"],
    )


def _to_stay(row: dict, charges: list[Charge]) -> Stay:
    return Stay(
        guest_id=row["guest_id"],
        room_no=row["room_no"],
        operator_id=row["user_id"],
        checkin_time=row["checkin_time"],
        expect_leave=row["expect_leave"],
        room_price=row["room_price"],
        deposit=row["deposit"],
        res_id=row["res_id"],
        actual_leave=row["actual_leave"],
        status=row["ci_status"],
        charges=charges,
        stay_id=row["checkin_id"],
    )


class MySQLStayRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    # ---- 读 ----

    def get(self, stay_id: int) -> Stay | None:
        """取出入住单，连同它的全部消费明细。"""
        row = self._db.query_one(f"SELECT {_COLUMNS} FROM check_in c WHERE c.checkin_id = %s", (stay_id,))
        return self._with_charges([row])[0] if row else None

    def find_in_house_by_room(self, room_no: str) -> Stay | None:
        row = self._db.query_one(
            f"SELECT {_COLUMNS} FROM check_in c WHERE c.room_no = %s AND c.ci_status = %s",
            (room_no, StayStatus.IN_HOUSE.value),
        )
        return self._with_charges([row])[0] if row else None

    def list_in_house_by_type(self, type_id: int) -> list[Stay]:
        """这个房型的房间里现在住着的所有入住单。"""
        rows = self._db.query(
            f"SELECT {_COLUMNS} FROM check_in c JOIN room r ON r.room_no = c.room_no "
            "WHERE r.type_id = %s AND c.ci_status = %s ORDER BY c.checkin_id",
            (type_id, StayStatus.IN_HOUSE.value),
        )
        return self._with_charges(rows)

    def _with_charges(self, rows: list[dict]) -> list[Stay]:
        """给一批入住单的数据行配上各自的消费明细。明细一次查出，不逐张查。"""
        if not rows:
            return []
        ids = [row["checkin_id"] for row in rows]
        placeholders = ", ".join(["%s"] * len(ids))
        charge_rows = self._db.query(
            "SELECT charge_id, checkin_id, item_name, amount, charge_time FROM charge "
            f"WHERE checkin_id IN ({placeholders}) ORDER BY charge_time, charge_id",
            tuple(ids),
        )
        by_stay: dict[int, list[Charge]] = {stay_id: [] for stay_id in ids}
        for charge_row in charge_rows:
            by_stay[charge_row["checkin_id"]].append(_to_charge(charge_row))
        return [_to_stay(row, by_stay[row["checkin_id"]]) for row in rows]

    # ---- 写 ----

    def add(self, stay: Stay) -> int:
        stay.stay_id = self._db.insert(
            "INSERT INTO check_in (guest_id, room_no, user_id, checkin_time, expect_leave, actual_leave, "
            "deposit, ci_status, room_price, res_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                stay.guest_id,
                stay.room_no,
                stay.operator_id,
                stay.checkin_time,
                stay.expect_leave,
                stay.actual_leave,
                stay.deposit,
                stay.status.value,
                stay.room_price,
                stay.res_id,
            ),
        )
        for charge in stay.charges:
            self._insert_charge(stay.stay_id, charge)
        return stay.stay_id

    def save(self, stay: Stay) -> None:
        """保存入住单本身的修改，并让库里的消费明细和 stay.charges 一致。

        入住时间、房价、客人、房间、经办人、来源预订在开房后不会变，不更新。
        调用方应把它放在事务里：入住单和明细是分几条语句写的。
        """
        matched = self._db.execute(
            "UPDATE check_in SET expect_leave = %s, actual_leave = %s, deposit = %s, ci_status = %s "
            "WHERE checkin_id = %s",
            (stay.expect_leave, stay.actual_leave, stay.deposit, stay.status.value, stay.stay_id),
        )
        if not matched:
            raise NotFound(f"入住单 {stay.stay_id} 不存在")
        self._sync_charges(stay)

    def _sync_charges(self, stay: Stay) -> None:
        """对象里没有的明细从库里删掉；还没有编号的是新记的，插入并回填编号。

        已有编号的明细不会被修改：记错了的做法是撤销后重记。
        """
        kept = [charge.charge_id for charge in stay.charges if charge.charge_id is not None]
        if kept:
            placeholders = ", ".join(["%s"] * len(kept))
            self._db.execute(
                f"DELETE FROM charge WHERE checkin_id = %s AND charge_id NOT IN ({placeholders})",
                (stay.stay_id, *kept),
            )
        else:
            self._db.execute("DELETE FROM charge WHERE checkin_id = %s", (stay.stay_id,))

        for charge in stay.charges:
            if charge.charge_id is None:
                self._insert_charge(stay.stay_id, charge)

    def _insert_charge(self, stay_id: int, charge: Charge) -> None:
        charge.charge_id = self._db.insert(
            "INSERT INTO charge (checkin_id, item_name, amount, charge_time) VALUES (%s, %s, %s, %s)",
            (stay_id, charge.item_name, charge.amount, charge.charge_time),
        )
