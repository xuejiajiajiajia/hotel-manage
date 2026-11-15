from datetime import date

import pytest

from domain.errors import InvalidState, ValidationError
from domain.reservation import Reservation
from domain.values import ReservationStatus, StayPeriod

TODAY = date(2026, 11, 16)
PERIOD = StayPeriod(date(2026, 11, 20), date(2026, 11, 22))


def booked(room_count=1):
    return Reservation.book(guest_id=3, type_id=1, period=PERIOD, room_count=room_count, today=TODAY)


def test_book_starts_as_booked_and_holds_rooms():
    res = booked(2)
    assert res.status is ReservationStatus.BOOKED
    assert res.held_rooms == 2


def test_cannot_book_in_the_past():
    past = StayPeriod(date(2026, 11, 15), date(2026, 11, 17))
    with pytest.raises(ValidationError):
        Reservation.book(3, 1, past, 1, TODAY)


def test_can_book_for_today():
    today = StayPeriod(TODAY, date(2026, 11, 17))
    assert Reservation.book(3, 1, today, 1, TODAY).status is ReservationStatus.BOOKED


def test_room_count_must_be_positive():
    with pytest.raises(ValidationError):
        booked(0)


def test_cancel_releases_rooms_and_is_final():
    res = booked()
    res.cancel()
    assert res.status is ReservationStatus.CANCELLED
    assert res.held_rooms == 0
    with pytest.raises(InvalidState):
        res.cancel()
    with pytest.raises(InvalidState):
        res.register_room_opened(PERIOD.arrive)


def test_no_show_only_from_arrival_day():
    res = booked()
    with pytest.raises(InvalidState):
        res.mark_no_show(date(2026, 11, 19))
    res.mark_no_show(date(2026, 11, 20))
    assert res.status is ReservationStatus.NO_SHOW
    assert res.held_rooms == 0


def test_check_in_only_within_stay_dates():
    res = booked()
    with pytest.raises(InvalidState):
        res.register_room_opened(date(2026, 11, 19))  # 还没到
    with pytest.raises(InvalidState):
        res.register_room_opened(date(2026, 11, 22))  # 离店日当天已经不算
    assert res.opened_count == 0  # 被拒绝的尝试不计数

    res.register_room_opened(date(2026, 11, 21))
    assert res.status is ReservationStatus.CHECKED_IN
    assert (res.opened_count, res.held_rooms) == (1, 0)


def test_multi_room_reservation_opens_one_room_at_a_time():
    res = booked(3)
    res.register_room_opened(PERIOD.arrive)
    # 开出一间后，另外两间继续为客人留着
    assert (res.status, res.opened_count, res.held_rooms) == (ReservationStatus.CHECKED_IN, 1, 2)

    res.register_room_opened(PERIOD.arrive)
    res.register_room_opened(PERIOD.arrive)
    assert res.held_rooms == 0
    with pytest.raises(InvalidState):
        res.register_room_opened(PERIOD.arrive)
    assert res.opened_count == 3


def test_release_unopened_rooms_after_partial_check_in():
    res = booked(3)
    with pytest.raises(InvalidState):
        res.release_unopened_rooms()  # 一间都没开时应该用取消或改间数

    res.register_room_opened(PERIOD.arrive)
    assert res.release_unopened_rooms() == 2
    assert (res.room_count, res.opened_count, res.held_rooms) == (1, 1, 0)
    with pytest.raises(InvalidState):
        res.register_room_opened(PERIOD.arrive)  # 放弃之后不能再凭它开房


def test_opened_count_must_fit_room_count():
    with pytest.raises(ValidationError):
        Reservation(3, 1, PERIOD, room_count=2, opened_count=3)
    with pytest.raises(ValidationError):
        Reservation(3, 1, PERIOD, room_count=2, opened_count=-1)


def test_reschedule_only_while_booked():
    res = booked()
    new_period = StayPeriod(date(2026, 11, 25), date(2026, 11, 28))
    res.reschedule(new_period, 2, TODAY)
    assert (res.period, res.room_count) == (new_period, 2)

    res.cancel()
    with pytest.raises(InvalidState):
        res.reschedule(PERIOD, 1, TODAY)
