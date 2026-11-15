"""入住单和营收报表。"""

from datetime import timedelta
from decimal import Decimal

import pytest

from domain.errors import InvalidState, NoAvailability, NotFound, RoomNotAvailable, ValidationError
from domain.values import RoomStatus, StayStatus
from tests_support import KING, NOON, STANDARD, TODAY, days, room_status, stay_info, tonight_remaining


# ---- 散客开房 ----

def test_walk_in_opens_a_room(app):
    stay_id = app.stays.open_room(7, "502", operator_id=3, expect_leave=days(2), deposit="500")
    info = stay_info(app, stay_id)
    assert (info.guest_name, info.room_no, info.type_name, info.operator_name, info.res_id) == (
        "吴九", "502", "大床房", "前台小李", None,
    )
    assert (info.checkin_time, info.expect_leave, info.room_price, info.deposit, info.status) == (
        NOON, days(2), Decimal("358.00"), Decimal("500.00"), StayStatus.IN_HOUSE,
    )
    assert room_status(app, "502") is RoomStatus.OCCUPIED
    assert tonight_remaining(app, KING) == 1


def test_walk_in_cannot_take_reserved_rooms(app):
    before = len(app.stays.list_all())
    with pytest.raises(NoAvailability):
        app.stays.open_room(7, "301", 2, days(1))  # 301 空着，但标准间今晚已被订满
    assert room_status(app, "301") is RoomStatus.VACANT
    assert len(app.stays.list_all()) == before


def test_walk_in_needs_a_vacant_room(app):
    for room_no in ("302", "303", "305"):  # 住着人、待清扫、维修
        with pytest.raises(RoomNotAvailable):
            app.stays.open_room(7, room_no, 2, days(1))


def test_walk_in_bad_input(app):
    with pytest.raises(NotFound):
        app.stays.open_room(999, "502", 2, days(1))
    with pytest.raises(NotFound):
        app.stays.open_room(7, "999", 2, days(1))
    with pytest.raises(ValidationError):
        app.stays.open_room(7, "502", 2, TODAY)  # 至少住一晚
    with pytest.raises(ValidationError):
        app.stays.open_room(7, "502", 2, days(1), deposit="-1")
    assert room_status(app, "502") is RoomStatus.VACANT


# ---- 看 ----

def test_list_and_detail(app):
    assert [s.stay_id for s in app.stays.list_all()] == [2, 1, 4, 5, 3]
    assert [s.stay_id for s in app.stays.list_all("已退房")] == [5]

    detail = app.stays.detail(1)
    assert (detail.info.guest_name, detail.info.member_level.value, detail.info.charges_total) == (
        "张三", "金卡", Decimal("35.00"),
    )
    assert [(c.item_name, c.amount) for c in detail.charges] == [
        ("迷你吧-矿泉水", Decimal("5.00")), ("洗衣服务", Decimal("30.00")),
    ]
    with pytest.raises(NotFound):
        app.stays.detail(999)


# ---- 消费、押金 ----

def test_add_and_remove_charge(app):
    charge_id = app.stays.add_charge(1, "餐厅晚餐", "120")
    detail = app.stays.detail(1)
    added = next(c for c in detail.charges if c.charge_id == charge_id)
    assert (added.item_name, added.amount, added.charge_time) == ("餐厅晚餐", Decimal("120.00"), NOON)
    assert detail.info.charges_total == Decimal("155.00")

    app.stays.remove_charge(1, charge_id)
    assert app.stays.detail(1).info.charges_total == Decimal("35.00")
    with pytest.raises(NotFound):
        app.stays.remove_charge(1, charge_id)


def test_charge_validation(app):
    for item, amount in (("", 10), ("洗衣", 0), ("洗衣", -5), ("洗衣", "abc")):
        with pytest.raises(ValidationError):
            app.stays.add_charge(1, item, amount)
    with pytest.raises(NotFound):
        app.stays.add_charge(999, "洗衣", 10)
    assert app.stays.detail(1).info.charges_total == Decimal("35.00")


def test_add_deposit(app):
    app.stays.add_deposit(1, 200)
    assert stay_info(app, 1).deposit == Decimal("700.00")
    with pytest.raises(ValidationError):
        app.stays.add_deposit(1, 0)


# ---- 续住 ----

def test_extend_and_shorten(app):
    app.stays.change_expect_leave(4, days(8))  # 802 套房，原定四天后离店
    assert stay_info(app, 4).expect_leave == days(8)
    app.stays.change_expect_leave(4, days(1))  # 提前离店不需要检查房量
    assert stay_info(app, 4).expect_leave == days(1)


def test_extend_is_limited_by_reservations(app):
    # 302 明天离店。明晚标准间被 1 号预订占 2 间，他是第 3 间：可以续一晚
    app.stays.change_expect_leave(1, days(2))
    # 把 1 号预订改成 3 间之后就不行了
    app.stays.change_expect_leave(1, days(1))
    app.reservations.reschedule(1, days(1), days(3), 3)
    with pytest.raises(NoAvailability):
        app.stays.change_expect_leave(1, days(2))
    assert stay_info(app, 1).expect_leave == days(1)


def test_extend_bad_input(app):
    with pytest.raises(ValidationError):
        app.stays.change_expect_leave(1, days(-1))  # 早于今天
    with pytest.raises(InvalidState):
        app.stays.change_expect_leave(5, days(3))  # 已退房
    with pytest.raises(NotFound):
        app.stays.change_expect_leave(999, days(3))


# ---- 账单与退房 ----

