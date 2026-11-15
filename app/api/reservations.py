"""预订：列表、新建、修改、取消、标记未到、办理入住。"""

from __future__ import annotations

from flask import Blueprint

from domain.values import ReservationStatus

from . import parsing as p
from . import serializers as to
from .context import container, created, current_user, login_required, ok

bp = Blueprint("reservations", __name__, url_prefix="/api/reservations")


@bp.get("")
@login_required
def list_all():
    status = p.choice(p.query(), "status", ReservationStatus)
    return ok([to.reservation(r) for r in container().reservations.list_all(status)])


@bp.post("")
@login_required
def create():
    data = p.body()
    room_count = p.integer(data, "room_count", required=False)
    res_id = container().reservations.create(
        p.integer(data, "guest_id"),
        p.integer(data, "type_id"),
        p.day(data, "arrive_date"),
        p.day(data, "leave_date"),
        1 if room_count is None else room_count,
    )
    return created({"res_id": res_id})


@bp.put("/<int:res_id>")
@login_required
def reschedule(res_id: int):
    data = p.body()
    container().reservations.reschedule(
        res_id, p.day(data, "arrive_date"), p.day(data, "leave_date"), p.integer(data, "room_count")
    )
    return ok()


@bp.post("/<int:res_id>/cancel")
@login_required
def cancel(res_id: int):
    container().reservations.cancel(res_id)
    return ok()


@bp.post("/<int:res_id>/no-show")
@login_required
def no_show(res_id: int):
    container().reservations.mark_no_show(res_id)
    return ok()


@bp.post("/<int:res_id>/check-in")
@login_required
def check_in(res_id: int):
    data = p.body()
    deposit = p.amount(data, "deposit", required=False)
    result = container().reservations.check_in(
        res_id,
        p.string_list(data, "room_nos"),
        current_user().user_id,  # 经办人
        expect_leave=p.day(data, "expect_leave", required=False),
        deposit=0 if deposit is None else deposit,
        guest_ids=p.integer_list(data, "guest_ids"),
    )
    return created(to.check_in_result(result))
