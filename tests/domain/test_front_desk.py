"""前台服务的测试：开房和续住都不能占掉被预订的房。"""

from datetime import date
from decimal import Decimal

import pytest

from domain.errors import InvalidState, NoAvailability, RoomNotAvailable, ValidationError
from domain.front_desk import FrontDesk
from domain.values import ReservationStatus, RoomStatus, StayStatus
from fakes import KING, NOW, TODAY, availability, default_rooms, reservation, room_types, stay

STANDARD_TYPE, KING_TYPE = room_types()
VACANT, OCCUPIED = RoomStatus.VACANT, RoomStatus.OCCUPIED


def desk(rooms, reservations=(), stays=()):
    return FrontDesk(availability(rooms, reservations, stays))


def open_room(front_desk, room, expect_leave_day, room_type=STANDARD_TYPE, deposit=500):
    return front_desk.open_room(
        room=room,
        room_type=room_type,
        guest_id=7,
        operator_id=2,
        now=NOW,
        expect_leave=date(2026, 11, expect_leave_day),
        deposit=deposit,
    )


def check_in(front_desk, res, rooms, **kwargs):
    return front_desk.check_in_reservation(
        reservation=res, rooms=rooms, room_type=STANDARD_TYPE, operator_id=2, now=NOW, **kwargs
    )


def statuses(rooms):
    return [r.status for r in rooms]


# ---- 散客开房 ----

def test_walk_in_gets_the_room_and_a_stay_with_price_snapshot():
    rooms = default_rooms()
    s = open_room(desk(rooms), rooms[0], 18)

    assert rooms[0].status is OCCUPIED
    assert s.status is StayStatus.IN_HOUSE
    assert (s.room_no, s.guest_id, s.operator_id, s.res_id) == ("301", 7, 2, None)
    assert (s.checkin_time, s.expect_leave) == (NOW, date(2026, 11, 18))
    assert (s.room_price, s.deposit) == (Decimal("288.00"), Decimal("500.00"))


def test_walk_in_cannot_take_rooms_held_by_reservations():
    # 3 间今天都空着，但 18 日起被订满
    rooms = default_rooms()
    front_desk = desk(rooms, reservations=[reservation(1, 18, 20, room_count=3)])

    with pytest.raises(NoAvailability):
        open_room(front_desk, rooms[0], 19)
    assert rooms[0].status is VACANT  # 被拒绝时房间没有被动过

    open_room(front_desk, rooms[0], 18)  # 住到 18 日离店就不冲突
    assert rooms[0].status is OCCUPIED


def test_walk_in_can_use_rooms_beyond_what_is_reserved():
    # 3 间里只订出 2 间，还能给散客 1 间
    rooms = default_rooms()
    stays = []
    front_desk = desk(rooms, reservations=[reservation(1, 16, 18, room_count=2)], stays=stays)

    stays.append(open_room(front_desk, rooms[0], 18))
    with pytest.raises(NoAvailability):
        open_room(front_desk, rooms[1], 18)  # 第二位散客就不行了
    assert rooms[1].status is VACANT


def test_room_must_be_vacant_even_when_there_is_availability():
    rooms = default_rooms()
    rooms[0].start_maintenance("空调故障")
    with pytest.raises(RoomNotAvailable):
        open_room(desk(rooms), rooms[0], 18)


def test_invalid_dates_are_rejected_before_anything_changes():
    rooms = default_rooms()
    with pytest.raises(ValidationError):
        open_room(desk(rooms), rooms[0], 16)  # 当天离店
    assert rooms[0].status is VACANT


def test_room_type_must_match_the_room():
    rooms = default_rooms()
    with pytest.raises(ValidationError):
        open_room(desk(rooms), rooms[0], 18, room_type=KING_TYPE)


# ---- 预订客人到店 ----

