"""领域服务接上真实的仓储：可用性和前台服务对着数据库里的数据是否算得对、存得下。

演练数据里标准间（房型 1）的情况：
    301 空闲    302 住着 1 号单（明天离店）    303 待清扫
    1 号预订：今天到店，住 2 晚，订 2 间
所以今晚：可售 3 间，预订留 2 间，住着 1 间，剩余 0。
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from domain.availability import Availability
from domain.errors import NoAvailability, RoomNotAvailable
from domain.front_desk import FrontDesk
from domain.values import ReservationStatus, RoomStatus, StayPeriod
from infrastructure.db import MySQLUnitOfWork
from infrastructure.mysql import (
    MySQLReservationRepository,
    MySQLRoomRepository,
    MySQLRoomTypeRepository,
    MySQLStayRepository,
)

TODAY = date.today()
NOW = datetime.combine(TODAY, datetime.min.time()).replace(hour=12)
STANDARD, KING = 1, 2


class Repos:
    def __init__(self, db):
        self.rooms = MySQLRoomRepository(db)
        self.room_types = MySQLRoomTypeRepository(db)
        self.reservations = MySQLReservationRepository(db)
        self.stays = MySQLStayRepository(db)
        self.availability = Availability(self.rooms, self.reservations, self.stays, self.room_types)
        self.front_desk = FrontDesk(self.availability)
        self.uow = MySQLUnitOfWork(db)


def days(n):
    return TODAY + timedelta(days=n)


# ---- 可用性 ----

def test_nightly_availability_from_real_data(tx):
    repos = Repos(tx)
    nights = repos.availability.nightly(STANDARD, StayPeriod(TODAY, days(3)), TODAY)
    assert [(n.sellable, n.reserved, n.occupied, n.remaining) for n in nights] == [
        (3, 2, 1, 0),  # 今晚：预订 2 间 + 302 住着
        (3, 2, 0, 1),  # 明晚：302 的客人已离店
        (3, 0, 0, 3),  # 后天晚：预订也结束了
    ]


def test_remaining_by_type_from_real_data(tx):
    repos = Repos(tx)
    # 大床房：501 住着（已超期，至少占到今晚），2 号预订后天才到
    # 双床房：305 在维修不可售，304 住着今天离店的客人
    # 豪华套房：802 住着长住客人
    assert repos.availability.remaining_by_type(StayPeriod(TODAY, days(1)), TODAY) == {
        1: 0, 2: 2, 3: 0, 4: 1,
    }


def test_overdue_guest_still_occupies_tonight(tx):
    repos = Repos(tx)
    stay = repos.stays.get(3)  # 501：预计昨天离店，还没走
    assert stay.is_overdue(TODAY)
    tonight = repos.availability.nightly(KING, StayPeriod(TODAY, days(1)), TODAY)[0]
    assert (tonight.sellable, tonight.occupied) == (3, 1)


# ---- 散客开房 ----

def test_walk_in_is_blocked_by_reservations_and_nothing_is_saved(tx):
    repos = Repos(tx)
    room = repos.rooms.get("301")  # 301 现在空着，但标准间今晚已被订满
    with pytest.raises(NoAvailability) as info:
        repos.front_desk.open_room(room, repos.room_types.get(STANDARD), 7, 2, NOW, days(1))
    assert str(TODAY) in info.value.message
    assert repos.rooms.get("301").status is RoomStatus.VACANT
    assert repos.stays.find_in_house_by_room("301") is None


def test_walk_in_opens_a_room_and_everything_is_saved(tx):
    repos = Repos(tx)
    with repos.uow:
        room = repos.rooms.get("502")
        stay = repos.front_desk.open_room(room, repos.room_types.get(KING), 7, 2, NOW, days(2), 500)
        repos.rooms.save(room)
        stay_id = repos.stays.add(stay)

    assert repos.rooms.get("502").status is RoomStatus.OCCUPIED
    saved = repos.stays.get(stay_id)
    assert saved == stay
    assert (saved.room_price, saved.deposit, saved.checkin_time, saved.res_id) == (
        Decimal("358.00"), Decimal("500.00"), NOW, None,
    )
    assert repos.stays.find_in_house_by_room("502").stay_id == stay_id
    # 大床房今晚从剩 2 间变成剩 1 间
    assert repos.availability.remaining(KING, StayPeriod(TODAY, days(1)), TODAY) == 1


def test_price_snapshot_survives_a_later_price_change(tx):
    repos = Repos(tx)
    room = repos.rooms.get("502")
    stay = repos.front_desk.open_room(room, repos.room_types.get(KING), 7, 2, NOW, days(2))
    repos.rooms.save(room)
    stay_id = repos.stays.add(stay)

    room_type = repos.room_types.get(KING)
    room_type.update(room_type.name, room_type.bed_count, room_type.max_guests, 458)
    repos.room_types.save(room_type)

    assert repos.stays.get(stay_id).room_price == Decimal("358.00")  # 入住单上还是开房时的价格


# ---- 预订客人入住 ----

def test_reservation_check_in_needs_vacant_rooms(tx):
    repos = Repos(tx)
    reservation = repos.reservations.get(1)
    rooms = [repos.rooms.get("301"), repos.rooms.get("303")]  # 303 还没打扫
    with pytest.raises(RoomNotAvailable):
        repos.front_desk.check_in_reservation(reservation, rooms, repos.room_types.get(STANDARD), 2, NOW)
    assert reservation.status is ReservationStatus.BOOKED
    assert rooms[0].status is RoomStatus.VACANT


def test_reservation_check_in_of_two_rooms_is_saved(tx):
    repos = Repos(tx)
    with repos.uow:
        dirty = repos.rooms.get("303")
        dirty.mark_clean()
        repos.rooms.save(dirty)

    with repos.uow:
        reservation = repos.reservations.get(1)
        rooms = [repos.rooms.get("301"), repos.rooms.get("303")]
        stays = repos.front_desk.check_in_reservation(
            reservation, rooms, repos.room_types.get(STANDARD), 2, NOW, deposit=300, guest_ids=[3, 7]
        )
        for room in rooms:
            repos.rooms.save(room)
        repos.reservations.save(reservation)
        stay_ids = [repos.stays.add(stay) for stay in stays]

    saved = repos.reservations.get(1)
    assert (saved.status, saved.room_count, saved.opened_count, saved.held_rooms) == (
        ReservationStatus.CHECKED_IN, 2, 2, 0,
    )
    assert [repos.rooms.get(no).status for no in ("301", "303")] == [RoomStatus.OCCUPIED] * 2
    saved_stays = [repos.stays.get(stay_id) for stay_id in stay_ids]
    assert [(s.room_no, s.guest_id, s.res_id) for s in saved_stays] == [("301", 3, 1), ("303", 7, 1)]
    assert all(s.expect_leave == days(2) and s.room_price == Decimal("288.00") for s in saved_stays)

    # 预订不再留房，改由入住单占着：今晚 3 间全住满，明晚 302 的客人走了剩 1 间
    nights = repos.availability.nightly(STANDARD, StayPeriod(TODAY, days(2)), TODAY)
    assert [(n.reserved, n.occupied, n.remaining) for n in nights] == [(0, 3, 0), (0, 2, 1)]


def test_taking_fewer_rooms_frees_one_for_a_walk_in(tx):
    repos = Repos(tx)
    standard = repos.room_types.get(STANDARD)
    with pytest.raises(NoAvailability):  # 办入住之前，散客开不了 301
        repos.front_desk.open_room(repos.rooms.get("301"), standard, 7, 2, NOW, days(1))

    with repos.uow:
        dirty = repos.rooms.get("303")
        dirty.mark_clean()
        repos.rooms.save(dirty)
        reservation = repos.reservations.get(1)
        room = repos.rooms.get("303")
        stays = repos.front_desk.check_in_reservation(reservation, [room], standard, 2, NOW)  # 订 2 间只要 1 间
        repos.rooms.save(room)
        repos.reservations.save(reservation)
        repos.stays.add(stays[0])

    assert repos.reservations.get(1).opened_count == 1
    walk_in_room = repos.rooms.get("301")
    repos.front_desk.open_room(walk_in_room, standard, 7, 2, NOW, days(1))  # 释放出来的那间现在可以开了
    assert walk_in_room.status is RoomStatus.OCCUPIED


# ---- 续住 ----

def test_extending_into_a_night_with_a_spare_room(tx):
    repos = Repos(tx)
    stay, room = repos.stays.get(1), repos.rooms.get("302")  # 302：明天离店
    # 多住的是明晚：标准间 3 间，1 号预订占 2 间，这位客人是第 3 间，刚好够
    repos.front_desk.extend_stay(stay, room, days(2), TODAY)
    repos.stays.save(stay)
    assert repos.stays.get(1).expect_leave == days(2)

    # 续完之后明晚满了：再来一位散客就开不了
    with repos.uow:
        dirty = repos.rooms.get("303")
        dirty.mark_clean()
        repos.rooms.save(dirty)
    with pytest.raises(NoAvailability):
        repos.front_desk.open_room(repos.rooms.get("303"), repos.room_types.get(STANDARD), 7, 2, NOW, days(2))


def test_extending_into_a_fully_reserved_night_is_refused(tx):
    repos = Repos(tx)
    # 把 1 号预订改成 3 间：明晚标准间被订满
    reservation = repos.reservations.get(1)
    reservation.reschedule(reservation.period, 3, TODAY)
    repos.reservations.save(reservation)

    stay, room = repos.stays.get(1), repos.rooms.get("302")
    with pytest.raises(NoAvailability) as info:
        repos.front_desk.extend_stay(stay, room, days(2), TODAY)
    assert str(days(1)) in info.value.message  # 指出是明晚不够
    assert stay.expect_leave == days(1)  # 入住单没有被改


# ---- 事务（在推演库里做，才能真的提交和回滚）----

def test_failure_midway_leaves_nothing_behind(sim, settings):
    from infrastructure.db import connect

    repos = Repos(sim)
    with pytest.raises(RuntimeError):
        with repos.uow:
            room = repos.rooms.get("502")
            stay = repos.front_desk.open_room(room, repos.room_types.get(KING), 7, 2, NOW, days(2))
            repos.rooms.save(room)
            repos.stays.add(stay)
            raise RuntimeError("保存到一半出错")

    with connect("sim", settings) as other:  # 换一个连接看，确认不是只在本连接里看着没变
        check = Repos(other)
        assert check.rooms.get("502").status is RoomStatus.VACANT
        assert check.stays.find_in_house_by_room("502") is None


def test_success_is_visible_to_other_connections(sim, settings):
    from infrastructure.db import connect

    repos = Repos(sim)
    with repos.uow:
        room = repos.rooms.get("502")
        stay = repos.front_desk.open_room(room, repos.room_types.get(KING), 7, 2, NOW, days(2))
        repos.rooms.save(room)
        stay_id = repos.stays.add(stay)

    with connect("sim", settings) as other:
        check = Repos(other)
        assert check.rooms.get("502").status is RoomStatus.OCCUPIED
        assert check.stays.get(stay_id) == stay
