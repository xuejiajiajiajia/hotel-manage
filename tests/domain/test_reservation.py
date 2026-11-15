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
    assert res.holds_rooms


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
    assert not res.holds_rooms
    with pytest.raises(InvalidState):
        res.cancel()
    with pytest.raises(InvalidState):
        res.register_room_opened(0, PERIOD.arrive)


def test_no_show_only_from_arrival_day():
    res = booked()
    with pytest.raises(InvalidState):
        res.mark_no_show(date(2026, 11, 19))
    res.mark_no_show(date(2026, 11, 20))
    assert res.status is ReservationStatus.NO_SHOW


def test_check_in_only_within_stay_dates():
    res = booked()
    with pytest.raises(InvalidState):
        res.register_room_opened(0, date(2026, 11, 19))  # 还没到
    with pytest.raises(InvalidState):
        res.register_room_opened(0, date(2026, 11, 22))  # 离店日当天已经不算
    res.register_room_opened(0, date(2026, 11, 21))
    assert res.status is ReservationStatus.CHECKED_IN


def test_multi_room_reservation_opens_one_room_at_a_time():
    res = booked(2)
    res.register_room_opened(0, PERIOD.arrive)
    res.register_room_opened(1, PERIOD.arrive)
    with pytest.raises(InvalidState):
        res.register_room_opened(2, PERIOD.arrive)


def test_reschedule_only_while_booked():
    res = booked()
    new_period = StayPeriod(date(2026, 11, 25), date(2026, 11, 28))
    res.reschedule(new_period, 2, TODAY)
    assert (res.period, res.room_count) == (new_period, 2)

    res.cancel()
    with pytest.raises(InvalidState):
        res.reschedule(PERIOD, 1, TODAY)
