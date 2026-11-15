"""把 MySQL 的报错翻译成业务异常。

数据库的约束是最后一道防线：重复的房号、被引用而删不掉的房型、同一间房
重复开房，数据库都会拒绝，但它给出的是英文的错误码和消息。这里把它们变成
领域层的业务异常，消息是可以直接给操作员看的中文。

翻译在 db.py 的每一次执行里统一进行，所以仓储和用例不需要自己处理数据库
报错，也看不到 PyMySQL 的异常类型。

怎么认出是哪一条约束：MySQL 的报错里带着约束的名字（如 uk_account、
fk_ci_guest），下面按名字查表。约束的名字定义在 sql/initial.sql 里；
改了那边的约束名，这里要跟着改，否则只会得到一句通用的提示。
"""

from __future__ import annotations

import re

import pymysql

from domain.errors import (
    AlreadyExists,
    DomainError,
    InUse,
    NotFound,
    RoomNotAvailable,
    ValidationError,
)

# MySQL 错误码
DUPLICATE_ENTRY = 1062
ROW_IS_REFERENCED = 1451  # 删除或修改父记录，但还有子记录引用它
NO_REFERENCED_ROW = 1452  # 新增或修改子记录，但它引用的父记录不存在
SIGNAL_RAISED = 1644  # 触发器或存储过程里的 SIGNAL
CHECK_VIOLATED = 3819
COLUMN_CANNOT_BE_NULL = 1048
NO_DEFAULT_VALUE = 1364
DATA_TOO_LONG = 1406

# 唯一约束：报错里的键名（表名.键名）-> 提示
DUPLICATE_MESSAGES = {
    "room_type.uk_type_name": "房型名称已存在",
    "room.PRIMARY": "房号已存在",
    "guest.uk_id_card": "这个身份证号已经登记过",
    "sys_user.uk_account": "账号已存在",
}

# 外键：约束名 -> （父记录删不掉时的提示，引用的父记录不存在时的提示）
FOREIGN_KEY_MESSAGES = {
    "fk_room_type": ("还有客房属于这个房型，不能删除", "房型不存在"),
    "fk_res_guest": ("这位客人有预订记录，不能删除", "客人不存在"),
    "fk_res_type": ("有预订订了这个房型，不能删除", "房型不存在"),
    "fk_ci_guest": ("这位客人有入住记录，不能删除", "客人不存在"),
    "fk_ci_room": ("这间房有入住记录，不能删除", "房间不存在"),
    "fk_ci_user": ("这位操作员办理过入住单，不能删除", "操作员不存在"),
    "fk_ci_res": ("这张预订单已经办理过入住，不能删除", "预订单不存在"),
    "fk_charge_ci": ("这张入住单还有消费明细", "入住单不存在"),
}

_KEY_NAME = re.compile(r"for key '([^']+)'")
_CONSTRAINT_NAME = re.compile(r"CONSTRAINT `([^`]+)`")
_CHECK_NAME = re.compile(r"Check constraint '([^']+)'")
_COLUMN_NAME = re.compile(r"(?:Column|Field|column) '([^']+)'")


def translate(exc: pymysql.MySQLError) -> Exception:
    """给出应该抛出的异常。认不出来的报错原样返回。"""
    if not exc.args or not isinstance(exc.args[0], int):
        return exc
    code = exc.args[0]
    message = str(exc.args[1]) if len(exc.args) > 1 else ""

    if code == DUPLICATE_ENTRY:
        key = _first(_KEY_NAME, message)
        return AlreadyExists(DUPLICATE_MESSAGES.get(key, "已经存在相同的数据"))

    if code == ROW_IS_REFERENCED:
        name = _first(_CONSTRAINT_NAME, message)
        return InUse(FOREIGN_KEY_MESSAGES.get(name, ("这条数据还被其它数据引用，不能删除", ""))[0])

    if code == NO_REFERENCED_ROW:
        name = _first(_CONSTRAINT_NAME, message)
        return NotFound(FOREIGN_KEY_MESSAGES.get(name, ("", "引用的数据不存在"))[1])

    if code == SIGNAL_RAISED:
        # 目前唯一会 SIGNAL 的是 trg_checkin_no_double，消息本身就是中文
        return RoomNotAvailable(message or "该房间已有在住客人，不能重复开房")

    if code == CHECK_VIOLATED:
        # 领域层在写库之前就校验过，走到这里说明有校验漏掉了；带上约束名便于排查
        name = _first(_CHECK_NAME, message)
        return ValidationError(f"数据不符合要求（{name}）" if name else "数据不符合要求")

    if code in (COLUMN_CANNOT_BE_NULL, NO_DEFAULT_VALUE):
        column = _first(_COLUMN_NAME, message)
        return ValidationError(f"缺少必填的数据（{column}）" if column else "缺少必填的数据")

    if code == DATA_TOO_LONG:
        column = _first(_COLUMN_NAME, message)
        return ValidationError(f"内容太长（{column}）" if column else "内容太长")

    return exc


def is_translated(error: BaseException) -> bool:
    return isinstance(error, DomainError)


def _first(pattern: re.Pattern, text: str) -> str:
    match = pattern.search(text)
    return match.group(1) if match else ""
