"""房型、客房、客人的管理。"""

from decimal import Decimal

import pytest

from domain.errors import AlreadyExists, InUse, InvalidState, NotFound, ValidationError
from domain.values import MemberLevel, RoomStatus


def room(app, room_no):
    return next(r for r in app.rooms.list_all() if r.room_no == room_no)


# ---- 房型 ----

def test_create_room_type(app):
    type_id = app.room_types.create("家庭房", 3, 5, "458", "两大一小")
    created = next(t for t in app.room_types.list_all() if t.type_id == type_id)
    assert (created.name, created.bed_count, created.max_guests, created.price, created.room_count) == (
        "家庭房", 3, 5, Decimal("458.00"), 0,
    )


def test_room_type_validation_and_conflicts(app):
    with pytest.raises(ValidationError):
        app.room_types.create("家庭房", 3, 2, 458)  # 可住人数少于床位数
    with pytest.raises(ValidationError):
        app.room_types.create("家庭房", 3, 5, 0)
    with pytest.raises(AlreadyExists):
        app.room_types.create("标准间", 2, 2, 300)
    with pytest.raises(NotFound):
        app.room_types.update(999, "不存在", 1, 1, 100)
    assert len(app.room_types.list_all()) == 4


def test_price_change_does_not_touch_existing_stays(app):
    before = app.stays.bill(1)  # 302 标准间，开房时 288
    app.room_types.update(1, "标准间", 2, 2, 388, "涨价了")
    assert app.room_types.list_all()[0].price == Decimal("388.00")
    assert app.stays.bill(1) == before  # 已开的单子按开房时的价格算
    assert app.stays.bill(1).room_price == Decimal("288.00")


def test_delete_room_type(app):
    with pytest.raises(InUse):
        app.room_types.delete(1)  # 还有客房和预订在用
    type_id = app.room_types.create("临时房型", 1, 1, 100)
    app.room_types.delete(type_id)
    assert type_id not in [t.type_id for t in app.room_types.list_all()]


# ---- 客房资料 ----

def test_create_room(app):
    app.rooms.create("306", 3, 1, "新装修")
    created = room(app, "306")
    assert (created.floor_no, created.type_name, created.status, created.note) == (
        3, "标准间", RoomStatus.VACANT, "新装修",
    )
    assert app.rooms.occupancy().total == 11


def test_create_room_conflicts(app):
    with pytest.raises(AlreadyExists) as info:
        app.rooms.create("301", 3, 1)
    assert info.value.message == "房号已存在"
    with pytest.raises(NotFound) as info:
        app.rooms.create("307", 3, 999)
    assert info.value.message == "房型不存在"
    with pytest.raises(ValidationError):
        app.rooms.create("三〇七", 3, 1)
    with pytest.raises(ValidationError):
        app.rooms.create("307", 200, 1)


def test_update_room(app):
    app.rooms.update("301", 4, 2, "改成大床房")
    updated = room(app, "301")
    assert (updated.floor_no, updated.type_name, updated.note) == (4, "大床房", "改成大床房")
    with pytest.raises(InvalidState):
        app.rooms.update("302", 3, 2)  # 有客人在住，不能换房型
    app.rooms.update("302", 3, 1, "只改备注可以")
    assert room(app, "302").note == "只改备注可以"
    with pytest.raises(NotFound):
        app.rooms.update("999", 9, 1)


def test_delete_room(app):
    app.rooms.delete("301")  # 没住过人
    assert "301" not in [r.room_no for r in app.rooms.list_all()]
    with pytest.raises(InvalidState):
        app.rooms.delete("302")  # 有客人在住
    with pytest.raises(InUse):
        app.rooms.delete("303")  # 已退房，但有过入住记录
    with pytest.raises(NotFound):
        app.rooms.delete("999")


# ---- 房态 ----

def test_mark_clean(app):
    app.rooms.mark_clean("303")
    assert room(app, "303").status is RoomStatus.VACANT
    with pytest.raises(InvalidState):
        app.rooms.mark_clean("303")  # 已经是空闲了
    with pytest.raises(InvalidState):
        app.rooms.mark_clean("302")  # 住着人


def test_maintenance_cycle(app):
    app.rooms.start_maintenance("301", "水龙头漏水")
    broken = room(app, "301")
    assert (broken.status, broken.note) == (RoomStatus.MAINTENANCE, "水龙头漏水")
    assert app.rooms.occupancy().maintenance == 2

    app.rooms.finish_maintenance("301")
    fixed = room(app, "301")
    assert (fixed.status, fixed.note) == (RoomStatus.VACANT, None)  # 修好后清掉报修备注


def test_maintenance_rules(app):
    with pytest.raises(InvalidState):
        app.rooms.start_maintenance("302")  # 有客人在住，不能直接停用
    app.rooms.start_maintenance("303")  # 待清扫的可以直接报修
    with pytest.raises(InvalidState):
        app.rooms.finish_maintenance("301")  # 本来就没在维修
    with pytest.raises(NotFound):
        app.rooms.start_maintenance("999")


def test_room_under_maintenance_reduces_availability(app):
    from tests_support import tonight_remaining

    assert tonight_remaining(app, 2) == 2  # 大床房今晚剩 2 间
    app.rooms.start_maintenance("502")
    assert tonight_remaining(app, 2) == 1


# ---- 客人 ----

def test_create_and_search_guest(app):
    guest_id = app.guests.create("钱十", "女", "13800000010", "44010119980808888x", "银卡")
    found = app.guests.search("钱十")
    assert [(g.guest_id, g.name, g.id_card, g.member_level) for g in found] == [
        (guest_id, "钱十", "44010119980808888X", MemberLevel.SILVER),
    ]
    assert len(app.guests.search()) == 9


def test_guest_validation_and_conflicts(app):
    with pytest.raises(ValidationError):
        app.guests.create("", "男", "13800000010")
    with pytest.raises(ValidationError):
        app.guests.create("钱十", "未知", "13800000010")
    with pytest.raises(ValidationError):
        app.guests.create("钱十", "男", "13800000010", "12345")
    with pytest.raises(AlreadyExists):
        app.guests.create("重复", "男", "13800000099", "440101199001011234")
    assert len(app.guests.search()) == 8


def test_update_guest(app):
    app.guests.update(1, "张三丰", "男", "13900000001", None, "普通")
    updated = app.guests.search("张三丰")[0]
    assert (updated.phone, updated.id_card, updated.member_level) == ("13900000001", None, MemberLevel.NORMAL)
    with pytest.raises(ValidationError):
        app.guests.update(1, "", "男", "13900000001")
    assert app.guests.search("张三丰")  # 校验没过，名字没被改掉
    with pytest.raises(NotFound):
        app.guests.update(999, "不存在", "男", "13900000001")


def test_delete_guest(app):
    app.guests.delete(7)  # 没有任何预订和入住
    assert len(app.guests.search()) == 7
    with pytest.raises(InUse):
        app.guests.delete(1)  # 有入住记录
    with pytest.raises(InUse):
        app.guests.delete(4)  # 有预订
    with pytest.raises(NotFound):
        app.guests.delete(999)
