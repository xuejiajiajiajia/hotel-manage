"""一次请求的公共部分：用哪个模式、这次请求的 Container、当前登录的是谁、响应怎么包。

数据库连接只从 container.open_container 取得，这里不自己连库。第一次用到时才打开，
请求结束时由 close_request 统一关闭。
"""

from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime
from functools import wraps

from flask import current_app, g, jsonify, request, session

from application.errors import SandboxNotFound
from container import Container, open_container, sandbox_manager
from domain.errors import NotFound
from domain.user import User

NORMAL, SIM = "normal", "sim"
SESSION_KEY = "user_id"


class Unauthorized(Exception):
    """没有登录，或者登录的账号已经不存在。返回 401。"""

    def __init__(self, message: str = "请先登录") -> None:
        super().__init__(message)
        self.message = message


# ---- 模式与连接 ----

def begin_request() -> None:
    """每个请求开始时：定下模式。

    g.mode     前端要求的模式，由请求头 X-Mode 决定；
    g.db_mode  这次请求连哪个库。推演管理的接口管的是推演库本身，一律连真实库。
    """
    g.mode = SIM if request.headers.get("X-Mode", "").strip().lower() == SIM else NORMAL
    g.db_mode = NORMAL if request.blueprint == "sandbox" else g.mode
    g.stack = ExitStack()


def close_request(_exc: BaseException | None = None) -> None:
    stack = g.pop("stack", None)
    if stack is not None:
        stack.close()


def _settings() -> dict | None:
    return current_app.config.get("DB_SETTINGS")


def _open(mode: str) -> Container:
    return g.stack.enter_context(open_container(mode, _settings()))


def container() -> Container:
    """这次请求的 Container。推演模式而推演库不存在时抛 SandboxNotFound。"""
    if "container" not in g:
        g.container = _open(g.db_mode)
    return g.container


def sandbox():
    return sandbox_manager(_settings())


def response_time() -> datetime:
    """写进 X-Now 的时间：和这次请求处理数据时用的是同一个“现在”。"""
    if "x_now" in g:  # 推演管理的接口在操作完成后自己定
        return g.x_now
    try:
        return container().clock.now()
    except SandboxNotFound:
        # 推演库不存在：给真实时间
        if "fallback" not in g:
            g.fallback = _open(NORMAL)
        return g.fallback.clock.now()


# ---- 登录与权限 ----

def log_in(user: User) -> None:
    session.clear()
    session[SESSION_KEY] = user.user_id


def log_out() -> None:
    session.clear()


def current_user() -> User:
    """当前登录的操作员。每个请求按 session 里的编号重新查一次。"""
    if "user" not in g:
        user_id = session.get(SESSION_KEY)
        if user_id is None:
            raise Unauthorized()
        try:
            g.user = container().auth.current_user(user_id)
        except NotFound:
            raise Unauthorized("登录已失效，请重新登录") from None
    return g.user


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        current_user()
        return view(*args, **kwargs)

    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        current_user().require_admin()
        return view(*args, **kwargs)

    return wrapper


# ---- 响应 ----

def ok(data=None, status: int = 200):
    return jsonify({"data": data}), status


def created(data=None):
    return ok(data, 201)
