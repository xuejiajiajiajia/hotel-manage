"""推演库：创建出来的副本是否完整，和真实库是否互不影响，时间能否往前拨。"""

from datetime import timedelta
from decimal import Decimal

import pymysql
import pytest

from application.clock import FrozenClock
from application.errors import SandboxNotFound
from domain.errors import ValidationError
from domain.reservation import Reservation
from domain.stay import Charge, Stay
from domain.values import StayPeriod
from infrastructure.clock import SandboxClock
from infrastructure.db import connect

TABLES = ["charge", "check_in", "guest", "reservation", "room", "room_type", "sys_user"]


def scalar(db, sql, params=None):
    return next(iter(db.query_one(sql, params).values()))


def names(db, sql):
    return sorted(next(iter(row.values())) for row in db.query(sql, (db.name,)))


def load_stay(db, stay_id):
    """把入住单和它的消费读成领域对象。仓储还没写，测试里先手动拼。"""
    row = db.query_one("SELECT * FROM check_in WHERE checkin_id = %s", (stay_id,))
    charges = db.query("SELECT * FROM charge WHERE checkin_id = %s", (stay_id,))
    return Stay(
        guest_id=row["guest_id"],
        room_no=row["room_no"],
        operator_id=row["user_id"],
        checkin_time=row["checkin_time"],
        expect_leave=row["expect_leave"],
        room_price=row["room_price"],
        deposit=row["deposit"],
        res_id=row["res_id"],
        actual_leave=row["actual_leave"],
        status=row["ci_status"],
        charges=[Charge(c["item_name"], c["amount"], c["charge_time"], c["charge_id"]) for c in charges],
        stay_id=stay_id,
    )


# ---- 生命周期 ----

def test_no_sandbox_at_first(sandbox):
    assert not sandbox.exists()
    assert sandbox.status() is None
    assert sandbox.discard() is False


def test_create_reports_status(sandbox, real_clock):
    status = sandbox.create()
    assert sandbox.exists()
    assert (status.created_at, status.offset, status.now) == (real_clock.now(), timedelta(0), real_clock.now())
    assert sandbox.status() == status


def test_discard_removes_the_database(sandbox, settings):
    sandbox.create()
    assert sandbox.discard() is True
    assert not sandbox.exists()
    with pytest.raises(SandboxNotFound):
        connect("sim", settings)


def test_create_fails_clearly_when_source_is_missing(settings, real_clock):
    from infrastructure.sandbox import Sandbox

    missing = Sandbox(dict(settings, database="no_such_database_x"), real_clock)
    with pytest.raises(ValidationError):
        missing.create()
    assert not missing.exists()


# ---- 副本是否完整 ----

def test_copy_has_every_table_with_the_same_rows(db, sim):
    for table in TABLES:
        source_rows = db.query(f"SELECT * FROM {table} ORDER BY 1")
        assert sim.query(f"SELECT * FROM {table} ORDER BY 1") == source_rows, table
        assert source_rows, f"{table} 不应为空，否则这项检查没有意义"


def test_copy_has_the_same_views_routines_triggers(db, sim):
    for sql in (
        "SELECT TABLE_NAME FROM information_schema.VIEWS WHERE TABLE_SCHEMA = %s",
        "SELECT ROUTINE_NAME FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = %s",
        "SELECT TRIGGER_NAME FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA = %s",
    ):
        assert names(sim, sql) == names(db, sql) != []


def test_copy_keeps_keys_and_constraints(db, sim):
    for sql in (
        "SELECT CONCAT(TABLE_NAME, '.', CONSTRAINT_NAME, ':', CONSTRAINT_TYPE) FROM information_schema.TABLE_CONSTRAINTS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME <> 'sim_clock'",
        "SELECT CONCAT(TABLE_NAME, '.', COLUMN_NAME, '->', REFERENCED_TABLE_NAME, '.', REFERENCED_COLUMN_NAME) "
        "FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA = %s AND REFERENCED_TABLE_NAME IS NOT NULL",
        "SELECT CONCAT(TABLE_NAME, '.', INDEX_NAME, '.', COLUMN_NAME) FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME <> 'sim_clock'",
    ):
        assert names(sim, sql) == names(db, sql) != []


def test_foreign_keys_in_the_copy_point_inside_the_copy(sim):
    schemas = sim.query(
        "SELECT DISTINCT REFERENCED_TABLE_SCHEMA AS s FROM information_schema.KEY_COLUMN_USAGE "
        "WHERE TABLE_SCHEMA = %s AND REFERENCED_TABLE_NAME IS NOT NULL",
        (sim.name,),
    )
    assert [row["s"] for row in schemas] == [sim.name]


