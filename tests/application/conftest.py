"""应用层测试的公共准备。

用例通过 Container 取得，背后是真实的仓储和测试库；每个测试在一个最后回滚的
事务里跑，时钟固定在今天中午。演练数据见 sql/demo_data.sql。
共用的日期和小函数在 tests_support.py。
"""

from __future__ import annotations

import pytest

from container import Container


@pytest.fixture
def app(tx, real_clock) -> Container:
    """一次“请求”：共用一个连接、一个固定的时间（今天中午）。"""
    return Container(tx, real_clock)
