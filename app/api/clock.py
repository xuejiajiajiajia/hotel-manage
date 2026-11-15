"""后端的当前时间。页面刚打开、切换模式之后前端各取一次；平时靠每个响应的 X-Now。"""

from __future__ import annotations

from flask import Blueprint, g

from . import serializers as to
from .context import container, ok

bp = Blueprint("clock", __name__, url_prefix="/api/clock")


@bp.get("")
def clock():
    now = container().clock.now()
    return ok({"now": to.clock_time(now), "today": to.day(now.date()), "mode": g.mode})
