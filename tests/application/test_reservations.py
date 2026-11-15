"""预订和查看房量。

演练数据里标准间今晚：可售 3，1 号预订留 2 间，302 住着 1 间，剩余 0。
"""

from decimal import Decimal

import pytest

from domain.errors import InvalidState, NoAvailability, NotFound, RoomNotAvailable, ValidationError
from domain.values import ReservationStatus, RoomStatus, StayStatus
from tests_support import KING, NOON, STANDARD, SUITE, TODAY, TWIN, days, reservation_info, room_status, stay_info, tonight_remaining


# ---- 查看房量 ----

def test_availability_by_type(app):
    tonight = app.availability.by_type(TODAY, days(1))
    assert [(a.type_id, a.type_name, a.price, a.remaining) for a in tonight] == [
        (STANDARD, "标准间", Decimal("288.00"), 0),
        (KING, "大床房", Decimal("358.00"), 2),
        (TWIN, "双床房", Decimal("328.00"), 0),
        (SUITE, "豪华套房", Decimal("688.00"), 1),
    ]


def test_availability_can_exclude_a_reservation(app):
    # 修改 1 号预订时，它自己占的 2 间不算
    excluded = app.availability.by_type(TODAY, days(1), exclude_res_id=1)
    assert next(a.remaining for a in excluded if a.type_id == STANDARD) == 2


def test_availability_nightly(app):
    nights = app.availability.nightly(STANDARD, TODAY, days(3))
    assert [(n.night, n.sellable, n.reserved, n.occupied, n.remaining) for n in nights] == [
        (TODAY, 3, 2, 1, 0),
        (days(1), 3, 2, 0, 1),
        (days(2), 3, 0, 0, 3),
    ]


def test_availability_bad_input(app):
    with pytest.raises(ValidationError):
        app.availability.by_type(days(2), days(2))  # 离店不晚于抵店
    with pytest.raises(NotFound):
        app.availability.nightly(999, TODAY, days(1))


# ---- 新建 ----

def test_create_reservation(app):
    res_id = app.reservations.create(7, KING, days(5), days(7), 2)
    created = reservation_info(app, res_id)
    assert (created.guest_name, created.type_name, created.arrive, created.leave, created.room_count, created.status) == (
        "吴九", "大床房", days(5), days(7), 2, ReservationStatus.BOOKED,
    )
    # 大床房共 3 间，那两晚被订走 2 间
    assert [n.remaining for n in app.availability.nightly(KING, days(5), days(7))] == [1, 1]


def test_create_reservation_refused_when_full(app):
    before = len(app.reservations.list_all())
    with pytest.raises(NoAvailability) as info:
        app.reservations.create(7, STANDARD, TODAY, days(2), 1)
    assert str(TODAY) in info.value.message  # 指出是今晚不够
    assert len(app.reservations.list_all()) == before


def test_create_reservation_limited_by_the_tightest_night(app):
    # 大床房后天被 2 号预订占 1 间：订 3 间不行，订 2 间可以
    with pytest.raises(NoAvailability) as info:
        app.reservations.create(7, KING, days(1), days(4), 3)
    assert str(days(2)) in info.value.message
    app.reservations.create(7, KING, days(1), days(4), 2)


def test_create_reservation_bad_input(app):
    with pytest.raises(ValidationError):
        app.reservations.create(7, KING, days(-1), days(1))  # 抵店日已过
    with pytest.raises(ValidationError):
        app.reservations.create(7, KING, days(3), days(3))
    with pytest.raises(ValidationError):
        app.reservations.create(7, KING, days(3), days(4), 0)
    with pytest.raises(NotFound) as info:
        app.reservations.create(999, KING, days(3), days(4))
    assert "客人" in info.value.message
    with pytest.raises(NotFound) as info:
        app.reservations.create(7, 999, days(3), days(4))
    assert "房型" in info.value.message


# ---- 修改 ----

def test_reschedule_does_not_compete_with_itself(app):
    # 1 号预订今晚已经让标准间满了；原样再保存一次不应该被自己挡住
    app.reservations.reschedule(1, TODAY, days(2), 2)
    app.reservations.reschedule(1, days(3), days(5), 3)  # 改到没人订的日子，3 间都可以
    moved = reservation_info(app, 1)
    assert (moved.arrive, moved.leave, moved.room_count) == (days(3), days(5), 3)
    assert tonight_remaining(app, STANDARD) == 2  # 今晚的 2 间腾出来了


def test_reschedule_refused_when_not_enough(app):
    with pytest.raises(NoAvailability):
        app.reservations.reschedule(1, TODAY, days(2), 3)  # 今晚 302 住着人，最多 2 间
    unchanged = reservation_info(app, 1)
    assert (unchanged.arrive, unchanged.room_count) == (TODAY, 2)


