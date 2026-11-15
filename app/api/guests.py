"""客人档案。"""

from __future__ import annotations

from flask import Blueprint

from domain.values import MemberLevel

from . import parsing as p
from . import serializers as to
from .context import admin_required, container, created, login_required, ok

bp = Blueprint("guests", __name__, url_prefix="/api/guests")


def _fields(data: dict) -> tuple:
    return (
        p.text(data, "guest_name"),
        p.text(data, "gender"),
        p.text(data, "phone"),
        p.text(data, "id_card"),
        p.text(data, "member_level") or MemberLevel.NORMAL,
    )


@bp.get("")
@login_required
def search():
    keyword = p.query().get("keyword") or None
    return ok([to.guest(g) for g in container().guests.search(keyword)])


@bp.post("")
@login_required
def create():
    return created({"guest_id": container().guests.create(*_fields(p.body()))})


@bp.put("/<int:guest_id>")
@login_required
def update(guest_id: int):
    container().guests.update(guest_id, *_fields(p.body()))
    return ok()


@bp.delete("/<int:guest_id>")
@admin_required
def delete(guest_id: int):
    container().guests.delete(guest_id)
    return ok()
