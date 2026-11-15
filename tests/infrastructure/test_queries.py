"""只读查询：对着演练数据核对查出来的内容。

都在一个最后回滚的事务里跑（tx）。演练数据见 sql/default_data.sql 和
sql/demo_data.sql，日期是相对导入当天的。
"""

import dataclasses
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from domain.values import (
    Gender,
    MemberLevel,
    ReservationStatus,
    Role,
    RoomStatus,
    StayStatus,
)
from infrastructure.mysql import (
    MySQLGuestQueries,
    MySQLReportQueries,
    MySQLReservationQueries,
    MySQLRoomQueries,
    MySQLRoomRepository,
    MySQLStayQueries,
    MySQLStayRepository,
    MySQLUserQueries,
)

TODAY = date.today()
NOON = datetime.combine(TODAY, datetime.min.time()).replace(hour=12)


def days(n):
    return TODAY + timedelta(days=n)


def at(day_offset, hour, minute):
    return datetime.combine(days(day_offset), datetime.min.time()).replace(hour=hour, minute=minute)


# ============================================================ 房型与客房

def test_room_types_with_room_counts(tx):
    types = MySQLRoomQueries(tx).room_types()
    assert [(t.type_id, t.name, t.room_count) for t in types] == [
        (1, "标准间", 3), (2, "大床房", 3), (3, "双床房", 2), (4, "豪华套房", 2),
    ]
    assert (types[0].bed_count, types[0].max_guests, types[0].price, types[0].description) == (
        2, 2, Decimal("288.00"), "两张1.2米单人床",
    )


def test_room_type_without_rooms_counts_zero(tx):
    tx.execute("INSERT INTO room_type (type_name, bed_count, max_guests, price) VALUES ('空房型', 1, 1, 100)")
    empty = MySQLRoomQueries(tx).room_types()[-1]
    assert (empty.name, empty.room_count, empty.description) == ("空房型", 0, None)


def test_rooms_sorted_by_floor_then_number(tx):
    rooms = MySQLRoomQueries(tx).rooms()
    assert [r.room_no for r in rooms] == ["301", "302", "303", "304", "305", "501", "502", "503", "801", "802"]
    assert len({r.room_no for r in rooms}) == 10  # 没有因为连表而重复


def test_room_carries_type_and_status(tx):
    rooms = {r.room_no: r for r in MySQLRoomQueries(tx).rooms()}
    broken = rooms["305"]
    assert (broken.floor_no, broken.type_id, broken.type_name, broken.price, broken.status, broken.note) == (
        3, 3, "双床房", Decimal("328.00"), RoomStatus.MAINTENANCE, "空调故障，报修中",
    )
    assert rooms["503"].status is RoomStatus.DIRTY
    assert rooms["301"].status is RoomStatus.VACANT


def test_only_occupied_rooms_carry_the_guest(tx):
    rooms = {r.room_no: r for r in MySQLRoomQueries(tx).rooms()}
    occupied = rooms["302"]
    assert (occupied.status, occupied.stay_id, occupied.guest_name, occupied.expect_leave) == (
        RoomStatus.OCCUPIED, 1, "张三", days(1),
    )
    # 503 住过人但已退房：不带出那位已经离开的客人
    for room_no in ("301", "503", "305"):
        assert (rooms[room_no].stay_id, rooms[room_no].guest_name, rooms[room_no].expect_leave) == (None, None, None)
    assert sorted(r.room_no for r in rooms.values() if r.stay_id) == ["302", "304", "501", "802"]


def test_occupancy(tx):
    occupancy = MySQLRoomQueries(tx).occupancy()
    assert dataclasses.astuple(occupancy) == (10, 4, 4, 1, 1, Decimal("40.0"))


def test_occupancy_follows_room_status(tx):
    room = MySQLRoomRepository(tx).get("301")
    room.occupy()
    MySQLRoomRepository(tx).save(room)
    occupancy = MySQLRoomQueries(tx).occupancy()
    assert (occupancy.occupied, occupancy.vacant, occupancy.rate) == (5, 3, Decimal("50.0"))


# ============================================================ 客人

