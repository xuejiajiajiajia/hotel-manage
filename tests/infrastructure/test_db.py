"""连接、按模式选库、事务。"""

import pytest

from application.errors import SandboxNotFound
from infrastructure.db import Mode, MySQLUnitOfWork, connect, database_name, sandbox_name


def room_status(db, room_no="301"):
    return db.query_one("SELECT room_status FROM room WHERE room_no = %s", (room_no,))["room_status"]


def set_status(db, status, room_no="301"):
    return db.execute("UPDATE room SET room_status = %s WHERE room_no = %s", (status, room_no))


# ---- 按模式选库 ----

def test_each_mode_maps_to_its_own_database(settings):
    name = settings["database"]
    assert database_name(Mode.NORMAL, settings) == name
    assert database_name(Mode.SIM, settings) == name + "_sim" == sandbox_name(name)
    assert database_name("sim", settings) == name + "_sim"  # 接受字符串


def test_database_name_rejects_unsafe_names(settings):
    with pytest.raises(ValueError):
        database_name(Mode.NORMAL, dict(settings, database="x`; DROP DATABASE y"))


def test_normal_mode_connects_to_the_real_database(db, settings):
    assert (db.mode, db.name) == (Mode.NORMAL, settings["database"])
    assert db.query_one("SELECT DATABASE() AS name")["name"] == settings["database"]


def test_sim_mode_without_a_sandbox_raises(settings, sandbox):
    with pytest.raises(SandboxNotFound) as info:
        connect("sim", settings)
    assert info.value.message == "推演尚未开始"
    assert info.value.code == "SANDBOX_NOT_FOUND"


def test_sim_mode_connects_to_the_sandbox(sim, settings):
    assert (sim.mode, sim.name) == (Mode.SIM, settings["database"] + "_sim")
    assert sim.query_one("SELECT DATABASE() AS name")["name"] == settings["database"] + "_sim"


def test_unknown_mode_is_rejected(settings):
    with pytest.raises(ValueError):
        connect("debug", settings)


# ---- 查询与执行 ----

def test_query_returns_rows_as_dicts(db):
    rows = db.query("SELECT room_no, floor_no FROM room WHERE floor_no = %s ORDER BY room_no", (8,))
    assert rows == [{"room_no": "801", "floor_no": 8}, {"room_no": "802", "floor_no": 8}]
    assert db.query_one("SELECT room_no FROM room WHERE room_no = %s", ("999",)) is None


def test_execute_returns_affected_rows_and_insert_returns_new_id(db):
    with pytest.raises(RuntimeError), db.transaction():
        new_id = db.insert(
            "INSERT INTO guest (guest_name, gender, phone) VALUES (%s, %s, %s)", ("测试客人", "男", "13000000000")
        )
        assert new_id > 8  # 演练数据里已有 8 位客人
        assert db.execute("UPDATE guest SET phone = %s WHERE guest_id = %s", ("13111111111", new_id)) == 1
        assert db.execute("UPDATE guest SET phone = '1' WHERE guest_id = %s", (-1,)) == 0
        raise RuntimeError("回滚，不留下测试数据")


# ---- 事务 ----

def test_transaction_commits_on_success(db):
    original = room_status(db)
    try:
        with db.transaction():
            set_status(db, "维修")
            assert db.in_transaction
        assert not db.in_transaction
        assert room_status(db) == "维修"
    finally:
        set_status(db, original)


def test_transaction_rolls_back_on_error(db):
    original = room_status(db)
    with pytest.raises(RuntimeError):
        with db.transaction():
            set_status(db, "维修")
            raise RuntimeError("出错了")
    assert room_status(db) == original
    assert not db.in_transaction


def test_other_connections_do_not_see_uncommitted_changes(db, settings):
    original = room_status(db)
    with connect("normal", settings) as other:
        with pytest.raises(RuntimeError), db.transaction():
            set_status(db, "维修")
            assert room_status(other) == original  # 还没提交，别的连接看不到
            raise RuntimeError("回滚")


def test_inner_failure_rolls_back_the_whole_nested_transaction(db):
    original_301, original_302 = room_status(db, "301"), room_status(db, "302")
    with pytest.raises(RuntimeError):
        with db.transaction():
            set_status(db, "维修", "301")
            with db.transaction():
                set_status(db, "维修", "302")
                raise RuntimeError("内层出错")
    assert (room_status(db, "301"), room_status(db, "302")) == (original_301, original_302)


def test_nested_transactions_commit_together(db):
    original = room_status(db)
    try:
        with db.transaction():
            with db.transaction():
                set_status(db, "维修")
            assert db.in_transaction  # 内层结束不提交，仍在外层事务里
        assert room_status(db) == "维修"
    finally:
        set_status(db, original)


def test_unit_of_work_is_a_transaction(db):
    original = room_status(db)
    uow = MySQLUnitOfWork(db)
    with pytest.raises(RuntimeError):
        with uow:
            set_status(db, "维修")
            raise RuntimeError("出错了")
    assert room_status(db) == original

    try:
        with uow:
            set_status(db, "维修")
        assert room_status(db) == "维修"
    finally:
        set_status(db, original)
