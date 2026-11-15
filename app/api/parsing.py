"""把请求里的 JSON 和查询参数变成用例要的基本类型（int、str、date、Decimal）。

这里只管“格式对不对”：缺字段、不是整数、不是日期。数值是否合理、名称是否为空
这些规则在领域层。格式不对抛 ValidationError，由统一的错误处理器转成 400。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any, TypeVar

from flask import request

from domain.errors import ValidationError

E = TypeVar("E", bound=Enum)


def body() -> dict[str, Any]:
    """请求体。必须是一个 JSON 对象；没有请求体按空对象处理。

    小数直接读成 Decimal，不经过 float，金额不会带上浮点误差。
    """
    raw = request.get_data()
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw, parse_float=Decimal)
    except (ValueError, UnicodeDecodeError):
        raise ValidationError("请求体不是有效的 JSON") from None
    if not isinstance(data, dict):
        raise ValidationError("请求体必须是一个 JSON 对象")
    return data


def query() -> Mapping[str, str]:
    return request.args


def _get(source: Mapping[str, Any], name: str, required: bool) -> Any:
    value = source.get(name)
    if value is None or value == "":
        if required:
            raise ValidationError(f"缺少 {name}")
        return None
    return value


def integer(source: Mapping[str, Any], name: str, required: bool = True) -> int | None:
    value = _get(source, name, required)
    if value is None:
        return None
    return _to_int(value, name)


def _to_int(value: Any, name: str) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value)
    raise ValidationError(f"{name} 应为整数")


def text(source: Mapping[str, Any], name: str, required: bool = False) -> str | None:
    """字符串。默认可以不给：是否允许为空由领域层判断并给出提示。"""
    value = source.get(name)
    if value is None:
        if required:
            raise ValidationError(f"缺少 {name}")
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{name} 应为字符串")
    return value


def day(source: Mapping[str, Any], name: str, required: bool = True) -> date | None:
    value = _get(source, name, required)
    if value is None:
        return None
    try:
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError(f"{name} 应为 YYYY-MM-DD 格式的日期") from None


def amount(source: Mapping[str, Any], name: str, required: bool = True) -> Decimal | int | str | None:
    """金额。数字或数字字符串都收，是否有效、保留几位由领域层的 money() 处理。"""
    value = _get(source, name, required)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, Decimal, str)):
        raise ValidationError(f"{name} 应为数字")
    return value


def choice(source: Mapping[str, Any], name: str, enum: type[E]) -> E | None:
    """可选的枚举值（用于列表的筛选条件）。"""
    value = _get(source, name, required=False)
    if value is None:
        return None
    try:
        return enum(value)
    except ValueError:
        allowed = " / ".join(item.value for item in enum)
        raise ValidationError(f"{name} 只能是 {allowed}") from None


def string_list(source: Mapping[str, Any], name: str) -> list[str]:
    value = source.get(name)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValidationError(f"{name} 应为字符串数组")
    return value


def integer_list(source: Mapping[str, Any], name: str) -> list[int] | None:
    value = source.get(name)
    if value is None:
        return None
    if not isinstance(value, list):
        raise ValidationError(f"{name} 应为整数数组")
    return [_to_int(item, name) for item in value]
