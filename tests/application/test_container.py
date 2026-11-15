"""Container：连接的统一发放、两种模式、事务是否真的提交和回滚。

这里不用回滚夹具：要看的正是“真的提交了没有”，所以都在推演库里做，
推演库在每个测试结束时丢弃。
"""

from datetime import datetime, timedelta

import pytest

from application.errors import SandboxNotFound
from container import open_container, sandbox_manager
from domain.errors import NotFound
from domain.values import RoomStatus
from infrastructure.db import Mode
from tests_support import TODAY, days, room_status, stay_info


def test_normal_mode_uses_the_real_database_and_real_time(settings):
    with open_container("normal", settings) as c:
        assert (c.mode, c.db.name) == (Mode.NORMAL, settings["database"])
        assert abs(c.clock.now() - datetime.now()) < timedelta(seconds=5)
        assert c.rooms.occupancy().total == 10


def test_sim_mode_without_a_sandbox(settings, sandbox):
    with pytest.raises(SandboxNotFound):
        with open_container("sim", settings):
            pass


def test_sim_mode_uses_the_copy_and_its_time(settings, sandbox):
    sandbox.create()
    sandbox.advance(timedelta(days=2))
    with open_container("sim", settings) as c:
        assert (c.mode, c.db.name) == (Mode.SIM, settings["database"] + "_sim")
        assert c.clock.today() == days(2)  # 推演时间比真实时间快两天


def test_connection_is_closed_when_the_request_ends(settings):
    with open_container("normal", settings) as c:
        connection = c.db._connection
        assert connection.open
    assert not connection.open


def test_connection_is_closed_even_if_the_request_fails(settings):
    with pytest.raises(RuntimeError):
        with open_container("normal", settings) as c:
            connection = c.db._connection
            raise RuntimeError("请求处理到一半出错")
    assert not connection.open


def test_everything_in_one_request_shares_one_connection(settings):
    with open_container("normal", settings) as c:
        # 用例各自拿到的仓储、查询背后是同一个连接
        assert c.stays._stays._db is c.rooms._rooms._db is c.reservations._queries._db is c.db


def test_a_committed_use_case_is_visible_to_the_next_request(settings, sandbox):
    sandbox.create()
    with open_container("sim", settings) as c:
        stay_id = c.stays.open_room(7, "502", operator_id=2, expect_leave=days(2))

    with open_container("sim", settings) as later:  # 下一个请求，新的连接
        assert room_status(later, "502") is RoomStatus.OCCUPIED
        assert stay_info(later, stay_id).guest_name == "吴九"


def test_a_failed_use_case_leaves_nothing_behind(settings, sandbox):
    sandbox.create()
    with open_container("sim", settings) as c:
        # 经办人 999 不存在：房间已经改成“已入住”并写库之后，插入入住单才失败
        with pytest.raises(NotFound) as info:
            c.stays.open_room(7, "502", operator_id=999, expect_leave=days(2))
        assert info.value.message == "操作员不存在"

    with open_container("sim", settings) as later:
        assert room_status(later, "502") is RoomStatus.VACANT  # 前面那一步被整体撤销了
        assert later.stays._stays.find_in_house_by_room("502") is None


def test_sandbox_and_real_database_do_not_affect_each_other(settings, sandbox):
    sandbox.create()
    with open_container("sim", settings) as c:
        c.stays.check_out(2)
        c.rooms.mark_clean("304")

    with open_container("sim", settings) as sim, open_container("normal", settings) as real:
        assert room_status(sim, "304") is RoomStatus.VACANT
        assert room_status(real, "304") is RoomStatus.OCCUPIED  # 真实库里这位客人还住着
        assert sim.reports.revenue(TODAY, TODAY).summary.stay_count == 1
        assert real.reports.revenue(TODAY, TODAY).summary.stay_count == 0


def test_time_rules_follow_the_sandbox_clock(settings, sandbox):
    sandbox.create()
    with open_container("sim", settings) as c:
        nights_today = c.stays.bill(1).nights

    sandbox.advance(timedelta(days=3))
    with open_container("sim", settings) as c:
        assert c.stays.bill(1).nights == nights_today + 3  # 多住了三晚
        c.reservations.mark_no_show(2)  # 2 号预订原本后天到店，现在已经过了


def test_sandbox_manager_entry_point(settings, sandbox):
    manager = sandbox_manager(settings)
    assert not manager.exists()
    manager.create()
    assert manager.exists() and manager.status().offset == timedelta(0)
    assert manager.advance(timedelta(hours=5)).offset == timedelta(hours=5)
    assert manager.discard() is True
