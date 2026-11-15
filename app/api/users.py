"""操作员管理。全部接口仅管理员可用。"""

from __future__ import annotations

from flask import Blueprint

from . import parsing as p
from . import serializers as to
from .context import admin_required, container, created, current_user, ok

bp = Blueprint("users", __name__, url_prefix="/api/users")


@bp.get("")
@admin_required
def list_all():
    return ok([to.user(u) for u in container().users.list_all()])


@bp.post("")
@admin_required
def create():
    data = p.body()
    user_id = container().users.create(
        p.text(data, "account"),
        p.text(data, "password", required=True),
        p.text(data, "real_name"),
        p.text(data, "role", required=True),
    )
    return created({"user_id": user_id})


@bp.put("/<int:user_id>")
@admin_required
def update(user_id: int):
    data = p.body()
    container().users.update(user_id, p.text(data, "real_name"), p.text(data, "role", required=True))
    return ok()


@bp.post("/<int:user_id>/password")
@admin_required
def reset_password(user_id: int):
    container().users.reset_password(user_id, p.text(p.body(), "password", required=True))
    return ok()


@bp.delete("/<int:user_id>")
@admin_required
def delete(user_id: int):
    # 第二个参数是“谁在操作”：用例据此拒绝删除当前登录的账号
    container().users.delete(user_id, current_user().user_id)
    return ok()
