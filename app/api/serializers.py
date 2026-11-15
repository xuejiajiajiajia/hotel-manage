"""把用例返回的 Python 对象转成接口里的 JSON 结构。

JSON 的字段名和格式只在这里决定（协议见 docs/api.md）。领域对象和查询的数据结构
不提供转 JSON 的方法，也不知道这些字段名。
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from application.availability import TypeAvailability
from application.queries import (
    GuestInfo,
    Occupancy,
    ReservationInfo,
    RevenueItem,
    RoomInfo,
    RoomTypeInfo,
    StayInfo,
    UserInfo,
)
from application.reports import InHouseEstimate, RevenueReport
from application.reservations import CheckInResult
from application.sandbox import SandboxState
from application.stays import StayDetail
from domain.availability import NightAvailability
from domain.stay import Charge
from domain.user import User
from domain.values import Bill


# ---- 基本格式 ----

def number(value: Decimal) -> int | float:
    """金额转成 JSON 数字。

    整数值给 int（288）；否则给 float。两位小数的金额转成 float 再输出时，
    Python 给出的是能还原它的最短写法（288.5、0.1），不会出现 0.1000000001 这种尾巴。
    """
    return int(value) if value == value.to_integral_value() else float(value)


def day(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None


def moment(value: datetime | None) -> str | None:
    """业务记录里的时间：入住、退房、消费。"""
    return value.strftime("%Y-%m-%d %H:%M:%S") if value is not None else None


def clock_time(value: datetime) -> str:
    """时钟类的时间：X-Now、/api/clock、/api/sandbox。"""
    return value.replace(microsecond=0).isoformat()


# ---- 各种对象 ----

def user(u: User | UserInfo) -> dict:
    return {"user_id": u.user_id, "account": u.account, "real_name": u.real_name, "role": u.role.value}


def room_type(t: RoomTypeInfo) -> dict:
    return {
        "type_id": t.type_id,
        "type_name": t.name,
        "bed_count": t.bed_count,
        "max_guests": t.max_guests,
        "price": number(t.price),
        "description": t.description,
        "room_count": t.room_count,
    }


def room(r: RoomInfo) -> dict:
    return {
        "room_no": r.room_no,
        "floor_no": r.floor_no,
        "type_id": r.type_id,
        "type_name": r.type_name,
        "price": number(r.price),
        "room_status": r.status.value,
        "note": r.note,
        "stay_id": r.stay_id,
        "guest_name": r.guest_name,
        "expect_leave": day(r.expect_leave),
    }


def occupancy(o: Occupancy) -> dict:
    return {
        "total": o.total,
        "occupied": o.occupied,
        "vacant": o.vacant,
        "dirty": o.dirty,
        "maintenance": o.maintenance,
        "occupancy_rate": number(o.rate),
    }


def guest(g: GuestInfo) -> dict:
    return {
        "guest_id": g.guest_id,
        "guest_name": g.name,
        "gender": g.gender.value,
        "phone": g.phone,
        "id_card": g.id_card,
        "member_level": g.member_level.value,
    }


def type_availability(a: TypeAvailability) -> dict:
    return {"type_id": a.type_id, "type_name": a.type_name, "price": number(a.price), "remaining": a.remaining}


def night_availability(n: NightAvailability) -> dict:
    return {
        "night": day(n.night),
        "sellable": n.sellable,
        "reserved": n.reserved,
        "occupied": n.occupied,
        "remaining": n.remaining,
    }


def reservation(r: ReservationInfo) -> dict:
    return {
        "res_id": r.res_id,
        "guest_id": r.guest_id,
        "guest_name": r.guest_name,
        "phone": r.phone,
        "type_id": r.type_id,
        "type_name": r.type_name,
        "price": number(r.price),
        "arrive_date": day(r.arrive),
        "leave_date": day(r.leave),
        "room_count": r.room_count,
        "opened_count": r.opened_count,
        "status": r.status.value,
    }


def check_in_result(result: CheckInResult) -> dict:
    return {"stay_ids": result.stay_ids, "released": result.released}


def stay(s: StayInfo) -> dict:
    return {
        "stay_id": s.stay_id,
        "guest_id": s.guest_id,
        "guest_name": s.guest_name,
        "phone": s.phone,
        "member_level": s.member_level.value,
        "room_no": s.room_no,
        "type_id": s.type_id,
        "type_name": s.type_name,
        "room_price": number(s.room_price),
        "res_id": s.res_id,
        "operator_id": s.operator_id,
        "operator_name": s.operator_name,
        "checkin_time": moment(s.checkin_time),
        "expect_leave": day(s.expect_leave),
        "actual_leave": moment(s.actual_leave),
        "deposit": number(s.deposit),
        "charges_total": number(s.charges_total),
        "status": s.status.value,
    }


def charge(c: Charge) -> dict:
    return {
        "charge_id": c.charge_id,
        "item_name": c.item_name,
        "amount": number(c.amount),
        "charge_time": moment(c.charge_time),
    }


def stay_detail(d: StayDetail) -> dict:
    return {**stay(d.info), "charges": [charge(c) for c in d.charges]}


def bill(b: Bill) -> dict:
    return {
        "nights": b.nights,
        "room_price": number(b.room_price),
        "room_fee": number(b.room_fee),
        "charges": number(b.charges),
        "total": number(b.total),
        "deposit": number(b.deposit),
        "refund": number(b.refund),
        "amount_due": number(b.amount_due),
    }


def _revenue_item(i: RevenueItem) -> dict:
    return {
        "stay_id": i.stay_id,
        "room_no": i.room_no,
        "guest_name": i.guest_name,
        "type_id": i.type_id,
        "type_name": i.type_name,
        "checkin_time": moment(i.checkin_time),
        "checkout_time": moment(i.checkout_time),
        "room_price": number(i.room_price),
        "nights": i.nights,
        "room_fee": number(i.room_fee),
        "charges": number(i.charges),
        "total": number(i.total),
    }


def revenue(report: RevenueReport) -> dict:
    s = report.summary
    return {
        "from": day(report.date_from),
        "to": day(report.date_to),
        "summary": {
            "stay_count": s.stay_count,
            "nights": s.nights,
            "room_fee": number(s.room_fee),
            "charges": number(s.charges),
            "total": number(s.total),
        },
        "by_day": [
            {"date": day(d.day), "room_fee": number(d.room_fee), "charges": number(d.charges), "total": number(d.total)}
            for d in report.by_day
        ],
        "by_type": [
            {
                "type_id": t.type_id,
                "type_name": t.type_name,
                "stay_count": t.stay_count,
                "nights": t.nights,
                "room_fee": number(t.room_fee),
                "charges": number(t.charges),
                "total": number(t.total),
            }
            for t in report.by_type
        ],
        "items": [_revenue_item(i) for i in report.items],
    }


def in_house_estimate(e: InHouseEstimate) -> dict:
    return {
        "stay_count": e.stay_count,
        "room_fee": number(e.room_fee),
        "charges": number(e.charges),
        "total": number(e.total),
    }


def sandbox(state: SandboxState | None) -> dict:
    if state is None:
        return {"exists": False, "created_at": None, "now": None, "offset_seconds": None}
    return {
        "exists": True,
        "created_at": clock_time(state.created_at),
        "now": clock_time(state.now),
        "offset_seconds": int(state.offset.total_seconds()),
    }