def test_reservation_guest_takes_all_rooms_on_a_fully_booked_night():
    rooms = default_rooms()
    res = reservation(1, 16, 18, room_count=3)
    stays = check_in(desk(rooms, reservations=[res]), res, rooms[:3], deposit=300)

    assert statuses(rooms[:3]) == [OCCUPIED] * 3
    assert [s.room_no for s in stays] == ["301", "302", "303"]
    assert all(s.res_id == 1 and s.guest_id == res.guest_id for s in stays)
    assert all(s.expect_leave == date(2026, 11, 18) for s in stays)  # 默认用预订的离店日
    assert all((s.room_price, s.deposit) == (Decimal("288.00"), Decimal("300.00")) for s in stays)
    assert (res.status, res.opened_count, res.held_rooms) == (ReservationStatus.CHECKED_IN, 3, 0)


def test_taking_fewer_rooms_releases_the_rest_for_others():
    rooms = default_rooms()
    res = reservation(1, 16, 18, room_count=3)
    stays = []
    front_desk = desk(rooms, reservations=[res], stays=stays)

    with pytest.raises(NoAvailability):
        open_room(front_desk, rooms[2], 18)  # 办入住前：3 间都被订着，散客开不了

    stays.extend(check_in(front_desk, res, rooms[:2]))  # 只要 2 间
    assert (res.opened_count, res.held_rooms) == (2, 0)

    stays.append(open_room(front_desk, rooms[2], 18))  # 释放出来的那间可以给散客了
    assert statuses(rooms[:3]) == [OCCUPIED] * 3


def test_reservation_cannot_be_used_twice():
    rooms = default_rooms()
    res = reservation(1, 16, 18, room_count=3)
    stays = []
    front_desk = desk(rooms, reservations=[res], stays=stays)
    stays.extend(check_in(front_desk, res, rooms[:1]))

    with pytest.raises(InvalidState):
        check_in(front_desk, res, rooms[1:2])  # 之后想加房要按散客办
    assert rooms[1].status is VACANT


def test_cannot_take_more_rooms_than_booked():
    rooms = default_rooms()
    res = reservation(1, 16, 18, room_count=2)
    with pytest.raises(InvalidState):
        check_in(desk(rooms, reservations=[res]), res, rooms[:3])
    assert statuses(rooms[:3]) == [VACANT] * 3
    assert res.status is ReservationStatus.BOOKED


def test_one_unavailable_room_rejects_the_whole_check_in():
    rooms = default_rooms()
    rooms[1].start_maintenance("漏水")
    res = reservation(1, 16, 18, room_count=2)
    with pytest.raises(RoomNotAvailable):
        check_in(desk(rooms, reservations=[res]), res, rooms[:2])
    assert rooms[0].status is VACANT  # 第一间没有被先开出去
    assert (res.status, res.opened_count) == (ReservationStatus.BOOKED, 0)


def test_rooms_must_be_of_the_reserved_type():
    rooms = default_rooms()
    res = reservation(1, 16, 18, room_count=2)
    with pytest.raises(InvalidState):
        check_in(desk(rooms, reservations=[res]), res, [rooms[0], rooms[3]])  # 501 是大床房
    assert rooms[0].status is VACANT

    king_res = reservation(2, 16, 18, type_id=KING)
    with pytest.raises(ValidationError):
        check_in(desk(rooms, reservations=[king_res]), king_res, [rooms[3]])  # 房型参数给错


def test_room_list_must_be_non_empty_and_unique():
    rooms = default_rooms()
    res = reservation(1, 16, 18, room_count=2)
    front_desk = desk(rooms, reservations=[res])
    with pytest.raises(ValidationError):
        check_in(front_desk, res, [])
    with pytest.raises(ValidationError):
        check_in(front_desk, res, [rooms[0], rooms[0]])
    assert rooms[0].status is VACANT


def test_reservation_cannot_be_used_outside_its_dates():
    rooms = default_rooms()
    res = reservation(1, 20, 22)  # 20 日才到
    with pytest.raises(InvalidState):
        check_in(desk(rooms, reservations=[res]), res, rooms[:1])
    assert rooms[0].status is VACANT
    assert res.status is ReservationStatus.BOOKED


