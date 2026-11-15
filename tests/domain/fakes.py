"""测试用的内存仓储和造数据的小函数。领域层的测试都不需要数据库。"""

from datetime import date, datetime

from domain.availability import Availability
from domain.reservation import Reservation
from domain.room import Room
from domain.room_type import RoomType
from domain.stay import Stay
from domain.values import StayPeriod

TODAY = date(2026, 11, 16)
NOW = datetime(2026, 11, 16, 14, 0)
STANDARD = 1  # 标准间
KING = 2  # 大床房


class FakeRooms:
    def __init__(self, rooms):
        self.rooms = rooms

    def list_by_type(self, type_id):
        return [r for r in self.rooms if r.type_id == type_id]


class FakeReservations:
    def __init__(self, reservations):
        self.reservations = reservations

    def list_holding_by_type(self, type_id):
        return [r for r in self.reservations if r.type_id == type_id and r.held_rooms > 0]


class FakeStays:
    def __init__(self, stays, rooms):
        self.stays = stays
        self.rooms = rooms

    def list_in_house_by_type(self, type_id):
        type_of = {r.room_no: r.type_id for r in self.rooms}
        return [s for s in self.stays if s.is_in_house and type_of[s.room_no] == type_id]


class FakeRoomTypes:
    def __init__(self, room_types):
        self.room_types = room_types

    def list_all(self):
        return list(self.room_types)


def room_types():
    return [
        RoomType("标准间", 2, 2, 288, type_id=STANDARD),
        RoomType("大床房", 1, 2, 358, type_id=KING),
    ]


def default_rooms():
    """3 间标准间（301-303）+ 1 间大床房（501）。"""
    return [Room("301", 3, STANDARD), Room("302", 3, STANDARD), Room("303", 3, STANDARD), Room("501", 5, KING)]


def period(arrive_day, leave_day):
    return StayPeriod(date(2026, 11, arrive_day), date(2026, 11, leave_day))


def reservation(res_id, arrive_day, leave_day, room_count=1, type_id=STANDARD):
    res = Reservation(guest_id=1, type_id=type_id, period=period(arrive_day, leave_day), room_count=room_count)
    res.res_id = res_id
    return res


def stay(room_no, checkin_day, expect_leave_day):
    return Stay.open(
        guest_id=1,
        room_no=room_no,
        operator_id=2,
        now=datetime(2026, 11, checkin_day, 14, 0),
        expect_leave=date(2026, 11, expect_leave_day),
        room_price=288,
    )


def availability(rooms=None, reservations=(), stays=()):
    """用给定的数据搭一个可用性服务。传进来的列表之后再改动，服务也看得到。"""
    rooms = default_rooms() if rooms is None else rooms
    reservations = reservations if isinstance(reservations, list) else list(reservations)
    stays = stays if isinstance(stays, list) else list(stays)
    return Availability(
        FakeRooms(rooms),
        FakeReservations(reservations),
        FakeStays(stays, rooms),
        FakeRoomTypes(room_types()),
    )
