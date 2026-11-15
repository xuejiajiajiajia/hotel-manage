"""报表：营收、在住客人的预计收入。仅管理员可用。"""

from __future__ import annotations

from flask import Blueprint

from . import parsing as p
from . import serializers as to
from .context import admin_required, container, ok

bp = Blueprint("reports", __name__, url_prefix="/api/reports")


@bp.get("/revenue")
@admin_required
def revenue():
    q = p.query()
    return ok(to.revenue(container().reports.revenue(p.day(q, "from"), p.day(q, "to"))))


@bp.get("/in-house-estimate")
@admin_required
def in_house_estimate():
    return ok(to.in_house_estimate(container().reports.in_house_estimate()))