def test_guests_all(tx):
    guests = MySQLGuestQueries(tx).guests()
    assert [g.guest_id for g in guests] == [1, 2, 3, 4, 5, 6, 7, 8]
    first, last = guests[0], guests[-1]
    assert (first.name, first.gender, first.phone, first.id_card, first.member_level) == (
        "张三", Gender.MALE, "13800000001", "440101199001011234", MemberLevel.GOLD,
    )
    assert (last.name, last.id_card) == ("John Smith", None)


@pytest.mark.parametrize(
    "keyword,expected",
    [
        ("张", [1]),  # 姓名
        ("smith", [8]),  # 不分大小写
        ("1390000", [8]),  # 电话
        ("13800000", [1, 2, 3, 4, 5, 6, 7]),
        ("199303", [3]),  # 证件号
        ("  张  ", [1]),  # 首尾空格不算
        ("查无此人", []),
        ("", [1, 2, 3, 4, 5, 6, 7, 8]),
        ("   ", [1, 2, 3, 4, 5, 6, 7, 8]),
        (None, [1, 2, 3, 4, 5, 6, 7, 8]),
    ],
)
def test_guests_keyword(tx, keyword, expected):
    assert [g.guest_id for g in MySQLGuestQueries(tx).guests(keyword)] == expected


@pytest.mark.parametrize("keyword", ["%", "_", "1%1", "\\"])
def test_guest_keyword_wildcards_are_literal(tx, keyword):
    # % 和 _ 按字面查找，不是通配符：演练数据里没有含这些字符的客人
    assert MySQLGuestQueries(tx).guests(keyword) == []


def test_guest_keyword_finds_a_literal_percent(tx):
    tx.execute("INSERT INTO guest (guest_name, gender, phone) VALUES ('100%先生', '男', '13000000000')")
    assert [g.name for g in MySQLGuestQueries(tx).guests("0%先")] == ["100%先生"]


# ============================================================ 操作员

def test_users_without_passwords(tx):
    users = MySQLUserQueries(tx).users()
    assert [(u.user_id, u.account, u.real_name, u.role) for u in users] == [
        (1, "admin", "系统管理员", Role.ADMIN),
        (2, "front01", "前台小王", Role.FRONT_DESK),
        (3, "front02", "前台小李", Role.FRONT_DESK),
    ]
    assert not any("password" in f.name for f in dataclasses.fields(users[0]))


# ============================================================ 预订

def test_reservations_sorted_by_arrival(tx):
    reservations = MySQLReservationQueries(tx).reservations()
    assert [(r.res_id, r.arrive) for r in reservations] == [
        (4, days(-6)), (1, TODAY), (2, days(2)), (3, days(9)),
    ]


def test_reservation_carries_guest_and_type(tx):
    first = next(r for r in MySQLReservationQueries(tx).reservations() if r.res_id == 1)
    assert dataclasses.astuple(first) == (
        1, 3, "王五", "13800000003", 1, "标准间", Decimal("288.00"),
        TODAY, days(2), 2, 0, ReservationStatus.BOOKED,
    )


def test_reservations_by_status(tx):
    queries = MySQLReservationQueries(tx)
    assert [r.res_id for r in queries.reservations(ReservationStatus.BOOKED)] == [1, 2, 3]
    assert [r.res_id for r in queries.reservations(ReservationStatus.CANCELLED)] == [4]
    assert queries.reservations(ReservationStatus.NO_SHOW) == []
    assert [r.res_id for r in queries.reservations("已取消")] == [4]  # 也接受数据库里的取值


# ============================================================ 入住单

def test_stays_newest_first(tx):
    stays = MySQLStayQueries(tx).stays()
    assert [(s.stay_id, s.checkin_time) for s in stays] == [
        (2, at(-1, 9, 10)),
        (1, at(-2, 14, 20)),
        (4, at(-3, 20, 30)),
        (5, at(-3, 15, 0)),
        (3, at(-4, 18, 0)),
    ]


def test_stay_carries_guest_room_type_operator_and_charges(tx):
    first = MySQLStayQueries(tx).stay(1)
    assert dataclasses.astuple(first) == (
        1, 1, "张三", "13800000001", MemberLevel.GOLD, "302", 1, "标准间", Decimal("288.00"),
        None, 2, "前台小王", at(-2, 14, 20), days(1), None, Decimal("500.00"), Decimal("35.00"),
        StayStatus.IN_HOUSE,
    )


