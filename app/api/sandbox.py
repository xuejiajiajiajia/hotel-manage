"""对推演库本身的操作：查看、创建、往前拨、丢弃。

和其他接口不同的地方（见 docs/api.md）：
    - 带不带 X-Mode 都能调用，推演库不存在也不会因此被拒绝；
    - 登录和管理员身份按真实库判断（context.begin_request 里定的）；
    - X-Now 取操作完成之后的时间。
"""

from __future__ import annotations

from datetime import timedelta

from flask import Blueprint, g

from application.sandbox import SandboxState
from domain.errors import ValidationError

from . import parsing as p
from . import serializers as to
from .context import SIM, admin_required, created, login_required, ok, sandbox

bp = Blueprint("sandbox", __name__, url_prefix="/api/sandbox")


def _after(state: SandboxState | None) -> dict:
    """操作完成后：推演模式的请求，X-Now 用推演库此刻的时间。"""
    if g.mode == SIM and state is not None:
        g.x_now = state.now
    return to.sandbox(state)


@bp.get("")
@login_required
def status():
    return ok(_after(sandbox().status()))


@bp.post("")
@admin_required
def create():
    return created(_after(sandbox().create()))


@bp.post("/advance")
@admin_required
def advance():
    seconds = p.integer(p.body(), "seconds")
    if seconds <= 0:
        raise ValidationError("seconds 应为正整数：推演时间只能往前拨")
    return ok(_after(sandbox().advance(timedelta(seconds=seconds))))


@bp.delete("")
@admin_required
def discard():
    sandbox().discard()
    return ok()