def test_reschedule_only_while_booked(app):
    with pytest.raises(InvalidState):
        app.reservations.reschedule(4, days(1), days(2), 1)  # 4 号已取消
    with pytest.raises(NotFound):
        app.reservations.reschedule(999, days(1), days(2), 1)


# ---- 取消、未到 ----

def test_cancel_releases_the_rooms(app):
    with pytest.raises(NoAvailability):
        app.stays.open_room(7, "301", 2, days(1))  # 取消之前散客开不了 301
    app.reservations.cancel(1)
    assert reservation_info(app, 1).status is ReservationStatus.CANCELLED
    assert tonight_remaining(app, STANDARD) == 2
    app.stays.open_room(7, "301", 2, days(1))  # 取消之后可以了

    with pytest.raises(InvalidState):
        app.reservations.cancel(1)


def test_no_show_only_from_the_arrival_day(app):
    with pytest.raises(InvalidState):
        app.reservations.mark_no_show(2)  # 2 号后天才到
    app.reservations.mark_no_show(1)  # 1 号今天到店
    assert reservation_info(app, 1).status is ReservationStatus.NO_SHOW
    assert tonight_remaining(app, STANDARD) == 2


def test_filter_by_status(app):
    app.reservations.cancel(2)
    assert [r.res_id for r in app.reservations.list_all("已取消")] == [4, 2]
    assert [r.res_id for r in app.reservations.list_all(ReservationStatus.BOOKED)] == [1, 3]
    with pytest.raises(ValueError):
        app.reservations.list_all("不存在的状态")


# ---- 办理入住 ----

def test_check_in_needs_every_room_to_be_vacant(app):
    with pytest.raises(RoomNotAvailable):
        app.reservations.check_in(1, ["301", "303"], operator_id=2)  # 303 还没打扫
    assert room_status(app, "301") is RoomStatus.VACANT  # 301 没有被先开出去
    assert reservation_info(app, 1).status is ReservationStatus.BOOKED


def test_check_in_two_rooms_at_once(app):
    app.rooms.mark_clean("303")
    result = app.reservations.check_in(1, ["301", "303"], operator_id=3, deposit=300, guest_ids=[3, 7])

    assert (len(result.stay_ids), result.released) == (2, 0)
    checked_in = reservation_info(app, 1)
    assert (checked_in.status, checked_in.room_count, checked_in.opened_count) == (ReservationStatus.CHECKED_IN, 2, 2)
    assert [room_status(app, no) for no in ("301", "303")] == [RoomStatus.OCCUPIED] * 2

    first, second = (stay_info(app, stay_id) for stay_id in result.stay_ids)
    assert (first.room_no, first.guest_name, second.room_no, second.guest_name) == ("301", "王五", "303", "吴九")
    for info in (first, second):
        assert (info.res_id, info.operator_name, info.checkin_time, info.expect_leave) == (1, "前台小李", NOON, days(2))
        assert (info.room_price, info.deposit, info.status) == (Decimal("288.00"), Decimal("300.00"), StayStatus.IN_HOUSE)


def test_check_in_with_fewer_rooms_releases_the_rest(app):
    result = app.reservations.check_in(1, ["301"], operator_id=2)  # 订 2 间只要 1 间
    assert (len(result.stay_ids), result.released) == (1, 1)
    assert reservation_info(app, 1).opened_count == 1

    # 释放出来的那间可以给散客：303 打扫后开给别人
    app.rooms.mark_clean("303")
    app.stays.open_room(7, "303", 2, days(1))
    assert tonight_remaining(app, STANDARD) == 0


def test_reservation_cannot_be_used_twice(app):
    app.reservations.check_in(1, ["301"], operator_id=2)
    app.rooms.mark_clean("303")
    with pytest.raises(InvalidState):
        app.reservations.check_in(1, ["303"], operator_id=2)
    assert room_status(app, "303") is RoomStatus.VACANT


def test_check_in_bad_input(app):
    with pytest.raises(NotFound):
        app.reservations.check_in(999, ["301"], operator_id=2)
    with pytest.raises(NotFound) as info:
        app.reservations.check_in(1, ["301", "999"], operator_id=2)
    assert "999" in info.value.message
    with pytest.raises(InvalidState):
        app.reservations.check_in(1, ["502"], operator_id=2)  # 502 是大床房，订的是标准间
    with pytest.raises(ValidationError):
        app.reservations.check_in(1, [], operator_id=2)
    with pytest.raises(InvalidState):
        app.reservations.check_in(2, ["502"], operator_id=2)  # 2 号预订后天才到
    assert reservation_info(app, 1).status is ReservationStatus.BOOKED


def test_check_in_staying_longer_than_booked(app):
    # 住到大后天：比预订多出后天那一晚，那晚标准间没人订，可以
    result = app.reservations.check_in(1, ["301"], operator_id=2, expect_leave=days(3))
    assert stay_info(app, result.stay_ids[0]).expect_leave == days(3)
