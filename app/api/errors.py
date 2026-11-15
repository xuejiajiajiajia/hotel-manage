"""统一的错误处理：把业务异常翻译成状态码和 {"error": "..."}。

各接口函数里不写 try，出了错直接让异常冒上来，到这里统一处理。
对应关系见 docs/api.md。
"""

from __future__ import annotations

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from application.errors import InvalidCredentials, SandboxNotFound
from domain.errors import DomainError, NotFound, PermissionDenied, ValidationError

from .context import Unauthorized

# 从上往下找第一个匹配的；没列出的业务异常（唯一性冲突、被引用、状态不允许、
# 房间不可用、房量不够、推演库不存在）都是 409
STATUS = (
    (ValidationError, 400),
    (InvalidCredentials, 401),
    (PermissionDenied, 403),
    (NotFound, 404),
)
CONFLICT = 409

HTTP_MESSAGES = {
    404: "接口不存在",
    405: "这个接口不支持该请求方法",
    413: "请求体太大",
    415: "请求体必须是 JSON",
}


def _error(message: str, status: int, code: str | None = None):
    payload = {"error": message}
    if code:
        payload["code"] = code
    return jsonify(payload), status


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(DomainError)
    def domain_error(exc: DomainError):
        status = next((code for kind, code in STATUS if isinstance(exc, kind)), CONFLICT)
        code = SandboxNotFound.code if isinstance(exc, SandboxNotFound) else None
        return _error(exc.message, status, code)

    @app.errorhandler(Unauthorized)
    def unauthorized(exc: Unauthorized):
        return _error(exc.message, 401)

    @app.errorhandler(HTTPException)
    def http_error(exc: HTTPException):
        status = exc.code or 500
        return _error(HTTP_MESSAGES.get(status, exc.name), status)

    @app.errorhandler(Exception)
    def unexpected(exc: Exception):
        app.logger.exception("处理请求时出错")
        return _error("服务器内部错误", 500)