def test_views_in_the_copy_read_the_copy(db, sim):
    occupied_before = scalar(db, "SELECT 已入住 FROM v_occupancy")
    sim.execute("UPDATE room SET room_status = '已入住' WHERE room_no = '301'")
    assert scalar(sim, "SELECT 已入住 FROM v_occupancy") == occupied_before + 1
    assert scalar(db, "SELECT 已入住 FROM v_occupancy") == occupied_before  # 真实库的视图不受影响


def test_constraints_work_in_the_copy(sim):
    with pytest.raises(pymysql.MySQLError):  # CHECK
        sim.execute("UPDATE room SET room_status = '随便写' WHERE room_no = '301'")
    with pytest.raises(pymysql.MySQLError):  # 外键
        sim.execute("DELETE FROM room_type WHERE type_id = 1")
    with pytest.raises(pymysql.MySQLError) as info:  # 触发器：302 已有在住客人
        sim.execute(
            "INSERT INTO check_in (guest_id, room_no, user_id, checkin_time, expect_leave, room_price) "
            "VALUES (2, '302', 2, '2030-01-01 12:00:00', '2030-01-03', 288)"
        )
    assert "不能重复开房" in info.value.args[1]


def test_auto_increment_continues_in_the_copy(db, sim):
    # 自增计数也被复制过来：新编号接在已有编号之后，不会从 1 重新开始而撞上旧数据。
    # 不要求恰好是“最大编号 + 1”——回滚过的插入也会消耗编号，计数可能更大。
    last = scalar(db, "SELECT MAX(guest_id) FROM guest")
    new_id = sim.insert("INSERT INTO guest (guest_name, gender, phone) VALUES ('推演客人', '女', '13000000000')")
    assert new_id > last


def test_clock_table_exists_only_in_the_copy(db, sim):
    sql = "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'sim_clock'"
    assert scalar(sim, sql, (sim.name,)) == 1
    assert scalar(db, sql, (db.name,)) == 0
    assert sim.query("SELECT id, offset_seconds FROM sim_clock") == [{"id": 1, "offset_seconds": 0}]


# ---- 和真实库互不影响 ----

def test_changes_in_the_copy_do_not_reach_the_source(db, sim):
    before = {table: db.query(f"SELECT * FROM {table} ORDER BY 1") for table in TABLES}
    sim.execute("UPDATE room SET room_status = '维修', note = '推演里报修' WHERE room_no = '301'")
    sim.execute("UPDATE reservation SET res_status = '已取消' WHERE res_id = 1")
    sim.execute("DELETE FROM charge WHERE checkin_id = 1")
    sim.insert("INSERT INTO guest (guest_name, gender, phone) VALUES ('推演客人', '男', '13000000000')")
    assert {table: db.query(f"SELECT * FROM {table} ORDER BY 1") for table in TABLES} == before


def test_later_changes_in_the_source_do_not_reach_the_copy(db, sim):
    with pytest.raises(RuntimeError), db.transaction():
        db.execute("UPDATE room SET note = '创建推演之后才改的' WHERE room_no = '301'")
        raise RuntimeError("回滚")
    try:
        db.execute("UPDATE room SET note = '创建推演之后才改的' WHERE room_no = '301'")
        assert scalar(sim, "SELECT note FROM room WHERE room_no = '301'") is None
    finally:
        db.execute("UPDATE room SET note = NULL WHERE room_no = '301'")


def test_recreating_starts_over_from_the_current_source(db, sandbox, settings):
    sandbox.create()
    sandbox.advance(timedelta(days=5))
    with connect("sim", settings) as sim:
        sim.execute("UPDATE room SET room_status = '维修' WHERE room_no = '301'")

    status = sandbox.create()  # 相当于“复位”
    assert status.offset == timedelta(0)
    with connect("sim", settings) as sim:
        assert scalar(sim, "SELECT room_status FROM room WHERE room_no = '301'") == scalar(
            db, "SELECT room_status FROM room WHERE room_no = '301'"
        )


def test_discarding_leaves_the_source_untouched(db, sandbox, settings):
    before = {table: db.query(f"SELECT * FROM {table} ORDER BY 1") for table in TABLES}
    sandbox.create()
    with connect("sim", settings) as sim:
        sim.execute("DELETE FROM charge")
    sandbox.discard()
    assert {table: db.query(f"SELECT * FROM {table} ORDER BY 1") for table in TABLES} == before


