"""入住单：列表、详情、散客开房、消费、续住、补押金、账单、退房。"""

from __future__ import annotations

from flask import Blueprint

from domain.values import StayStatus

from . import parsing as p
from . import serializers as to
from .context import container, created, current_user, login_required, ok

bp = Blueprint("stays", __name__, url_prefix="/api/stays")


@bp.get("")
@login_required
def list_all():
    status = p.choice(p.query(), "status", StayStatus)
    return ok([to.stay(s) for s in container().stays.list_all(status)])


@bp.get("/<int:stay_id>")
@login_required
def detail(stay_id: int):
    return ok(to.stay_detail(container().stays.detail(stay_id)))


@bp.post("")
@login_required
def open_room():
    data = p.body()
    deposit = p.amount(data, "deposit", required=False)
    stay_id = container().stays.open_room(
        p.integer(data, "guest_id"),
        p.text(data, "room_no", required=True),
        current_user().user_id,  # 经办人
        p.day(data, "expect_leave"),
        0 if deposit is None else deposit,
    )
    return created({"stay_id": stay_id})


@bp.post("/<int:stay_id>/charges")
@login_required
def add_charge(stay_id: int):
    data = p.body()
    charge_id = container().stays.add_charge(stay_id, p.text(data, "item_name"), p.amount(data, "amount"))
    return created({"charge_id": charge_id})


@bp.delete("/<int:stay_id>/charges/<int:charge_id>")
@login_required
def remove_charge(stay_id: int, charge_id: int):
    container().stays.remove_charge(stay_id, charge_id)
    return ok()


@bp.put("/<int:stay_id>/expect-leave")
@login_required
def change_expect_leave(stay_id: int):
    container().stays.change_expect_leave(stay_id, p.day(p.body(), "expect_leave"))
    return ok()


@bp.post("/<int:stay_id>/deposit")
@login_required
def add_deposit(stay_id: int):
    container().stays.add_deposit(stay_id, p.amount(p.body(), "amount"))
    return ok()


@bp.get("/<int:stay_id>/bill")
@login_required
def bill(stay_id: int):
    return ok(to.bill(container().stays.bill(stay_id)))


@bp.post("/<int:stay_id>/check-out")
@login_required
def check_out(stay_id: int):
    return ok(to.bill(container().stays.check_out(stay_id)))
