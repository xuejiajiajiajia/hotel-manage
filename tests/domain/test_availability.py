"""可用性规则的测试。仓储用内存里的假实现，不需要数据库。"""

from datetime import date, datetime

import pytest

from domain.availability import Availability
from domain.errors import NoAvailability
from domain.reservation import Reservation
from domain.room import Room
from domain.stay import Stay
from domain.values import RoomStatus, StayPeriod

TODAY = date(2026, 11, 16)
STANDARD = 1  # 房型编号


class FakeRooms:
    def __init__(self, rooms):
        self.rooms = rooms

    def list_by_type(self, type_id):
        return [r for r in self.rooms if r.type_id == type_id]


class FakeReservations:
    def __init__(self, reservations):
        self.reservations = reservations

    def list_holding_by_type(self, type_id):
        return [r for r in self.reservations if r.type_id == type_id and r.held_rooms > 0]


class FakeStays:
    def __init__(self, stays, room_types):
        self.stays = stays
        self.room_types = room_types  # 房号 -> 房型编号

    def list_in_house_by_type(self, type_id):
        return [s for s in self.stays if s.is_in_house and self.room_types[s.room_no] == type_id]


def period(arrive_day, leave_day):
    return StayPeriod(date(2026, 11, arrive_day), date(2026, 11, leave_day))


def reservation(res_id, arrive_day, leave_day, room_count=1, type_id=STANDARD):
    res = Reservation(guest_id=1, type_id=type_id, period=period(arrive_day, leave_day), room_count=room_count)
    res.res_id = res_id
    return res


def stay(room_no, checkin_day, expect_leave_day):
    return Stay.open(
        guest_id=1,
        room_no=room_no,
        operator_id=2,
        now=datetime(2026, 11, checkin_day, 14, 0),
        expect_leave=date(2026, 11, expect_leave_day),
        room_price=288,
    )


def availability(rooms=None, reservations=(), stays=()):
    # 默认：3 间标准间（301-303）+ 1 间大床房（501）
    rooms = rooms or [Room("301", 3, 1), Room("302", 3, 1), Room("303", 3, 1), Room("501", 5, 2)]
    room_types = {r.room_no: r.type_id for r in rooms}
    return Availability(FakeRooms(rooms), FakeReservations(list(reservations)), FakeStays(list(stays), room_types))


def test_all_rooms_available_when_nothing_is_booked():
    assert availability().remaining(STANDARD, period(20, 22), TODAY) == 3


def test_rooms_under_maintenance_are_not_sellable():
    rooms = [Room("301", 3, 1), Room("302", 3, 1, RoomStatus.MAINTENANCE)]
    assert availability(rooms).remaining(STANDARD, period(20, 22), TODAY) == 1


def test_overlapping_reservations_reduce_availability_by_room_count():
    a = availability(reservations=[reservation(1, 20, 22, room_count=2)])
    assert a.remaining(STANDARD, period(21, 23), TODAY) == 1


def test_back_to_back_reservations_do_not_conflict():
    a = availability(reservations=[reservation(1, 20, 22, room_count=3)])
    assert a.remaining(STANDARD, period(22, 24), TODAY) == 3
    assert a.remaining(STANDARD, period(18, 20), TODAY) == 3


def test_reservations_on_different_nights_can_share_a_room():
    # 共 2 间：A 订 20 日一晚，B 订 22 日一晚。任何一晚都只被占 1 间，
    # 所以 20 到 23 日还能再卖 1 间。把两张预订直接相加会错算成 0。
    rooms = [Room("301", 3, 1), Room("302", 3, 1)]
    a = availability(rooms, reservations=[reservation(1, 20, 21), reservation(2, 22, 23)])
    assert a.remaining(STANDARD, period(20, 23), TODAY) == 1
    a.ensure(STANDARD, period(20, 23), 1, TODAY)