def test_each_room_can_be_registered_to_a_different_guest():
    rooms = default_rooms()
    res = reservation(1, 16, 18, room_count=2)
    front_desk = desk(rooms, reservations=[res])

    with pytest.raises(ValidationError):
        check_in(front_desk, res, rooms[:2], guest_ids=[11])  # 人数和房间数对不上
    assert statuses(rooms[:2]) == [VACANT] * 2

    stays = check_in(front_desk, res, rooms[:2], guest_ids=[11, 12])
    assert [s.guest_id for s in stays] == [11, 12]


def test_staying_past_the_reservation_needs_spare_rooms():
    rooms = default_rooms()
    mine = reservation(1, 16, 18, room_count=2)
    front_desk = desk(rooms, reservations=[mine, reservation(2, 18, 20, room_count=2)])

    with pytest.raises(NoAvailability):  # 两间都多住一晚：18 日只剩 1 间
        check_in(front_desk, mine, rooms[:2], expect_leave=date(2026, 11, 19))
    assert statuses(rooms[:2]) == [VACANT] * 2
    assert mine.status is ReservationStatus.BOOKED

    stays = check_in(front_desk, mine, rooms[:1], expect_leave=date(2026, 11, 19))  # 只开 1 间就可以
    assert stays[0].expect_leave == date(2026, 11, 19)


# ---- 续住 ----

def in_house(rooms, room_no="301", expect_leave_day=18):
    """让 room_no 住进一位 16 日入住的客人。"""
    room = next(r for r in rooms if r.room_no == room_no)
    room.occupy()
    return room, stay(room_no, 16, expect_leave_day)


def test_extend_when_later_nights_are_free():
    rooms = default_rooms()
    room, s = in_house(rooms)
    desk(rooms, stays=[s]).extend_stay(s, room, date(2026, 11, 21), TODAY)
    assert s.expect_leave == date(2026, 11, 21)


def test_cannot_extend_into_nights_that_are_fully_reserved():
    rooms = default_rooms()
    room, s = in_house(rooms)
    # 18、19 两晚 3 间全被订走，这位客人续住就超了
    front_desk = desk(rooms, reservations=[reservation(1, 18, 20, room_count=3)], stays=[s])

    with pytest.raises(NoAvailability):
        front_desk.extend_stay(s, room, date(2026, 11, 19), TODAY)
    assert s.expect_leave == date(2026, 11, 18)  # 没有被改动


def test_extend_only_checks_the_added_nights():
    rooms = default_rooms()
    room, s = in_house(rooms)
    # 16、17 两晚已经满了（这位客人 1 间 + 预订 2 间），但他本来就住着；
    # 新增的 18 日那晚是空的，所以可以续
    front_desk = desk(rooms, reservations=[reservation(1, 16, 18, room_count=2)], stays=[s])
    front_desk.extend_stay(s, room, date(2026, 11, 19), TODAY)
    assert s.expect_leave == date(2026, 11, 19)


def test_leaving_earlier_needs_no_availability():
    rooms = default_rooms()
    room, s = in_house(rooms, expect_leave_day=20)
    front_desk = desk(rooms, reservations=[reservation(1, 16, 22, room_count=3)], stays=[s])
    front_desk.extend_stay(s, room, date(2026, 11, 18), TODAY)
    assert s.expect_leave == date(2026, 11, 18)


def test_checked_out_stay_cannot_be_extended():
    rooms = default_rooms()
    room, s = in_house(rooms)
    s.check_out(NOW)
    with pytest.raises(InvalidState):
        desk(rooms).extend_stay(s, room, date(2026, 11, 21), TODAY)


def test_extend_requires_the_stays_own_room():
    rooms = default_rooms()
    _, s = in_house(rooms)
    with pytest.raises(ValidationError):
        desk(rooms, stays=[s]).extend_stay(s, rooms[1], date(2026, 11, 20), TODAY)
