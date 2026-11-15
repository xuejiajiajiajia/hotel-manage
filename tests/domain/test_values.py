from datetime import date, datetime
from decimal import Decimal

import pytest

from domain.errors import ValidationError
from domain.values import Bill, StayPeriod, money, nights_between


def test_money_rounds_to_cents():
    assert money("12.345") == Decimal("12.35")
    assert money(0.1) + money(0.2) == Decimal("0.30")
    assert money(288) == Decimal("288.00")


@pytest.mark.parametrize("bad", ["abc", "", None, "NaN", "Infinity"])
def test_money_rejects_non_numbers(bad):
    with pytest.raises(ValidationError):
        money(bad)


def test_period_counts_nights():
    assert StayPeriod(date(2026, 11, 20), date(2026, 11, 22)).nights == 2


@pytest.mark.parametrize("leave", [date(2026, 11, 20), date(2026, 11, 19)])
def test_period_requires_leave_after_arrive(leave):
    with pytest.raises(ValidationError):
        StayPeriod(date(2026, 11, 20), leave)


def test_periods_overlap_only_when_sharing_a_night():
    base = StayPeriod(date(2026, 11, 20), date(2026, 11, 22))
    assert base.overlaps(StayPeriod(date(2026, 11, 21), date(2026, 11, 23)))
    assert base.overlaps(StayPeriod(date(2026, 11, 19), date(2026, 11, 25)))
    # 首尾相接：一方离店当天另一方抵店，同一间房可以接着卖
    assert not base.overlaps(StayPeriod(date(2026, 11, 22), date(2026, 11, 24)))
    assert not base.overlaps(StayPeriod(date(2026, 11, 18), date(2026, 11, 20)))


def test_period_covers_each_night_but_not_the_leave_day():
    p = StayPeriod(date(2026, 11, 20), date(2026, 11, 22))
    assert list(p.each_night()) == [date(2026, 11, 20), date(2026, 11, 21)]
    assert p.covers(date(2026, 11, 20)) and p.covers(date(2026, 11, 21))
    assert not p.covers(date(2026, 11, 19)) and not p.covers(date(2026, 11, 22))
    assert len(list(p.each_night())) == p.nights


def test_nights_between_uses_dates_with_minimum_of_one():
    checkin = datetime(2026, 11, 14, 23, 50)
    assert nights_between(checkin, datetime(2026, 11, 14, 23, 55)) == 1  # 当天退也算一晚
    assert nights_between(checkin, datetime(2026, 11, 15, 0, 10)) == 1
    assert nights_between(checkin, datetime(2026, 11, 16, 12, 0)) == 2


def test_bill_refund_when_deposit_covers_total():
    bill = Bill(nights=2, room_price=Decimal("288.00"), charges=Decimal("35.00"), deposit=Decimal("800.00"))
    assert bill.room_fee == Decimal("576.00")
    assert bill.total == Decimal("611.00")
    assert bill.refund == Decimal("189.00")
    assert bill.amount_due == Decimal("0.00")


def test_bill_amount_due_when_deposit_is_short():
    bill = Bill(nights=3, room_price=Decimal("358.00"), charges=Decimal("245.00"), deposit=Decimal("800.00"))
    assert bill.total == Decimal("1319.00")
    assert bill.refund == Decimal("0.00")
    assert bill.amount_due == Decimal("519.00")
