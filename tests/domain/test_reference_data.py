from decimal import Decimal

import pytest

from domain.errors import PermissionDenied, ValidationError
from domain.guest import Guest
from domain.room_type import RoomType
from domain.user import User, check_password_strength
from domain.values import Gender, MemberLevel, Role


# ---- 房型 ----

def test_room_type_normalizes_input():
    t = RoomType("  标准间 ", 2, 2, "288", "  ")
    assert (t.name, t.price, t.description) == ("标准间", Decimal("288.00"), None)


@pytest.mark.parametrize(
    "args",
    [
        ("", 2, 2, 288),
        ("标准间", 0, 2, 288),
        ("标准间", 2, 1, 288),  # 可住人数少于床位数
        ("标准间", 2, 2, 0),
        ("标准间", 2, 2, "abc"),
        ("名" * 21, 2, 2, 288),
    ],
)
def test_room_type_rejects_bad_values(args):
    with pytest.raises(ValidationError):
        RoomType(*args)


def test_room_type_failed_update_keeps_old_values():
    t = RoomType("标准间", 2, 2, 288, type_id=1)
    with pytest.raises(ValidationError):
        t.update("标准间", 2, 2, -1)
    assert t.price == Decimal("288.00")

    t.update("标准间", 2, 3, "328", "可加床")
    assert (t.max_guests, t.price, t.description, t.type_id) == (3, Decimal("328.00"), "可加床", 1)


# ---- 客人 ----

def test_guest_accepts_database_values_and_optional_id_card():
    g = Guest("John Smith", "男", "13900000008")  # type: ignore[arg-type]
    assert g.gender is Gender.MALE
    assert g.id_card is None
    assert g.member_level is MemberLevel.NORMAL


def test_guest_id_card_is_uppercased():
    assert Guest("张三", Gender.MALE, "13800000001", "44010119900101123x").id_card == "44010119900101123X"


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(name="", gender="男", phone="13800000001"),
        dict(name="张三", gender="未知", phone="13800000001"),
        dict(name="张三", gender="男", phone="abc"),
        dict(name="张三", gender="男", phone="13800000001", id_card="12345"),
        dict(name="张三", gender="男", phone="13800000001", member_level="钻石"),
    ],
)
def test_guest_rejects_bad_values(kwargs):
    with pytest.raises(ValidationError):
        Guest(**kwargs)


def test_guest_failed_update_keeps_old_values():
    g = Guest("张三", Gender.MALE, "13800000001", guest_id=1)
    with pytest.raises(ValidationError):
        g.update("", "男", "13800000001")
    assert g.name == "张三"
    g.update("张三丰", "男", "13800000009", member_level="金卡")
    assert (g.name, g.member_level, g.guest_id) == ("张三丰", MemberLevel.GOLD, 1)


# ---- 操作员 ----

def test_user_roles():
    admin = User("admin", "hash", "系统管理员", "管理员")  # type: ignore[arg-type]
    front = User("front01", "hash", "前台小王", Role.FRONT_DESK)
    assert admin.is_admin and not front.is_admin
    admin.require_admin()
    with pytest.raises(PermissionDenied):
        front.require_admin()


@pytest.mark.parametrize(
    "args",
    [
        ("ab", "hash", "小王", "前台"),  # 账号太短
        ("前台01", "hash", "小王", "前台"),  # 账号含中文
        ("front01", "", "小王", "前台"),
        ("front01", "hash", "", "前台"),
        ("front01", "hash", "小王", "经理"),
    ],
)
def test_user_rejects_bad_values(args):
    with pytest.raises(ValidationError):
        User(*args)


def test_user_update_profile_and_password():
    u = User("front01", "old", "前台小王", Role.FRONT_DESK, user_id=2)
    u.update_profile("王经理", "管理员")
    assert (u.real_name, u.role, u.account, u.user_id) == ("王经理", Role.ADMIN, "front01", 2)
    u.change_password("new")
    assert u.password_hash == "new"
    with pytest.raises(ValidationError):
        u.change_password("")


def test_password_strength():
    check_password_strength("123456")
    check_password_strength("x" * 128)
    for bad in ("12345", "", None, "x" * 129):
        with pytest.raises(ValidationError):
            check_password_strength(bad)