def test_stay_charges_total_per_stay(tx):
    totals = {s.stay_id: s.charges_total for s in MySQLStayQueries(tx).stays()}
    assert totals == {
        1: Decimal("35.00"), 2: Decimal("88.00"), 3: Decimal("245.00"), 4: Decimal("168.00"), 5: Decimal("145.00"),
    }


def test_stay_without_charges_totals_zero_and_appears_once(tx):
    repo = MySQLStayRepository(tx)
    stay = repo.get(1)
    for charge in list(stay.charges):
        stay.remove_charge(charge.charge_id)
    repo.save(stay)

    stays = MySQLStayQueries(tx).stays()
    assert [s.stay_id for s in stays].count(1) == 1
    assert next(s for s in stays if s.stay_id == 1).charges_total == Decimal("0.00")
    assert len(stays) == 5  # 有几笔消费的入住单也只占一行


def test_stays_by_status(tx):
    queries = MySQLStayQueries(tx)
    assert [s.stay_id for s in queries.stays(StayStatus.IN_HOUSE)] == [2, 1, 4, 3]
    checked_out = queries.stays(StayStatus.CHECKED_OUT)
    assert [s.stay_id for s in checked_out] == [5]
    assert checked_out[0].actual_leave == at(-1, 11, 30)


def test_single_stay_lookup(tx):
    queries = MySQLStayQueries(tx)
    assert queries.stay(5).status is StayStatus.CHECKED_OUT
    assert queries.stay(999) is None
    assert queries.stay(3) == next(s for s in queries.stays() if s.stay_id == 3)  # 和列表里是同一份


def test_stay_shows_reservation_it_came_from(tx):
    from domain.stay import Stay

    stay_id = MySQLStayRepository(tx).add(Stay.open(3, "301", 2, NOON, days(2), 288, res_id=1))
    assert MySQLStayQueries(tx).stay(stay_id).res_id == 1


# ============================================================ 营收

def test_revenue_of_a_checked_out_stay(tx):
    items = MySQLReportQueries(tx).revenue(days(-7), TODAY)
    assert len(items) == 1
    assert dataclasses.astuple(items[0]) == (
        5, "503", "王五", 2, "大床房", at(-3, 15, 0), at(-1, 11, 30),
        Decimal("358.00"), 2, Decimal("716.00"), Decimal("145.00"), Decimal("861.00"),
    )


def test_revenue_date_range_includes_both_ends(tx):
    queries = MySQLReportQueries(tx)
    yesterday = days(-1)  # 5 号单昨天 11:30 退房
    assert [i.stay_id for i in queries.revenue(yesterday, yesterday)] == [5]
    assert [i.stay_id for i in queries.revenue(days(-3), yesterday)] == [5]
    assert [i.stay_id for i in queries.revenue(yesterday, days(3))] == [5]
    assert queries.revenue(days(-3), days(-2)) == []
    assert queries.revenue(TODAY, days(3)) == []


def test_revenue_leaves_out_guests_still_in_house(tx):
    # 在住的 4 张单都不算收入，哪怕日期范围很大
    assert [i.stay_id for i in MySQLReportQueries(tx).revenue(days(-30), days(30))] == [5]


def test_checking_out_adds_to_revenue(tx):
    stays, rooms = MySQLStayRepository(tx), MySQLRoomRepository(tx)
    stay = stays.get(2)  # 304：昨天入住，房价 328，消费 88
    bill = stay.check_out(NOON)
    stays.save(stay)
    room = rooms.get("304")
    room.vacate()
    rooms.save(room)

    items = MySQLReportQueries(tx).revenue(days(-1), TODAY)
    assert [i.stay_id for i in items] == [5, 2]  # 按退房时间排列
    today_item = items[1]
    # 视图算出的数字和领域层的账单一致
    assert (today_item.nights, today_item.room_fee, today_item.charges, today_item.total) == (
        bill.nights, bill.room_fee, bill.charges, bill.total,
    )
    assert (today_item.type_id, today_item.type_name, today_item.checkout_time) == (3, "双床房", NOON)
