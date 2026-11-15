"""六个仓储：存进去再取出来是否一致，冲突时是否给出业务异常。

都在一个最后回滚的事务里跑（tx），测试库不会被改动。
演练数据的内容见 sql/default_data.sql 和 sql/demo_data.sql。
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from domain.errors import AlreadyExists, InUse, NotFound, RoomNotAvailable
from domain.guest import Guest
from domain.reservation import Reservation
from domain.room import Room
from domain.room_type import RoomType
from domain.stay import Stay
from domain.user import User
from domain.values import (
    Gender,
    MemberLevel,
    ReservationStatus,
    Role,
    RoomStatus,
    StayPeriod,
    StayStatus,
)
from infrastructure.mysql import (
    MySQLGuestRepository,
    MySQLReservationRepository,
    MySQLRoomRepository,
    MySQLRoomTypeRepository,
    MySQLStayRepository,
    MySQLUserRepository,
)

TODAY = date.today()
NOON = datetime.combine(TODAY, datetime.min.time()).replace(hour=12)


# ============================================================ 房型

def test_room_type_round_trip(tx):
    repo = MySQLRoomTypeRepository(tx)
    room_type = RoomType("家庭房", 3, 5, "458.5", "两大一小")
    type_id = repo.add(room_type)

    assert room_type.type_id == type_id  # 编号回填到对象上
    assert repo.get(type_id) == room_type
    assert repo.get(type_id).price == Decimal("458.50")


def test_room_type_list_all_in_id_order(tx):
    names = [t.name for t in MySQLRoomTypeRepository(tx).list_all()]
    assert names == ["标准间", "大床房", "双床房", "豪华套房"]


def test_room_type_save(tx):
    repo = MySQLRoomTypeRepository(tx)
    room_type = repo.get(1)
    room_type.update("标准间", 2, 3, 318, None)
    repo.save(room_type)
    assert repo.get(1) == room_type
    assert (repo.get(1).price, repo.get(1).max_guests, repo.get(1).description) == (Decimal("318.00"), 3, None)


def test_room_type_missing(tx):
    repo = MySQLRoomTypeRepository(tx)
    assert repo.get(999) is None
    with pytest.raises(NotFound):
        repo.save(RoomType("不存在", 1, 2, 100, type_id=999))
    with pytest.raises(NotFound):
        repo.remove(999)


def test_room_type_conflicts(tx):
    repo = MySQLRoomTypeRepository(tx)
    with pytest.raises(AlreadyExists) as info:
        repo.add(RoomType("标准间", 2, 2, 300))
    assert info.value.message == "房型名称已存在"
    with pytest.raises(InUse):
        repo.remove(1)  # 还有客房和预订在用

    new_id = repo.add(RoomType("临时房型", 1, 1, 100))
    repo.remove(new_id)  # 没人用的可以删
    assert repo.get(new_id) is None


# ============================================================ 客房

def test_room_get_maps_status_and_note(tx):
    room = MySQLRoomRepository(tx).get("305")
    assert (room.room_no, room.floor_no, room.type_id, room.status, room.note) == (
        "305", 3, 3, RoomStatus.MAINTENANCE, "空调故障，报修中",
    )
    assert MySQLRoomRepository(tx).get("999") is None


def test_room_round_trip_and_list_by_type(tx):
    repo = MySQLRoomRepository(tx)
    room = Room("306", 3, 1, note="新装修")
    repo.add(room)
    assert repo.get("306") == room
    assert [r.room_no for r in repo.list_by_type(1)] == ["301", "302", "303", "306"]
    assert repo.list_by_type(999) == []


def test_room_status_changes_are_saved(tx):
    repo = MySQLRoomRepository(tx)
    room = repo.get("301")
    room.occupy()
    repo.save(room)
    assert repo.get("301").status is RoomStatus.OCCUPIED

    room.vacate()
    repo.save(room)
    room.start_maintenance("漏水")
    repo.save(room)
    assert (repo.get("301").status, repo.get("301").note) == (RoomStatus.MAINTENANCE, "漏水")


def test_room_missing_and_conflicts(tx):
    repo = MySQLRoomRepository(tx)
    with pytest.raises(NotFound):
        repo.save(Room("999", 9, 1))
    with pytest.raises(NotFound):
        repo.remove("999")
    with pytest.raises(AlreadyExists) as info:
        repo.add(Room("301", 3, 1))
    assert info.value.message == "房号已存在"
    with pytest.raises(NotFound) as info:
        repo.add(Room("307", 3, 999))
    assert info.value.message == "房型不存在"
    with pytest.raises(InUse) as info:
        repo.remove("303")  # 303 有过入住记录，虽然已经退房
    assert info.value.message == "这间房有入住记录，不能删除"

    repo.remove("301")  # 从没住过人的可以删
    assert repo.get("301") is None


# ============================================================ 客人

def test_guest_get_and_find(tx):
    repo = MySQLGuestRepository(tx)
    guest = repo.get(1)
    assert (guest.name, guest.gender, guest.phone, guest.id_card, guest.member_level) == (
        "张三", Gender.MALE, "13800000001", "440101199001011234", MemberLevel.GOLD,
    )
    assert repo.get(8).id_card is None  # 外宾没有身份证
    assert repo.find_by_id_card("440101199303033456").guest_id == 3
    assert repo.find_by_id_card("000000000000000000") is None
    assert repo.get(999) is None


def test_guest_round_trip_and_save(tx):
    repo = MySQLGuestRepository(tx)
    guest = Guest("钱十", "女", "13800000010", "44010119980808888x", "银卡")
    guest_id = repo.add(guest)
    assert repo.get(guest_id) == guest
    assert repo.get(guest_id).id_card == "44010119980808888X"

    guest.update("钱十一", "女", "13900000011", None, "金卡")
    repo.save(guest)
    assert repo.get(guest_id) == guest
    assert repo.get(guest_id).id_card is None


def test_guests_without_id_card_can_coexist(tx):
    repo = MySQLGuestRepository(tx)
    first = repo.add(Guest("Alice", "女", "13900000021"))
    second = repo.add(Guest("Bob", "男", "13900000022"))
    assert first != second  # 唯一约束允许多个空值


def test_guest_conflicts(tx):
    repo = MySQLGuestRepository(tx)
    with pytest.raises(AlreadyExists) as info:
        repo.add(Guest("重复", "男", "13800000099", "440101199001011234"))
    assert info.value.message == "这个身份证号已经登记过"
    with pytest.raises(InUse):
        repo.remove(1)  # 有入住记录
    with pytest.raises(NotFound):
        repo.remove(999)
    with pytest.raises(NotFound):
        repo.save(Guest("不存在", "男", "13800000098", guest_id=999))

    repo.remove(7)  # 7 号客人没有任何预订和入住
    assert repo.get(7) is None


# ============================================================ 操作员

def test_user_get_and_find(tx):
    repo = MySQLUserRepository(tx)
    admin = repo.find_by_account("admin")
    assert (admin.user_id, admin.real_name, admin.role, admin.is_admin) == (1, "系统管理员", Role.ADMIN, True)
    assert admin.password_hash.startswith("scrypt:")
    assert repo.get(2).account == "front01"
    assert repo.find_by_account("nobody") is None
    assert repo.get(999) is None
    assert repo.count_admins() == 1


def test_user_round_trip_and_save(tx):
    repo = MySQLUserRepository(tx)
    user = User("front09", "hash-1", "前台小赵", "前台")
    user_id = repo.add(user)
    assert repo.get(user_id) == user

    user.update_profile("赵经理", "管理员")
    user.change_password("hash-2")
    repo.save(user)
    saved = repo.get(user_id)
    assert (saved.real_name, saved.role, saved.password_hash, saved.account) == ("赵经理", Role.ADMIN, "hash-2", "front09")
    assert repo.count_admins() == 2


def test_user_conflicts(tx):
    repo = MySQLUserRepository(tx)
    with pytest.raises(AlreadyExists) as info:
        repo.add(User("admin", "hash", "另一个管理员", "管理员"))
    assert info.value.message == "账号已存在"
    with pytest.raises(InUse) as info:
        repo.remove(2)  # front01 办理过入住单
    assert info.value.message == "这位操作员办理过入住单，不能删除"
    with pytest.raises(NotFound):
        repo.remove(999)

    new_id = repo.add(User("temp01", "hash", "临时工", "前台"))
    repo.remove(new_id)
    assert repo.get(new_id) is None


# ============================================================ 预订

def test_reservation_get_maps_period_and_status(tx):
    repo = MySQLReservationRepository(tx)
    res = repo.get(1)
    assert (res.guest_id, res.type_id, res.room_count, res.opened_count, res.status) == (
        3, 1, 2, 0, ReservationStatus.BOOKED,
    )
    assert res.period == StayPeriod(TODAY, TODAY + timedelta(days=2))
    assert repo.get(4).status is ReservationStatus.CANCELLED
    assert repo.get(999) is None


def test_reservation_list_holding_excludes_those_not_booked(tx):
    repo = MySQLReservationRepository(tx)
    assert [r.res_id for r in repo.list_holding_by_type(1)] == [1]  # 4 号已取消，不算
    assert [r.res_id for r in repo.list_holding_by_type(2)] == [2]
    assert repo.list_holding_by_type(3) == []


def test_reservation_round_trip_and_state_changes(tx):
    repo = MySQLReservationRepository(tx)
    period = StayPeriod(TODAY + timedelta(days=5), TODAY + timedelta(days=8))
    res = Reservation.book(7, 3, period, 2, TODAY)
    res_id = repo.add(res)
    assert repo.get(res_id) == res
    assert res_id in [r.res_id for r in repo.list_holding_by_type(3)]

    res.reschedule(StayPeriod(TODAY + timedelta(days=6), TODAY + timedelta(days=7)), 1, TODAY)
    repo.save(res)
    assert repo.get(res_id) == res

    res.cancel()
    repo.save(res)
    assert repo.get(res_id).status is ReservationStatus.CANCELLED
    assert repo.list_holding_by_type(3) == []


def test_reservation_check_in_is_saved(tx):
    repo = MySQLReservationRepository(tx)
    res = repo.get(1)
    assert res.check_in(TODAY, 1) == 1  # 订 2 间只开 1 间
    repo.save(res)
    saved = repo.get(1)
    assert (saved.status, saved.room_count, saved.opened_count, saved.held_rooms) == (
        ReservationStatus.CHECKED_IN, 2, 1, 0,
    )
    assert repo.list_holding_by_type(1) == []


def test_reservation_missing_and_bad_references(tx):
    repo = MySQLReservationRepository(tx)
    period = StayPeriod(TODAY + timedelta(days=1), TODAY + timedelta(days=2))
    with pytest.raises(NotFound):
        repo.save(Reservation(1, 1, period, res_id=999))
    with pytest.raises(NotFound) as info:
        repo.add(Reservation(999, 1, period))
    assert info.value.message == "客人不存在"
    with pytest.raises(NotFound) as info:
        repo.add(Reservation(1, 999, period))
    assert info.value.message == "房型不存在"


# ============================================================ 入住单

def test_stay_get_with_charges(tx):
    stay = MySQLStayRepository(tx).get(1)
    assert (stay.stay_id, stay.guest_id, stay.room_no, stay.operator_id, stay.res_id) == (1, 1, "302", 2, None)
    assert (stay.status, stay.actual_leave) == (StayStatus.IN_HOUSE, None)
    assert (stay.room_price, stay.deposit) == (Decimal("288.00"), Decimal("500.00"))
    assert stay.expect_leave == TODAY + timedelta(days=1)
    assert stay.checkin_time == datetime.combine(TODAY - timedelta(days=2), datetime.min.time()).replace(hour=14, minute=20)
    # 明细按发生时间排列
    assert [(c.item_name, c.amount) for c in stay.charges] == [
        ("迷你吧-矿泉水", Decimal("5.00")), ("洗衣服务", Decimal("30.00")),
    ]
    assert all(c.charge_id is not None for c in stay.charges)
    assert stay.charges_total == Decimal("35.00")


def test_stay_get_checked_out_and_missing(tx):
    repo = MySQLStayRepository(tx)
    stay = repo.get(5)
    assert stay.status is StayStatus.CHECKED_OUT
    assert stay.actual_leave.date() == TODAY - timedelta(days=1)
    assert repo.get(999) is None


def test_stay_find_in_house_by_room(tx):
    repo = MySQLStayRepository(tx)
    assert repo.find_in_house_by_room("302").stay_id == 1
    assert repo.find_in_house_by_room("303") is None  # 5 号单已退房
    assert repo.find_in_house_by_room("301") is None  # 没住过人


def test_stay_list_in_house_by_type(tx):
    repo = MySQLStayRepository(tx)
    standard = repo.list_in_house_by_type(1)  # 标准间：302 在住，303 已退房
    assert [s.stay_id for s in standard] == [1]
    assert len(standard[0].charges) == 2  # 明细也带上了
    assert [s.stay_id for s in repo.list_in_house_by_type(2)] == [3]
    assert [s.stay_id for s in repo.list_in_house_by_type(4)] == [4]
    assert repo.list_in_house_by_type(999) == []


def test_stay_add_round_trip(tx):
    repo = MySQLStayRepository(tx)
    stay = Stay.open(7, "502", 2, NOON, TODAY + timedelta(days=2), "358", "600")
    stay.add_charge("欢迎水果", 20, NOON + timedelta(minutes=5))
    stay_id = repo.add(stay)

    assert stay.stay_id == stay_id
    assert stay.charges[0].charge_id is not None  # 明细的编号也回填了
    assert repo.get(stay_id) == stay


def test_stay_save_syncs_charges(tx):
    repo = MySQLStayRepository(tx)
    stay = repo.get(1)
    water, laundry = stay.charges

    stay.add_charge("餐厅晚餐", 120, NOON)
    stay.remove_charge(water.charge_id)
    repo.save(stay)

    saved = repo.get(1)
    assert [(c.item_name, c.amount) for c in saved.charges] == [
        ("洗衣服务", Decimal("30.00")), ("餐厅晚餐", Decimal("120.00")),
    ]
    assert saved.charges[0].charge_id == laundry.charge_id  # 留下的明细没有被重建
    assert stay.charges[-1].charge_id == saved.charges[1].charge_id  # 新明细的编号回填了
    assert saved == stay

    # 再保存一次，不会把明细插入第二遍
    repo.save(stay)
    assert len(repo.get(1).charges) == 2

    # 其它入住单的明细不受影响
    assert len(repo.get(3).charges) == 2


def test_stay_save_can_remove_every_charge(tx):
    repo = MySQLStayRepository(tx)
    stay = repo.get(1)
    for charge in list(stay.charges):
        stay.remove_charge(charge.charge_id)
    repo.save(stay)
    assert repo.get(1).charges == []
    assert len(repo.get(3).charges) == 2


def test_stay_save_persists_changes_and_checkout(tx):
    repo = MySQLStayRepository(tx)
    stay = repo.get(1)
    stay.change_expect_leave(TODAY + timedelta(days=3), TODAY)
    stay.add_deposit(200)
    repo.save(stay)
    saved = repo.get(1)
    assert (saved.expect_leave, saved.deposit) == (TODAY + timedelta(days=3), Decimal("700.00"))

    bill = stay.check_out(NOON)
    repo.save(stay)
    saved = repo.get(1)
    assert (saved.status, saved.actual_leave) == (StayStatus.CHECKED_OUT, NOON)
    assert saved.bill_at(NOON) == bill  # 读回来算出的账单和退房时一致
    assert repo.find_in_house_by_room("302") is None
    assert repo.list_in_house_by_type(1) == []


def test_stay_with_reservation_reference(tx):
    repo = MySQLStayRepository(tx)
    stay = Stay.open(3, "301", 2, NOON, TODAY + timedelta(days=2), 288, res_id=1)
    stay_id = repo.add(stay)
    assert repo.get(stay_id).res_id == 1


def test_stay_missing_and_bad_references(tx):
    repo = MySQLStayRepository(tx)
    with pytest.raises(NotFound):
        ghost = Stay.open(1, "301", 2, NOON, TODAY + timedelta(days=1), 288)
        ghost.stay_id = 999
        repo.save(ghost)
    with pytest.raises(NotFound) as info:
        repo.add(Stay.open(1, "999", 2, NOON, TODAY + timedelta(days=1), 288))
    assert info.value.message == "房间不存在"
    with pytest.raises(NotFound) as info:
        repo.add(Stay.open(1, "301", 2, NOON, TODAY + timedelta(days=1), 288, res_id=999))
    assert info.value.message == "预订单不存在"


def test_database_trigger_still_blocks_a_second_stay_in_the_same_room(tx):
    # 领域层正常不会走到这一步；这里绕过它，确认最后一道防线还在
    with pytest.raises(RoomNotAvailable):
        MySQLStayRepository(tx).add(Stay.open(2, "302", 2, NOON, TODAY + timedelta(days=1), 288))