# ---- 往前拨时间 ----

def test_advance_accumulates(sandbox, real_clock):
    sandbox.create()
    assert sandbox.advance(timedelta(hours=3)).offset == timedelta(hours=3)
    status = sandbox.advance(timedelta(days=2))
    assert status.offset == timedelta(days=2, hours=3)
    assert status.now == real_clock.now() + timedelta(days=2, hours=3)
    assert sandbox.status() == status


@pytest.mark.parametrize("delta", [timedelta(0), timedelta(seconds=-1), timedelta(days=-2)])
def test_time_only_moves_forward(sandbox, delta):
    sandbox.create()
    with pytest.raises(ValidationError):
        sandbox.advance(delta)
    assert sandbox.status().offset == timedelta(0)


def test_database_itself_refuses_a_negative_offset(sim):
    with pytest.raises(pymysql.MySQLError):
        sim.execute("UPDATE sim_clock SET offset_seconds = -1")
    with pytest.raises(pymysql.MySQLError):  # 这张表只能有一行
        sim.execute("INSERT INTO sim_clock (id, offset_seconds, created_at) VALUES (2, 0, '2030-01-01')")


def test_advance_without_a_sandbox(sandbox):
    with pytest.raises(SandboxNotFound):
        sandbox.advance(timedelta(days=1))


# ---- 用推演时间驱动业务规则 ----

def test_a_stay_becomes_overdue_as_time_advances(sim, sandbox, real_clock):
    stay = load_stay(sim, 1)  # 1 号单：预计明天离店
    assert not stay.is_overdue(FrozenClock(SandboxClock(sim, real_clock)).today())

    sandbox.advance(timedelta(days=2))
    assert stay.is_overdue(FrozenClock(SandboxClock(sim, real_clock)).today())


def test_a_reservation_can_be_marked_no_show_only_after_its_arrival_day(sim, sandbox, real_clock):
    row = sim.query_one("SELECT * FROM reservation WHERE res_id = 2")  # 2 号预订：后天到店
    reservation = Reservation(
        row["guest_id"], row["type_id"], StayPeriod(row["arrive_date"], row["leave_date"]),
        row["room_count"], row["res_status"], row["opened_count"], row["res_id"],
    )
    from domain.errors import InvalidState

    with pytest.raises(InvalidState):
        reservation.mark_no_show(FrozenClock(SandboxClock(sim, real_clock)).today())

    sandbox.advance(timedelta(days=2))
    reservation.mark_no_show(FrozenClock(SandboxClock(sim, real_clock)).today())


def test_bill_grows_with_sandbox_time(sim, sandbox, real_clock):
    stay = load_stay(sim, 2)  # 2 号单：昨天入住，房价 328
    today_bill = stay.bill_at(SandboxClock(sim, real_clock).now())
    sandbox.advance(timedelta(days=3))
    later_bill = stay.bill_at(SandboxClock(sim, real_clock).now())

    assert later_bill.nights == today_bill.nights + 3
    assert later_bill.room_fee - today_bill.room_fee == Decimal("328.00") * 3
    assert later_bill.charges == today_bill.charges  # 消费没变


def test_checkout_procedure_in_the_copy_uses_sandbox_time(db, sim, sandbox, real_clock):
    sandbox.advance(timedelta(days=3))
    now = FrozenClock(SandboxClock(sim, real_clock)).now()
    expected = load_stay(sim, 2).bill_at(now)

    sim.execute("CALL sp_checkout(%s, %s, @n, @rf, @ch, @t, @d, @b, @m)", (2, now))
    out = sim.query_one("SELECT @n AS n, @rf AS rf, @ch AS ch, @t AS t, @d AS d, @b AS b, @m AS m")
    assert (out["n"], out["rf"], out["ch"], out["t"], out["d"], out["b"], out["m"]) == (
        expected.nights, expected.room_fee, expected.charges, expected.total, expected.deposit, expected.balance, "退房成功",
    )

    left = sim.query_one("SELECT ci_status, actual_leave FROM check_in WHERE checkin_id = 2")
    assert (left["ci_status"], left["actual_leave"]) == ("已退房", now)  # 写入的是推演时间
    assert 2 in [row["入住单号"] for row in sim.query("SELECT 入住单号 FROM v_revenue")]

    # 真实库里这位客人还住着
    assert scalar(db, "SELECT ci_status FROM check_in WHERE checkin_id = 2") == "在住"
    assert 2 not in [row["入住单号"] for row in db.query("SELECT 入住单号 FROM v_revenue")]
