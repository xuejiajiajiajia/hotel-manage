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
        res.check_in(PERIOD.arrive, 1)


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
        res.check_in(date(2026, 11, 19), 1)  # 还没到
    with pytest.raises(InvalidState):
        res.check_in(date(2026, 11, 22), 1)  # 离店日当天已经不算
    assert (res.status, res.opened_count) == (ReservationStatus.BOOKED, 0)  # 被拒绝时不变

    assert res.check_in(date(2026, 11, 21), 1) == 0
    assert (res.status, res.opened_count, res.held_rooms) == (ReservationStatus.CHECKED_IN, 1, 0)


def test_check_in_takes_all_rooms_at_once():
    res = booked(3)
    assert res.check_in(PERIOD.arrive, 3) == 0
    assert (res.status, res.room_count, res.opened_count, res.held_rooms) == (
        ReservationStatus.CHECKED_IN, 3, 3, 0,
    )


def test_check_in_with_fewer_rooms_releases_the_rest():
    res = booked(3)
    assert res.check_in(PERIOD.arrive, 2) == 1  # 释放了 1 间
    # 订的间数保留作记录，实际开出 2 间，不再留房
    assert (res.room_count, res.opened_count, res.held_rooms) == (3, 2, 0)


@pytest.mark.parametrize("rooms_taken,error", [(0, ValidationError), (-1, ValidationError), (4, InvalidState)])
def test_check_in_room_number_must_be_between_one_and_booked(rooms_taken, error):
    res = booked(3)
    with pytest.raises(error):
        res.check_in(PERIOD.arrive, rooms_taken)
    assert (res.status, res.opened_count, res.held_rooms) == (ReservationStatus.BOOKED, 0, 3)


def test_check_in_happens_only_once():
    res = booked(3)
    res.check_in(PERIOD.arrive, 1)
    for action in (
        lambda: res.check_in(PERIOD.arrive, 1),  # 不能再凭它开房
        lambda: res.ensure_can_check_in(PERIOD.arrive, 1),
        res.cancel,
        lambda: res.mark_no_show(PERIOD.arrive),
        lambda: res.reschedule(PERIOD, 1, TODAY),
    ):
        with pytest.raises(InvalidState):
            action()


def test_ensure_can_check_in_changes_nothing():
    res = booked(2)
    res.ensure_can_check_in(PERIOD.arrive, 2)
    assert (res.status, res.opened_count, res.held_rooms) == (ReservationStatus.BOOKED, 0, 2)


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
