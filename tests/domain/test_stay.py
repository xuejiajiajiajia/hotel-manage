from datetime import date, datetime
from decimal import Decimal

import pytest

from domain.errors import InvalidState, NotFound, ValidationError
from domain.stay import Stay
from domain.values import StayPeriod, StayStatus

CHECKIN = datetime(2026, 11, 14, 14, 20)


def open_stay(**overrides):
    args = dict(
        guest_id=1,
        room_no="302",
        operator_id=2,
        now=CHECKIN,
        expect_leave=date(2026, 11, 17),
        room_price="288",
        deposit="500",
    )
    args.update(overrides)
    return Stay.open(**args)


def test_open_snapshots_price_and_starts_in_house():
    stay = open_stay()
    assert stay.status is StayStatus.IN_HOUSE
    assert stay.room_price == Decimal("288.00")
    assert stay.deposit == Decimal("500.00")
    assert stay.charges == []


def test_must_stay_at_least_one_night():
    with pytest.raises(ValidationError):
        open_stay(expect_leave=CHECKIN.date())


@pytest.mark.parametrize("field,value", [("room_price", "0"), ("room_price", "-1"), ("deposit", "-0.01")])
def test_open_rejects_bad_amounts(field, value):
    with pytest.raises(ValidationError):
        open_stay(**{field: value})


def test_add_charge_accumulates():
    stay = open_stay()
    stay.add_charge("洗衣服务", "30", datetime(2026, 11, 15, 10, 5))
    stay.add_charge("迷你吧-矿泉水", 5, datetime(2026, 11, 14, 21, 30))
    assert stay.charges_total == Decimal("35.00")


@pytest.mark.parametrize("item,amount", [("", "10"), ("   ", "10"), ("洗衣", "0"), ("洗衣", "-5"), ("洗衣", "abc")])
def test_add_charge_validates_input(item, amount):
    stay = open_stay()
    with pytest.raises(ValidationError):
        stay.add_charge(item, amount, CHECKIN)
    assert stay.charges == []


def test_charge_cannot_predate_checkin():
    with pytest.raises(ValidationError):
        open_stay().add_charge("洗衣", 10, datetime(2026, 11, 14, 14, 0))


def test_remove_charge_by_id():
    stay = open_stay()
    stay.add_charge("洗衣", 30, CHECKIN).charge_id = 7
    stay.add_charge("午餐", 88, CHECKIN).charge_id = 8
    stay.remove_charge(7)
    assert [c.charge_id for c in stay.charges] == [8]
    with pytest.raises(NotFound):
        stay.remove_charge(7)


def test_bill_preview_does_not_change_state():
    stay = open_stay()
    stay.add_charge("洗衣", 35, CHECKIN)
    bill = stay.bill_at(datetime(2026, 11, 16, 9, 0))
    assert (bill.nights, bill.room_fee, bill.total, bill.refund) == (
        2,
        Decimal("576.00"),
        Decimal("611.00"),
        Decimal("0.00"),
    )
    assert bill.amount_due == Decimal("111.00")
    assert stay.is_in_house


def test_check_out_freezes_the_stay():
    stay = open_stay(deposit="1000")
    stay.add_charge("洗衣", 35, CHECKIN)
    leave = datetime(2026, 11, 17, 11, 30)
    bill = stay.check_out(leave)

    assert stay.status is StayStatus.CHECKED_OUT
    assert stay.actual_leave == leave
    assert (bill.nights, bill.total, bill.refund) == (3, Decimal("899.00"), Decimal("101.00"))

    for action in (
        lambda: stay.check_out(leave),
        lambda: stay.add_charge("午餐", 88, leave),
        lambda: stay.remove_charge(1),
        lambda: stay.change_expect_leave(date(2026, 11, 20), leave.date()),
        lambda: stay.add_deposit(100),
    ):
        with pytest.raises(InvalidState):
            action()


def test_bill_after_checkout_ignores_the_asking_moment():
    stay = open_stay()
    stay.check_out(datetime(2026, 11, 15, 11, 0))
    assert stay.bill_at(datetime(2026, 12, 1, 0, 0)).nights == 1


def test_same_day_checkout_charges_one_night():
    stay = open_stay()
    assert stay.check_out(datetime(2026, 11, 14, 18, 0)).nights == 1


def test_price_snapshot_is_independent_of_later_changes():
    stay = open_stay(room_price="288")
    # 房型后来涨价与这张单无关：账单只看 stay.room_price
    assert stay.bill_at(datetime(2026, 11, 16, 9, 0)).room_fee == Decimal("576.00")


def test_extend_and_shorten_expected_leave():
    stay = open_stay()
    today = date(2026, 11, 16)
    stay.change_expect_leave(date(2026, 11, 20), today)
    assert stay.expect_leave == date(2026, 11, 20)
    with pytest.raises(ValidationError):
        stay.change_expect_leave(date(2026, 11, 15), today)  # 早于今天
    with pytest.raises(ValidationError):
        stay.change_expect_leave(CHECKIN.date(), CHECKIN.date())  # 不到一晚


def test_add_deposit():
    stay = open_stay(deposit="500")
    stay.add_deposit("300")
    assert stay.deposit == Decimal("800.00")
    with pytest.raises(ValidationError):
        stay.add_deposit(0)


def test_overdue_and_occupancy():
    stay = open_stay(expect_leave=date(2026, 11, 15))
    assert not stay.is_overdue(date(2026, 11, 15))
    assert stay.is_overdue(date(2026, 11, 16))
    # 没超期：占到预计离店日
    assert stay.occupancy(date(2026, 11, 14)) == StayPeriod(date(2026, 11, 14), date(2026, 11, 15))
    # 超期未走：至少占到今晚
    assert stay.occupancy(date(2026, 11, 16)) == StayPeriod(date(2026, 11, 14), date(2026, 11, 17))
