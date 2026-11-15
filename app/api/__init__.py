"""API 层：把 HTTP 请求翻译成对用例的调用，把结果翻译成 JSON。

这一层负责：解析请求、检查是否登录和是否管理员、序列化、把业务异常翻译成状态码、
给每个响应写上 X-Now。不做业务判断，不写 SQL，不自己连数据库。
接口协议见 docs/api.md。
"""

from __future__ import annotations

from flask import Flask

from . import (
    auth,
    availability,
    clock,
    guests,
    reports,
    reservations,
    room_types,
    rooms,
    sandbox,
    stays,
    users,
)
from . import serializers as to
from .context import begin_request, close_request, response_time
from .errors import register_error_handlers

BLUEPRINTS = (
    auth.bp,
    clock.bp,
    sandbox.bp,
    room_types.bp,
    rooms.bp,
    guests.bp,
    users.bp,
    availability.bp,
    reservations.bp,
    stays.bp,
    reports.bp,
)


def register_api(app: Flask) -> None:
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)
    register_error_handlers(app)

    app.before_request(begin_request)
    app.teardown_request(close_request)

    @app.after_request
    def write_now(response):
        """每个响应都带上后端的当前时间，成功和失败都带。"""
        try:
            response.headers["X-Now"] = to.clock_time(response_time())
        except Exception:  # 连不上数据库时取不到时间：响应照常返回，只是没有这个头
            app.logger.exception("取不到当前时间，响应没有 X-Now")
        return response
