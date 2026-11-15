"""用例里反复用到的小工具。"""

from __future__ import annotations

from typing import TypeVar

from domain.errors import NotFound

T = TypeVar("T")


def require(found: T | None, message: str) -> T:
    """仓储的 get 找不到时返回 None；用例里要的是“找不到就报错”。"""
    if found is None:
        raise NotFound(message)
    return found
