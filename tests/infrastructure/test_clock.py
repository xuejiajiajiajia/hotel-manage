"""时钟：真实时间、推演时间、一次请求内固定。"""

from datetime import datetime, timedelta

import pytest

from application.clock import FrozenClock
from infrastructure.clock import SandboxClock, SystemClock, clock_for


def test_system_clock_is_now_truncated_to_seconds():
    before = datetime.now().replace(microsecond=0)
    now = SystemClock().now()
    assert now.microsecond == 0
    assert now.tzinfo is None  # 酒店当地时间，不带时区
    assert before <= now <= datetime.now()


def test_frozen_clock_reads_once(real_clock):
    frozen = FrozenClock(real_clock)
    first = frozen.now()
    real_clock.tick(hours=13)  # 真实时间走过了零点
    assert frozen.now() == first
    assert frozen.today() == first.date()  # 今天和现在来自同一次读取


def test_each_request_gets_its_own_frozen_clock(real_clock):
    earlier = FrozenClock(real_clock)
    earlier.now()
    real_clock.tick(minutes=5)
    assert FrozenClock(real_clock).now() == earlier.now() + timedelta(minutes=5)


def test_sandbox_clock_starts_at_real_time(sim, real_clock):
    clock = SandboxClock(sim, real_clock)
    assert clock.offset() == timedelta(0)
    assert clock.now() == real_clock.now()


def test_sandbox_clock_adds_the_offset(sim, sandbox, real_clock):
    sandbox.advance(timedelta(days=2, hours=3))
    clock = SandboxClock(sim, real_clock)
    assert clock.now() == real_clock.now() + timedelta(days=2, hours=3)


def test_sandbox_time_keeps_flowing_with_real_time(sim, sandbox, real_clock):
    sandbox.advance(timedelta(days=1))
    clock = SandboxClock(sim, real_clock)
    before = clock.now()
    real_clock.tick(minutes=10)
    assert clock.now() == before + timedelta(minutes=10)


def test_sandbox_clock_refuses_a_normal_connection(db):
    with pytest.raises(ValueError):
        SandboxClock(db)


def test_clock_for_picks_by_mode(db, sim):
    assert isinstance(clock_for(db), SystemClock)
    assert isinstance(clock_for(sim), SandboxClock)
