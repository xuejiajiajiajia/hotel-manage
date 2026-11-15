"""房型。"""

from __future__ import annotations

from flask import Blueprint

from . import parsing as p
from . import serializers as to
from .context import admin_required, container, created, login_required, ok

bp = Blueprint("room_types", __name__, url_prefix="/api/room-types")


def _fields(data: dict) -> tuple:
    return (
        p.text(data, "type_name"),
        p.integer(data, "bed_count"),
        p.integer(data, "max_guests"),
        p.amount(data, "price"),
        p.text(data, "description"),
    )


@bp.get("")
@login_required
def list_all():
    return ok([to.room_type(t) for t in container().room_types.list_all()])


@bp.post("")
@admin_required
def create():
    return created({"type_id": container().room_types.create(*_fields(p.body()))})


@bp.put("/<int:type_id>")
@admin_required
def update(type_id: int):
    container().room_types.update(type_id, *_fields(p.body()))
    return ok()


@bp.delete("/<int:type_id>")
@admin_required
def delete(type_id: int):
    container().room_types.delete(type_id)
    return ok()
