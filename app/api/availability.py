"""房量查询。"""

from __future__ import annotations

from flask import Blueprint

from . import parsing as p
from . import serializers as to
from .context import container, login_required, ok

bp = Blueprint("availability", __name__, url_prefix="/api/availability")


@bp.get("")
@login_required
def by_type():
    q = p.query()
    rows = container().availability.by_type(
        p.day(q, "arrive_date"), p.day(q, "leave_date"), p.integer(q, "exclude_res_id", required=False)
    )
    return ok([to.type_availability(a) for a in rows])


@bp.get("/<int:type_id>/nightly")
@login_required
def nightly(type_id: int):
    q = p.query()
    rows = container().availability.nightly(type_id, p.day(q, "arrive_date"), p.day(q, "leave_date"))
    return ok([to.night_availability(n) for n in rows])
