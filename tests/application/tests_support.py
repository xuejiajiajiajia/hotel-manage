"""应用层测试共用的日期和小函数。"""

from __future__ import annotations

from datetime import date, datetime, timedelta

TODAY = date.today()
NOON = datetime.combine(TODAY, datetime.min.time()).replace(hour=12)

STANDARD, KING, TWIN, SUITE = 1, 2, 3, 4  # 房型编号


def days(n: int) -> date:
    return TODAY + timedelta(days=n)


def tonight_remaining(app, type_id: int) -> int:
    """某个房型今晚还能卖几间。"""
    return next(a.remaining for a in app.availability.by_type(TODAY, days(1)) if a.type_id == type_id)


def room_status(app, room_no: str):
    return next(r.status for r in app.rooms.list_all() if r.room_no == room_no)


def stay_info(app, stay_id: int):
    return app.stays.detail(stay_id).info


def reservation_info(app, res_id: int):
    return next(r for r in app.reservations.list_all() if r.res_id == res_id)
