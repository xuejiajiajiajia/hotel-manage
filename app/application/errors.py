"""应用层的异常。和领域层的业务异常一样，消息是可以直接给操作员看的中文。"""

from __future__ import annotations

from domain.errors import DomainError


class SandboxNotFound(DomainError):
    """请求要在推演模式下工作，但推演库不存在。

    api 层返回 409，并带上 code，前端据此提示并切回正常模式。
    """

    code = "SANDBOX_NOT_FOUND"

    def __init__(self, message: str = "推演尚未开始") -> None:
        super().__init__(message)


class InvalidCredentials(DomainError):
    """登录失败。账号不存在和密码不对给同一句话，不让人据此试出哪些账号存在。

    api 层返回 401。
    """

    def __init__(self, message: str = "账号或密码不正确") -> None:
        super().__init__(message)
