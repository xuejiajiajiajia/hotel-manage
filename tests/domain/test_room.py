import pytest

from domain.errors import InvalidState, RoomNotAvailable, ValidationError
from domain.room import Room
from domain.values import RoomStatus


def room(status=RoomStatus.VACANT):
    return Room("301", 3, 1, status)


def test_full_cycle_vacant_occupied_dirty_vacant():
    r = room()
    r.occupy()
    assert r.status is RoomStatus.OCCUPIED
    r.vacate()
    assert r.status is RoomStatus.DIRTY
    r.mark_clean()
    assert r.status is RoomStatus.VACANT


@pytest.mark.parametrize("status", [RoomStatus.OCCUPIED, RoomStatus.DIRTY, RoomStatus.MAINTENANCE])
def test_only_vacant_room_can_be_occupied(status):
    r = room(status)
    with pytest.raises(RoomNotAvailable):
        r.occupy()
    assert r.status is status


def test_ensure_can_occupy_checks_without_changing():
    r = room()
    r.ensure_can_occupy()
    assert r.status is RoomStatus.VACANT
    with pytest.raises(RoomNotAvailable):
        room(RoomStatus.DIRTY).ensure_can_occupy()


def test_illegal_transitions_are_rejected():
    with pytest.raises(InvalidState):
        room(RoomStatus.VACANT).vacate()
    with pytest.raises(InvalidState):
        room(RoomStatus.OCCUPIED).mark_clean()
    with pytest.raises(InvalidState):
        room(RoomStatus.VACANT).finish_maintenance()


def test_maintenance_from_vacant_or_dirty_but_not_occupied():
    for status in (RoomStatus.VACANT, RoomStatus.DIRTY):
        r = room(status)
        r.start_maintenance("空调故障")
        assert r.status is RoomStatus.MAINTENANCE
        assert r.note == "空调故障"

    with pytest.raises(InvalidState):
        room(RoomStatus.OCCUPIED).start_maintenance()


def test_finishing_maintenance_clears_note():
    r = room()
    r.start_maintenance("漏水")
    r.finish_maintenance()
    assert r.status is RoomStatus.VACANT
    assert r.note is None


def test_maintenance_room_is_not_sellable():
    assert room(RoomStatus.OCCUPIED).is_sellable
    assert not room(RoomStatus.MAINTENANCE).is_sellable


def test_status_accepts_database_value():
    assert Room("301", 3, 1, "待清扫").status is RoomStatus.DIRTY  # type: ignore[arg-type]


@pytest.mark.parametrize("room_no", ["", "  ", "三〇一", "12345678901"])
def test_room_no_format(room_no):
    with pytest.raises(ValidationError):
        Room(room_no, 3, 1)


@pytest.mark.parametrize("floor", [-4, 101])
def test_floor_range(floor):
    with pytest.raises(ValidationError):
        Room("301", floor, 1)


def test_occupied_room_cannot_change_type_or_be_removed():
    r = room(RoomStatus.OCCUPIED)
    with pytest.raises(InvalidState):
        r.update(3, 2)
    with pytest.raises(InvalidState):
        r.ensure_removable()
    r.update(4, 1, "靠电梯")  # 不换房型就可以改
    assert (r.floor_no, r.note) == (4, "靠电梯")
