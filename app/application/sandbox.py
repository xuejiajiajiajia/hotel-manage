"""推演管理的接口。

推演库怎么复制、怎么删是基础设施层的事（infrastructure/sandbox.py）。
应用层只说明自己需要哪几个操作，这样 api 层可以通过它来操作推演库，
而不必直接依赖基础设施层。

推演的含义、两种模式、时间只能往前等规则见 docs/architecture.md 的
“时间与推演”。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Protocol


class SandboxState(Protocol):
    created_at: datetime  # 创建时的真实时间
    offset: timedelta  # 已经往前拨了多少
    now: datetime  # 当前的推演时间


class SandboxManager(Protocol):
    def exists(self) -> bool: ...

    def status(self) -> SandboxState | None:
        """推演库的状态；不存在返回 None。"""
        ...

    def create(self) -> SandboxState:
        """把真实库复制成推演库。已有则先丢弃再建。"""
        ...

    def advance(self, delta: timedelta) -> SandboxState:
        """把推演时间往前拨。只能向前；推演库不存在时抛 SandboxNotFound。"""
        ...

    def discard(self) -> bool:
        """删除推演库。原本就不存在时返回 False。"""
        ...
