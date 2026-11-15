"""客房：资料维护（管理员）和房态操作（前台也可以）。"""

from __future__ import annotations

from flask import Blueprint

from . import parsing as p
from . import serializers as to
from .context import admin_required, container, created, login_required, ok

bp = Blueprint("rooms", __name__, url_prefix="/api/rooms")


@bp.get("")
@login_required
def list_all():
    return ok([to.room(r) for r in container().rooms.list_all()])


@bp.get("/occupancy")
@login_required
def occupancy():
    return ok(to.occupancy(container().rooms.occupancy()))


@bp.post("")
@admin_required
def create():
    data = p.body()
    container().rooms.create(
        p.text(data, "room_no", required=True),
        p.integer(data, "floor_no"),
        p.integer(data, "type_id"),
        p.text(data, "note"),
    )
    return created()


@bp.put("/<room_no>")
@admin_required
def update(room_no: str):
    data = p.body()
    container().rooms.update(room_no, p.integer(data, "floor_no"), p.integer(data, "type_id"), p.text(data, "note"))
    return ok()


@bp.delete("/<room_no>")
@admin_required
def delete(room_no: str):
    container().rooms.delete(room_no)
    return ok()


@bp.post("/<room_no>/clean")
@login_required
def clean(room_no: str):
    container().rooms.mark_clean(room_no)
    return ok()


@bp.post("/<room_no>/maintenance")
@login_required
def start_maintenance(room_no: str):
    container().rooms.start_maintenance(room_no, p.text(p.body(), "note"))
    return ok()


@bp.post("/<room_no>/maintenance/finish")
@login_required
def finish_maintenance(room_no: str):
    container().rooms.finish_maintenance(room_no)
    return ok()
