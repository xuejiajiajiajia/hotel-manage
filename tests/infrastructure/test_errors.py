"""数据库报错翻译成业务异常。"""

import pymysql
import pytest

from domain.errors import AlreadyExists, InUse, NotFound, RoomNotAvailable, ValidationError
from infrastructure.errors import translate


def error(code, message, kind=pymysql.err.IntegrityError):
    return kind(code, message)


# ---- 翻译规则本身（不需要数据库）----

@pytest.mark.parametrize(
    "key,expected",
    [
        ("room.PRIMARY", "房号已存在"),
        ("room_type.uk_type_name", "房型名称已存在"),
        ("sys_user.uk_account", "账号已存在"),
        ("guest.uk_id_card", "这个身份证号已经登记过"),
        ("some_table.uk_unknown", "已经存在相同的数据"),  # 没登记的键名给通用提示
    ],
)
def test_duplicate_keys_become_already_exists(key, expected):
    translated = translate(error(1062, f"Duplicate entry 'x' for key '{key}'"))
    assert isinstance(translated, AlreadyExists) and translated.message == expected


def test_referenced_row_becomes_in_use():
    message = "Cannot delete or update a parent row: a foreign key constraint fails (`db`.`check_in`, CONSTRAINT `fk_ci_guest` FOREIGN KEY (`guest_id`) REFERENCES `guest` (`guest_id`))"
    translated = translate(error(1451, message))
    assert isinstance(translated, InUse) and translated.message == "这位客人有入住记录，不能删除"

    unknown = translate(error(1451, "... CONSTRAINT `fk_new` FOREIGN KEY ..."))
    assert isinstance(unknown, InUse) and "不能删除" in unknown.message


def test_missing_parent_becomes_not_found():
    message = "Cannot add or update a child row: a foreign key constraint fails (`db`.`room`, CONSTRAINT `fk_room_type` FOREIGN KEY (`type_id`) REFERENCES `room_type` (`type_id`))"
    translated = translate(error(1452, message))
    assert isinstance(translated, NotFound) and translated.message == "房型不存在"


def test_trigger_signal_keeps_its_own_message():
    translated = translate(error(1644, "该房间已有在住客人，不能重复开房", pymysql.err.OperationalError))
    assert isinstance(translated, RoomNotAvailable)
    assert translated.message == "该房间已有在住客人，不能重复开房"


@pytest.mark.parametrize(
    "code,message,fragment",
    [
        (3819, "Check constraint 'ck_room_status' is violated.", "ck_room_status"),
        (1048, "Column 'guest_name' cannot be null", "guest_name"),
        (1364, "Field 'charge_time' doesn't have a default value", "charge_time"),
        (1406, "Data too long for column 'guest_name' at row 1", "guest_name"),
    ],
)
def test_data_problems_become_validation_errors(code, message, fragment):
    translated = translate(error(code, message, pymysql.err.OperationalError))
    assert isinstance(translated, ValidationError) and fragment in translated.message


def test_unrecognised_errors_are_left_alone():
    syntax = error(1064, "You have an error in your SQL syntax", pymysql.err.ProgrammingError)
    assert translate(syntax) is syntax
    odd = pymysql.err.InterfaceError("连接断了")  # 没有错误码
    assert translate(odd) is odd


# ---- 经过真实的数据库 ----

def test_duplicate_room_number(tx):
    with pytest.raises(AlreadyExists) as info:
        tx.execute("INSERT INTO room (room_no, floor_no, type_id) VALUES ('301', 3, 1)")
    assert info.value.message == "房号已存在"
    assert isinstance(info.value.__cause__, pymysql.MySQLError)  # 原始报错还在，便于排查


def test_deleting_a_referenced_row(tx):
    with pytest.raises(InUse) as info:
        tx.execute("DELETE FROM guest WHERE guest_id = 4")  # 4 号客人有预订
    assert info.value.message == "这位客人有预订记录，不能删除"


def test_pointing_at_a_missing_parent(tx):
    with pytest.raises(NotFound) as info:
        tx.execute("INSERT INTO room (room_no, floor_no, type_id) VALUES ('999', 9, 999)")
    assert info.value.message == "房型不存在"


def test_trigger_blocks_double_check_in(tx):
    with pytest.raises(RoomNotAvailable) as info:
        tx.execute(
            "INSERT INTO check_in (guest_id, room_no, user_id, checkin_time, expect_leave, room_price) "
            "VALUES (2, '302', 2, '2030-01-01 12:00:00', '2030-01-03', 288)"
        )
    assert info.value.message == "该房间已有在住客人，不能重复开房"


def test_check_null_and_length_violations(tx):
    with pytest.raises(ValidationError):
        tx.execute("UPDATE room SET room_status = '随便写' WHERE room_no = '301'")
    with pytest.raises(ValidationError):
        tx.execute("UPDATE guest SET guest_name = NULL WHERE guest_id = 1")
    with pytest.raises(ValidationError):
        tx.execute("UPDATE guest SET guest_name = REPEAT('长', 50) WHERE guest_id = 1")


def test_a_failed_statement_does_not_break_the_transaction(tx):
    with pytest.raises(AlreadyExists):
        tx.execute("INSERT INTO room (room_no, floor_no, type_id) VALUES ('301', 3, 1)")
    # 同一个事务里后面的语句照常执行
    assert tx.execute("UPDATE room SET note = '还能用' WHERE room_no = '301'") == 1


def test_programming_errors_are_not_disguised(tx):
    with pytest.raises(pymysql.err.ProgrammingError):
        tx.execute("SELEC 1")


def test_update_reports_matched_rows_even_when_nothing_changes(tx):
    # 把一行更新成原来的值也算匹配到 1 行：仓储靠它判断这一行存不存在
    current = tx.query_one("SELECT note FROM room WHERE room_no = '305'")["note"]
    assert tx.execute("UPDATE room SET note = %s WHERE room_no = '305'", (current,)) == 1
    assert tx.execute("UPDATE room SET note = 'x' WHERE room_no = '不存在'") == 0