def test_remaining_is_limited_by_the_busiest_night():
    # 3 间房。20 日被订 1 间，21 日被订 1+2=3 间，22 日被订 2 间
    a = availability(reservations=[reservation(1, 20, 22), reservation(2, 21, 23, room_count=2)])
    assert a.remaining(STANDARD, period(20, 21), TODAY) == 2
    assert a.remaining(STANDARD, period(21, 22), TODAY) == 0
    assert a.remaining(STANDARD, period(22, 23), TODAY) == 1
    assert a.remaining(STANDARD, period(20, 23), TODAY) == 0  # 卡在 21 日那一晚


def test_reservation_and_in_house_guest_on_different_nights_do_not_add_up():
    # 301 住到 18 日离店；另有预订 19 日起 1 间。18 到 20 日每晚最多占 1 间
    a = availability(stays=[stay("301", 15, 18)], reservations=[reservation(1, 19, 21)])
    assert a.remaining(STANDARD, period(17, 20), TODAY) == 2


def test_partially_opened_reservation_keeps_holding_the_rest():
    # 订了 3 间，今天开出 1 间（住进 301），另外 2 间仍然留着
    res = reservation(1, 16, 18, room_count=3)
    res.register_room_opened(TODAY)
    a = availability(reservations=[res], stays=[stay("301", 16, 18)])
    assert res.held_rooms == 2
    assert a.remaining(STANDARD, period(16, 18), TODAY) == 0  # 3 - 留 2 - 住 1

    res.release_unopened_rooms()
    assert a.remaining(STANDARD, period(16, 18), TODAY) == 2


def test_cancelled_reservations_release_their_rooms():
    res = reservation(1, 20, 22, room_count=3)
    res.cancel()
    assert availability(reservations=[res]).remaining(STANDARD, period(20, 22), TODAY) == 3


def test_other_room_types_do_not_count():
    a = availability(reservations=[reservation(1, 20, 22, type_id=2)], stays=[stay("501", 15, 25)])
    assert a.remaining(STANDARD, period(20, 22), TODAY) == 3


def test_in_house_guests_occupy_until_expected_leave():
    a = availability(stays=[stay("301", 15, 18)])
    assert a.remaining(STANDARD, period(17, 19), TODAY) == 2
    assert a.remaining(STANDARD, period(18, 20), TODAY) == 3  # 18 日离店，当晚可再卖


def test_overdue_guest_still_occupies_tonight():
    # 预计 15 日离店，但 16 日还没退房
    a = availability(stays=[stay("301", 14, 15)])
    assert a.remaining(STANDARD, period(16, 17), TODAY) == 2
    assert a.remaining(STANDARD, period(17, 18), TODAY) == 3


def test_checked_out_stays_do_not_count():
    s = stay("301", 15, 18)
    s.check_out(datetime(2026, 11, 16, 11, 0))
    assert availability(stays=[s]).remaining(STANDARD, period(16, 18), TODAY) == 3


def test_excluding_a_reservation_when_editing_it():
    a = availability(reservations=[reservation(1, 20, 22, room_count=3)])
    assert a.remaining(STANDARD, period(20, 22), TODAY) == 0
    assert a.remaining(STANDARD, period(20, 22), TODAY, exclude_res_id=1) == 3


def test_ensure_passes_when_enough_and_raises_when_short():
    a = availability(reservations=[reservation(1, 20, 22, room_count=2)])
    a.ensure(STANDARD, period(20, 22), 1, TODAY)
    with pytest.raises(NoAvailability) as info:
        a.ensure(STANDARD, period(20, 22), 2, TODAY)
    assert "只剩 1 间" in info.value.message


def test_overbooked_state_reports_zero_not_negative():
    # 房间进了维修之后，已有的预订可能超出可售数
    rooms = [Room("301", 3, 1, RoomStatus.MAINTENANCE), Room("302", 3, 1)]
    a = availability(rooms, reservations=[reservation(1, 20, 22, room_count=2)])
    assert a.remaining(STANDARD, period(20, 22), TODAY) == -1
    with pytest.raises(NoAvailability) as info:
        a.ensure(STANDARD, period(20, 22), 1, TODAY)
    assert "只剩 0 间" in info.value.message
