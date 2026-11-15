"""业务异常。

领域层和应用层只抛这里的异常；api 层统一把它们翻译成 HTTP 状态码，
infrastructure 层负责把数据库报错（触发器、外键、CHECK）翻译成它们。
每个异常的消息都是可以直接给前台操作员看的中文。
"""

from __future__ import annotations


class DomainError(Exception):
    """所有业务异常的基类。"""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ValidationError(DomainError):
    """输入的数据本身不合法：缺字段、格式不对、数值越界。"""


class NotFound(DomainError):
    """要操作的对象不存在。"""


class AlreadyExists(DomainError):
    """唯一性冲突：房号、房型名、账号、证件号已被占用。"""


class InvalidState(DomainError):
    """对象当前的状态不允许这个操作，例如给已退房的入住单加消费。"""


class RoomNotAvailable(InvalidState):
    """这间房现在不能开房（已入住、待清扫或维修）。"""


class NoAvailability(DomainError):
    """这个房型在所选日期内剩余间数不够。"""


class InUse(DomainError):
    """对象还被别的数据引用，不能删除，例如有客房在用的房型。"""


class PermissionDenied(DomainError):
    """当前操作员的角色无权做这件事。"""
