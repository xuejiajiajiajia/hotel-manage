"""登录、退出、当前操作员、修改自己的密码。"""

from __future__ import annotations

from flask import Blueprint

from . import parsing as p
from . import serializers as to
from .context import container, current_user, log_in, log_out, login_required, ok

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@bp.post("/login")
def login():
    data = p.body()
    user = container().auth.login(p.text(data, "account", required=True), p.text(data, "password", required=True))
    log_in(user)
    return ok(to.user(user))


@bp.post("/logout")
def logout():
    log_out()
    return ok()


@bp.get("/me")
@login_required
def me():
    return ok(to.user(current_user()))


@bp.post("/password")
@login_required
def change_password():
    data = p.body()
    container().auth.change_own_password(
        current_user().user_id,
        p.text(data, "old_password", required=True),
        p.text(data, "new_password", required=True),
    )
    return ok()
