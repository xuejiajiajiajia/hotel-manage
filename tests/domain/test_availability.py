"""可用性规则的测试。仓储用内存里的假实现（见 fakes.py），不需要数据库。"""

from datetime import date, datetime

import pytest

from domain.errors import NoAvailability
from domain.room import Room
from domain.values import RoomStatus
from fakes import KING, STANDARD, TODAY, availability, period, reservation, stay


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


def test_checked_in_reservation_stops_holding_rooms():
    # 订了 3 间，到店只开 2 间（住进 301、302）：剩下那 1 间当场释放
    res = reservation(1, 16, 18, room_count=3)
    res.check_in(TODAY, 2)
    a = availability(reservations=[res], stays=[stay("301", 16, 18), stay("302", 16, 18)])
    assert a.remaining(STANDARD, period(16, 18), TODAY) == 1  # 3 间 - 住着 2 间，预订不再留房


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


# ---- 逐晚明细 ----

def test_nightly_breaks_down_each_night():
    # 3 间标准间：301 住到 18 日；预订 A 订 17-19 日 1 间
    a = availability(stays=[stay("301", 15, 18)], reservations=[reservation(1, 17, 19)])
    nights = a.nightly(STANDARD, period(16, 20), TODAY)

    assert [n.night.day for n in nights] == [16, 17, 18, 19]
    assert [(n.sellable, n.reserved, n.occupied, n.remaining) for n in nights] == [
        (3, 0, 1, 2),  # 16 日：只有 301 住着
        (3, 1, 1, 1),  # 17 日：301 住着 + 预订 1 间
        (3, 1, 0, 2),  # 18 日：301 已离店
        (3, 0, 0, 3),  # 19 日：预订也结束了
    ]
    # remaining 就是其中最小的
    assert a.remaining(STANDARD, period(16, 20), TODAY) == 1


def test_nightly_can_exclude_a_reservation():
    a = availability(reservations=[reservation(1, 20, 22, room_count=2)])
    assert [n.reserved for n in a.nightly(STANDARD, period(20, 22), TODAY)] == [2, 2]
    assert [n.reserved for n in a.nightly(STANDARD, period(20, 22), TODAY, exclude_res_id=1)] == [0, 0]


# ---- 各房型一览 ----

def test_remaining_by_type_lists_every_room_type():
    a = availability(
        reservations=[reservation(1, 20, 22, room_count=2), reservation(2, 20, 21, type_id=KING)]
    )
    assert a.remaining_by_type(period(20, 22), TODAY) == {STANDARD: 1, KING: 0}
    assert a.remaining_by_type(period(21, 22), TODAY) == {STANDARD: 1, KING: 1}


def test_remaining_by_type_can_exclude_a_reservation():
    a = availability(reservations=[reservation(1, 20, 22, room_count=3)])
    assert a.remaining_by_type(period(20, 22), TODAY) == {STANDARD: 0, KING: 1}
    assert a.remaining_by_type(period(20, 22), TODAY, exclude_res_id=1) == {STANDARD: 3, KING: 1}


def test_remaining_by_type_includes_types_without_rooms():
    a = availability(rooms=[Room("301", 3, STANDARD)])
    assert a.remaining_by_type(period(20, 22), TODAY) == {STANDARD: 1, KING: 0}


# ---- 报错信息 ----

def test_ensure_names_the_night_that_is_short():
    a = availability(reservations=[reservation(1, 21, 22, room_count=3)])
    with pytest.raises(NoAvailability) as info:
        a.ensure(STANDARD, period(20, 23), 1, TODAY)
    assert "2026-11-21" in info.value.message


# ---- 开房检查 ----

def test_walk_in_needs_a_spare_room_every_night():
    # 今天 3 间都空着，但 18 日起被订满
    a = availability(reservations=[reservation(1, 18, 20, room_count=3)])
    a.ensure_can_open(STANDARD, period(16, 18), 1, TODAY)  # 住到 18 日离店，不碰预订
    with pytest.raises(NoAvailability) as info:
        a.ensure_can_open(STANDARD, period(16, 19), 1, TODAY)
    assert "2026-11-18" in info.value.message


def test_opening_several_rooms_needs_that_many_spare():
    a = availability(reservations=[reservation(1, 16, 18)])  # 3 间里订出 1 间
    a.ensure_can_open(STANDARD, period(16, 18), 2, TODAY)
    with pytest.raises(NoAvailability):
        a.ensure_can_open(STANDARD, period(16, 18), 3, TODAY)


def test_guest_with_reservation_uses_the_rooms_held_for_them():
    # 今晚 3 间全被这张预订订下；凭它开房不应被自己的预订挡住
    res = reservation(1, 16, 18, room_count=3)
    a = availability(reservations=[res])
    with pytest.raises(NoAvailability):
        a.ensure_can_open(STANDARD, period(16, 18), 1, TODAY)  # 散客不行
    a.ensure_can_open(STANDARD, period(16, 18), 3, TODAY, res)  # 预订客人可以


def test_staying_past_the_reservation_needs_spare_rooms_for_extra_nights():
    mine = reservation(1, 16, 18, room_count=2)
    a = availability(reservations=[mine, reservation(2, 18, 20, room_count=2)])
    a.ensure_can_open(STANDARD, period(16, 18), 2, TODAY, mine)
    a.ensure_can_open(STANDARD, period(16, 19), 1, TODAY, mine)  # 18 日还剩 1 间
    with pytest.raises(NoAvailability):
        a.ensure_can_open(STANDARD, period(16, 19), 2, TODAY, mine)  # 两间都多住就不够了


def test_reservation_guest_is_not_blocked_when_hotel_is_overbooked():
    # 一间房转入维修后，今晚订出的 3 间超过了可售的 2 间
    rooms = [Room("301", 3, STANDARD), Room("302", 3, STANDARD), Room("303", 3, STANDARD, RoomStatus.MAINTENANCE)]
    res = reservation(1, 16, 18, room_count=3)
    a = availability(rooms, reservations=[res])
    assert a.remaining(STANDARD, period(16, 18), TODAY) == -1
    a.ensure_can_open(STANDARD, period(16, 18), 2, TODAY, res)
