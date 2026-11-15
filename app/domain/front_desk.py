"""领域服务：前台办理开房和续住。

这几件事都要同时动几个聚合，而且都受同一条规则约束：
**已经被预订占着的房，不能再分配给别人。**

一间房现在空着，不等于可以开。标准间共 3 间、今天都空着，但明天起有预订
订满了 3 间；今天来的散客要住 3 晚，开给他之后明天就少一间。续住同理。
把这条检查写进这里，开房和续住就不可能绕过它。

    open_room             散客开一间房
    check_in_reservation  预订客人到店，一次开出这次要的所有房间
    extend_stay           续住或提前离店

这个服务只修改传进来的对象，不负责保存。调用方（应用层的用例）在一个事务里
调用它，成功后保存这些对象。所有检查都在修改之前做完：一旦抛异常，
传进来的对象都保持原样。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal

from .availability import Availability
from .errors import InvalidState, ValidationError
from .reservation import Reservation
from .room import Room
from .room_type import RoomType
from .stay import Stay
from .values import StayPeriod


class FrontDesk:
    def __init__(self, availability: Availability) -> None:
        self._availability = availability

    def open_room(
        self,
        room: Room,
        room_type: RoomType,
        guest_id: int,
        operator_id: int,
        now: datetime,
        expect_leave: date,
        deposit: Decimal | int | str = 0,
    ) -> Stay:
        """散客开房：把 room 开给没有预订的客人，返回新的入住单。

        成功后 room 变为「已入住」，入住单记下 room_type 此刻的价格。
        """
        _require_same_type(room, room_type)

        # ---- 检查 ----
        room.ensure_can_occupy()
        stay = _new_stay(room, room_type, guest_id, operator_id, now, expect_leave, deposit)
        today = now.date()
        self._availability.ensure_can_open(
            room.type_id, StayPeriod(today, expect_leave), 1, today
        )

        # ---- 修改 ----
        room.occupy()
        return stay

    def check_in_reservation(
        self,
        reservation: Reservation,
        rooms: Sequence[Room],
        room_type: RoomType,
        operator_id: int,
        now: datetime,
        expect_leave: date | None = None,
        deposit: Decimal | int | str = 0,
        guest_ids: Sequence[int] | None = None,
    ) -> list[Stay]:
        """预订客人到店：一次开出 rooms 里的所有房间，每间一张入住单。

        开的间数可以少于预订的间数，没用上的当场释放；之后不能再凭这张预订开房。

        expect_leave 不填就用预订的离店日；填了更晚的日期，超出预订的那几晚
        要有空余。deposit 是每间房的押金。guest_ids 依次是每间房登记的客人，
        不填则都登记在订房人名下。
        """
        if not rooms:
            raise ValidationError("至少要选 1 间房")
        if len({room.room_no for room in rooms}) != len(rooms):
            raise ValidationError("同一间房被选了多次")
        if guest_ids is None:
            guest_ids = [reservation.guest_id] * len(rooms)
        elif len(guest_ids) != len(rooms):
            raise ValidationError("登记的客人数和房间数对不上")
        if room_type.type_id != reservation.type_id:
            raise ValidationError("所给的房型不是预订单订的房型")
        for room in rooms:
            if room.type_id != reservation.type_id:
                raise InvalidState(f"房间 {room.room_no} 不是预订单订的房型")

        # ---- 检查 ----
        today = now.date()
        leave = expect_leave or reservation.period.leave
        reservation.ensure_can_check_in(today, len(rooms))
        for room in rooms:
            room.ensure_can_occupy()
        stays = [
            _new_stay(room, room_type, guest_id, operator_id, now, leave, deposit, reservation.res_id)
            for room, guest_id in zip(rooms, guest_ids)
        ]
        self._availability.ensure_can_open(
            reservation.type_id, StayPeriod(today, leave), len(rooms), today, reservation
        )

        # ---- 修改 ----
        for room in rooms:
            room.occupy()
        reservation.check_in(today, len(rooms))
        return stays

    def extend_stay(self, stay: Stay, room: Room, expect_leave: date, today: date) -> None:
        """改预计离店日。往后延的那几晚要有空余，提前离店则不用检查。"""
        if room.room_no != stay.room_no:
            raise ValidationError("所给的房间不是这张入住单的房间")
        if not stay.is_in_house:
            raise InvalidState(f"入住单当前为「{stay.status.value}」，不能修改预计离店日期")

        occupied_until = stay.occupancy(today).leave
        if expect_leave > occupied_until:
            # 只查新增的那几晚：之前的晚上这位客人本来就占着
            self._availability.ensure_can_open(
                room.type_id, StayPeriod(occupied_until, expect_leave), 1, today
            )
        stay.change_expect_leave(expect_leave, today)


def _require_same_type(room: Room, room_type: RoomType) -> None:
    if room_type.type_id != room.type_id:
        raise ValidationError(f"房间 {room.room_no} 不属于所给的房型")


def _new_stay(
    room: Room,
    room_type: RoomType,
    guest_id: int,
    operator_id: int,
    now: datetime,
    expect_leave: date,
    deposit: Decimal | int | str,
    res_id: int | None = None,
) -> Stay:
    """建一张入住单并抄下当前房价。会校验离店日期、押金、房价，不改动别的对象。"""
    return Stay.open(
        guest_id=guest_id,
        room_no=room.room_no,
        operator_id=operator_id,
        now=now,
        expect_leave=expect_leave,
        room_price=room_type.price,
        deposit=deposit,
        res_id=res_id,
    )
