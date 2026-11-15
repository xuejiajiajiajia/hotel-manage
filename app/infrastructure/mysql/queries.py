"""只读查询的 MySQL 实现，对应 application/queries.py 里的接口。

数据库的三个视图在这里使用：

    v_room_status  客房列表、房态图
    v_occupancy    全店房态统计
    v_revenue      营收

和仓储一样，连接由外部传入，这里不自己连库。所有 SQL 参数化。
这里只查不改，也不调用 NOW()：查询结果不依赖“现在是什么时间”。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from application.queries import (
    GuestInfo,
    Occupancy,
    ReservationInfo,
    RevenueItem,
    RoomInfo,
    RoomTypeInfo,
    StayInfo,
    UserInfo,
)
from domain.values import (
    Gender,
    MemberLevel,
    ReservationStatus,
    Role,
    RoomStatus,
    StayStatus,
)

from ..db import Database


class MySQLRoomQueries:
    def __init__(self, db: Database) -> None:
        self._db = db

    def room_types(self) -> list[RoomTypeInfo]:
        rows = self._db.query(
            "SELECT t.type_id, t.type_name, t.bed_count, t.max_guests, t.price, t.description, "
            "       COUNT(r.room_no) AS room_count "
            "FROM room_type t LEFT JOIN room r ON r.type_id = t.type_id "
            "GROUP BY t.type_id, t.type_name, t.bed_count, t.max_guests, t.price, t.description "
            "ORDER BY t.type_id"
        )
        return [
            RoomTypeInfo(
                type_id=row["type_id"],
                name=row["type_name"],
                bed_count=row["bed_count"],
                max_guests=row["max_guests"],
                price=row["price"],
                description=row["description"],
                room_count=row["room_count"],
            )
            for row in rows
        ]

    def rooms(self) -> list[RoomInfo]:
        # 房号、楼层、房型名、单价、状态、备注来自视图 v_room_status；
        # 房型编号和在住客人的信息视图里没有，另外连表取。
        rows = self._db.query(
            "SELECT v.`房号` AS room_no, v.`楼层` AS floor_no, r.type_id, v.`房型` AS type_name, "
            "       v.`单价` AS price, v.`状态` AS room_status, v.`备注` AS note, "
            "       c.checkin_id, g.guest_name, c.expect_leave "
            "FROM v_room_status v "
            "JOIN room r ON r.room_no = v.`房号` "
            "LEFT JOIN check_in c ON c.room_no = v.`房号` AND c.ci_status = %s "
            "LEFT JOIN guest g ON g.guest_id = c.guest_id "
            "ORDER BY v.`楼层`, v.`房号`",
            (StayStatus.IN_HOUSE.value,),
        )
        return [
            RoomInfo(
                room_no=row["room_no"],
                floor_no=row["floor_no"],
                type_id=row["type_id"],
                type_name=row["type_name"],
                price=row["price"],
                status=RoomStatus(row["room_status"]),
                note=row["note"],
                stay_id=row["checkin_id"],
                guest_name=row["guest_name"],
                expect_leave=row["expect_leave"],
            )
            for row in rows
        ]

    def occupancy(self) -> Occupancy:
        row = self._db.query_one(
            "SELECT `总房间数` AS total, `已入住` AS occupied, `空闲` AS vacant, "
            "       `待清扫` AS dirty, `维修` AS maintenance, `入住率` AS rate "
            "FROM v_occupancy"
        )
        # 一间房都没有时，视图里的合计是 NULL
        return Occupancy(
            total=int(row["total"] or 0),
            occupied=int(row["occupied"] or 0),
            vacant=int(row["vacant"] or 0),
            dirty=int(row["dirty"] or 0),
            maintenance=int(row["maintenance"] or 0),
            rate=row["rate"] if row["rate"] is not None else Decimal("0.0"),
        )


class MySQLGuestQueries:
    def __init__(self, db: Database) -> None:
        self._db = db

    def guests(self, keyword: str | None = None) -> list[GuestInfo]:
        sql = "SELECT guest_id, guest_name, gender, phone, id_card, member_level FROM guest"
        params: tuple = ()
        keyword = (keyword or "").strip()
        if keyword:
            pattern = f"%{_escape_like(keyword)}%"
            sql += " WHERE guest_name LIKE %s OR phone LIKE %s OR id_card LIKE %s"
            params = (pattern, pattern, pattern)
        rows = self._db.query(sql + " ORDER BY guest_id", params)
        return [
            GuestInfo(
                guest_id=row["guest_id"],
                name=row["guest_name"],
                gender=Gender(row["gender"]),
                phone=row["phone"],
                id_card=row["id_card"],
                member_level=MemberLevel(row["member_level"]),
            )
            for row in rows
        ]


class MySQLUserQueries:
    def __init__(self, db: Database) -> None:
        self._db = db

    def users(self) -> list[UserInfo]:
        # 不查 password 列：列表里用不到，也就不会不小心带出去
        rows = self._db.query("SELECT user_id, account, real_name, role FROM sys_user ORDER BY user_id")
        return [
            UserInfo(
                user_id=row["user_id"],
                account=row["account"],
                real_name=row["real_name"],
                role=Role(row["role"]),
            )
            for row in rows
        ]


class MySQLReservationQueries:
    def __init__(self, db: Database) -> None:
        self._db = db

    def reservations(self, status: ReservationStatus | None = None) -> list[ReservationInfo]:
        sql = (
            "SELECT s.res_id, s.guest_id, g.guest_name, g.phone, s.type_id, t.type_name, t.price, "
            "       s.arrive_date, s.leave_date, s.room_count, s.opened_count, s.res_status "
            "FROM reservation s "
            "JOIN guest g ON g.guest_id = s.guest_id "
            "JOIN room_type t ON t.type_id = s.type_id"
        )
        params: tuple = ()
        if status is not None:
            sql += " WHERE s.res_status = %s"
            params = (ReservationStatus(status).value,)
        rows = self._db.query(sql + " ORDER BY s.arrive_date, s.res_id", params)
        return [
            ReservationInfo(
                res_id=row["res_id"],
                guest_id=row["guest_id"],
                guest_name=row["guest_name"],
                phone=row["phone"],
                type_id=row["type_id"],
                type_name=row["type_name"],
                price=row["price"],
                arrive=row["arrive_date"],
                leave=row["leave_date"],
                room_count=row["room_count"],
                opened_count=row["opened_count"],
                status=ReservationStatus(row["res_status"]),
            )
            for row in rows
        ]


_STAY_SELECT = (
    "SELECT c.checkin_id, c.guest_id, g.guest_name, g.phone, g.member_level, c.room_no, "
    "       r.type_id, t.type_name, c.room_price, c.res_id, c.user_id, u.real_name AS operator_name, "
    "       c.checkin_time, c.expect_leave, c.actual_leave, c.deposit, c.ci_status, "
    "       IFNULL(x.charges_total, 0) AS charges_total "
    "FROM check_in c "
    "JOIN guest g ON g.guest_id = c.guest_id "
    "JOIN room r ON r.room_no = c.room_no "
    "JOIN room_type t ON t.type_id = r.type_id "
    "JOIN sys_user u ON u.user_id = c.user_id "
    # 先按入住单把消费汇总好再连接，免得一张入住单因为有几笔消费而变成几行
    "LEFT JOIN (SELECT checkin_id, SUM(amount) AS charges_total FROM charge GROUP BY checkin_id) x "
    "       ON x.checkin_id = c.checkin_id"
)


def _to_stay_info(row: dict) -> StayInfo:
    return StayInfo(
        stay_id=row["checkin_id"],
        guest_id=row["guest_id"],
        guest_name=row["guest_name"],
        phone=row["phone"],
        member_level=MemberLevel(row["member_level"]),
        room_no=row["room_no"],
        type_id=row["type_id"],
        type_name=row["type_name"],
        room_price=row["room_price"],
        res_id=row["res_id"],
        operator_id=row["user_id"],
        operator_name=row["operator_name"],
        checkin_time=row["checkin_time"],
        expect_leave=row["expect_leave"],
        actual_leave=row["actual_leave"],
        deposit=row["deposit"],
        charges_total=row["charges_total"],
        status=StayStatus(row["ci_status"]),
    )


class MySQLStayQueries:
    def __init__(self, db: Database) -> None:
        self._db = db

    def stays(self, status: StayStatus | None = None) -> list[StayInfo]:
        sql, params = _STAY_SELECT, ()
        if status is not None:
            sql += " WHERE c.ci_status = %s"
            params = (StayStatus(status).value,)
        rows = self._db.query(sql + " ORDER BY c.checkin_time DESC, c.checkin_id DESC", params)
        return [_to_stay_info(row) for row in rows]

    def stay(self, stay_id: int) -> StayInfo | None:
        row = self._db.query_one(_STAY_SELECT + " WHERE c.checkin_id = %s", (stay_id,))
        return _to_stay_info(row) if row else None


class MySQLReportQueries:
    def __init__(self, db: Database) -> None:
        self._db = db

    def revenue(self, date_from: date, date_to: date) -> list[RevenueItem]:
        # 金额和晚数都取自视图 v_revenue，它只包含已退房的入住单；
        # 房型编号视图里没有，另外连表取。
        rows = self._db.query(
            "SELECT v.`入住单号` AS stay_id, v.`房号` AS room_no, v.`客人` AS guest_name, r.type_id, "
            "       v.`房型` AS type_name, v.`入住时间` AS checkin_time, v.`离店时间` AS checkout_time, "
            "       v.`单价` AS room_price, v.`晚数` AS nights, v.`房费` AS room_fee, "
            "       v.`消费` AS charges, v.`合计` AS total "
            "FROM v_revenue v JOIN room r ON r.room_no = v.`房号` "
            "WHERE DATE(v.`离店时间`) BETWEEN %s AND %s "
            "ORDER BY v.`离店时间`, v.`入住单号`",
            (date_from, date_to),
        )
        return [
            RevenueItem(
                stay_id=row["stay_id"],
                room_no=row["room_no"],
                guest_name=row["guest_name"],
                type_id=row["type_id"],
                type_name=row["type_name"],
                checkin_time=row["checkin_time"],
                checkout_time=row["checkout_time"],
                room_price=row["room_price"],
                nights=int(row["nights"]),
                room_fee=row["room_fee"],
                charges=row["charges"],
                total=row["total"],
            )
            for row in rows
        ]


def _escape_like(text: str) -> str:
    """让 % 和 _ 在 LIKE 里按字面匹配，而不是当通配符。"""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