def test_bill_preview_changes_nothing(app):
    bill = app.stays.bill(2)  # 304 双床房 328：昨天入住，消费 88，押金 300
    assert (bill.nights, bill.room_fee, bill.charges, bill.total, bill.refund, bill.amount_due) == (
        1, Decimal("328.00"), Decimal("88.00"), Decimal("416.00"), Decimal("0.00"), Decimal("116.00"),
    )
    assert stay_info(app, 2).status is StayStatus.IN_HOUSE
    assert room_status(app, "304") is RoomStatus.OCCUPIED


def test_check_out(app):
    preview = app.stays.bill(2)
    bill = app.stays.check_out(2)
    assert bill == preview  # 退房的账单和退房前预览的一样

    info = stay_info(app, 2)
    assert (info.status, info.actual_leave) == (StayStatus.CHECKED_OUT, NOON)
    assert room_status(app, "304") is RoomStatus.DIRTY
    assert app.stays.bill(2) == bill  # 退房后账单定格

    for action in (
        lambda: app.stays.check_out(2),
        lambda: app.stays.add_charge(2, "洗衣", 10),
        lambda: app.stays.add_deposit(2, 100),
        lambda: app.stays.change_expect_leave(2, days(3)),
    ):
        with pytest.raises(InvalidState):
            action()


def test_check_out_of_an_overdue_guest_charges_every_night(app):
    bill = app.stays.check_out(3)  # 501：四天前入住，预计昨天离店却没走
    assert (bill.nights, bill.room_fee, bill.charges, bill.total) == (
        4, Decimal("1432.00"), Decimal("245.00"), Decimal("1677.00"),
    )
    assert bill.amount_due == Decimal("877.00")  # 押金 800 不够


def test_room_can_be_sold_again_after_check_out_and_cleaning(app):
    app.stays.check_out(2)
    with pytest.raises(RoomNotAvailable):
        app.stays.open_room(7, "304", 2, days(1))  # 还没打扫
    app.rooms.mark_clean("304")
    app.stays.open_room(7, "304", 2, days(1))
    assert room_status(app, "304") is RoomStatus.OCCUPIED


# ---- 一次请求里时间只读一次 ----

def test_one_request_uses_one_moment(app, real_clock):
    first = app.stays.add_charge(1, "第一笔", 10)
    real_clock.tick(hours=13)  # 真实时间走过了零点
    second = app.stays.add_charge(1, "第二笔", 10)
    times = {c.charge_id: c.charge_time for c in app.stays.detail(1).charges}
    assert times[first] == times[second] == NOON
    assert app.clock.today() == TODAY


# ---- 营收报表 ----

def test_revenue_report(app):
    report = app.reports.revenue(days(-7), TODAY)
    summary = report.summary
    assert (summary.stay_count, summary.nights, summary.room_fee, summary.charges, summary.total) == (
        1, 2, Decimal("576.00"), Decimal("145.00"), Decimal("721.00"),
    )

    assert [d.day for d in report.by_day] == [days(n) for n in range(-7, 1)]  # 每一天都有
    yesterday = next(d for d in report.by_day if d.day == days(-1))
    assert (yesterday.room_fee, yesterday.charges, yesterday.total) == (Decimal("576.00"), Decimal("145.00"), Decimal("721.00"))
    assert all(d.total == 0 for d in report.by_day if d.day != days(-1))

    assert [(t.type_name, t.stay_count, t.nights, t.total) for t in report.by_type] == [
        ("标准间", 1, 2, Decimal("721.00")),
        ("大床房", 0, 0, Decimal("0.00")),
        ("双床房", 0, 0, Decimal("0.00")),
        ("豪华套房", 0, 0, Decimal("0.00")),
    ]
    assert [i.stay_id for i in report.items] == [5]


def test_revenue_grows_after_check_out_and_the_three_views_agree(app):
    app.stays.check_out(2)  # 双床房
    app.stays.check_out(3)  # 大床房
    report = app.reports.revenue(days(-1), TODAY)

    assert report.summary.stay_count == 3
    assert report.summary.total == Decimal("721.00") + Decimal("416.00") + Decimal("1677.00")
    # 合计、按天、按房型，三种算法加起来是同一个数
    assert sum(d.total for d in report.by_day) == report.summary.total
    assert sum(t.total for t in report.by_type) == report.summary.total
    assert sum(t.nights for t in report.by_type) == report.summary.nights
    assert next(d.total for d in report.by_day if d.day == TODAY) == Decimal("416.00") + Decimal("1677.00")


def test_revenue_range_rules(app):
    assert app.reports.revenue(TODAY, TODAY).summary.stay_count == 0
    assert len(app.reports.revenue(TODAY, TODAY).by_day) == 1
    with pytest.raises(ValidationError):
        app.reports.revenue(TODAY, days(-1))
    with pytest.raises(ValidationError):
        app.reports.revenue(TODAY - timedelta(days=400), TODAY)


def test_in_house_estimate_is_the_sum_of_current_bills(app):
    estimate = app.reports.in_house_estimate()
    bills = [app.stays.bill(stay_id) for stay_id in (1, 2, 3, 4)]
    assert estimate.stay_count == 4
    assert estimate.room_fee == sum(b.room_fee for b in bills)
    assert estimate.charges == sum(b.charges for b in bills)
    assert estimate.total == sum(b.total for b in bills)

    # 退房之后这张单从“预计”变成“营收”
    paid = app.stays.check_out(2)
    after = app.reports.in_house_estimate()
    assert (after.stay_count, after.total) == (3, estimate.total - paid.total)
    assert app.reports.revenue(TODAY, TODAY).summary.total == paid.total
