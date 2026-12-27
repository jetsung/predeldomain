import pytest

from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import ParseError
from predeldomain.platform.base import Platform
from predeldomain.platform.base import RateLimitedError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.pool.memory import MemoryQueue
from predeldomain.query.worker import BACKOFF_BASE
from predeldomain.query.worker import BACKOFF_CAP
from predeldomain.query.worker import Clock
from predeldomain.query.worker import Worker

"""
worker 测试：脚本化假平台 + 可注入时钟
"""


class FakeClock(Clock):
    def __init__(self):
        self.now = 1000.0
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class ScriptPlatform(Platform):
    """按脚本返回结论或抛出异常，并记录每次查询的域名。"""

    name = 'script'

    def __init__(self, script, min_interval: float = 0.0):
        self.script = list(script)
        self.checked: list[str] = []
        self.min_interval = min_interval

    def check(self, domain: str) -> Verdict:
        self.checked.append(domain)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _make(script, domains, delay=0.0, min_interval=0.0):
    queue = MemoryQueue()
    queue.reset(domains)
    clock = FakeClock()
    platform = ScriptPlatform(script, min_interval=min_interval)
    worker = Worker(platform, queue, delay=delay, clock=clock)
    return worker, platform, queue, clock


def test_success_completes_and_calls_on_result():
    worker, platform, queue, clock = _make(
        [Verdict.AVAILABLE, Verdict.UNAVAILABLE], ['a.top', 'b.top']
    )
    results = []
    worker.on_result = lambda d, v, p: results.append((d, v, p))
    worker.run()

    assert platform.checked == ['a.top', 'b.top']
    assert results == [
        ('a.top', Verdict.AVAILABLE, 'script'),
        ('b.top', Verdict.UNAVAILABLE, 'script'),
    ]
    assert queue.pending() == []


def test_first_request_does_not_wait():
    worker, _, _, clock = _make([Verdict.AVAILABLE], ['a.top'], delay=5.0)
    worker.run()
    assert clock.sleeps == []  # 只有一个请求，无需等待


def test_delay_between_requests():
    worker, _, _, clock = _make(
        [Verdict.AVAILABLE, Verdict.AVAILABLE], ['a.top', 'b.top'], delay=3.0
    )
    worker.run()
    # 第二次请求前补足 3 秒间隔（首次不等待）
    assert clock.sleeps == [3.0]


def test_interval_is_max_of_delay_and_platform_min_interval():
    worker, _, _, clock = _make(
        [Verdict.AVAILABLE, Verdict.AVAILABLE],
        ['a.top', 'b.top'],
        delay=3.0,
        min_interval=12 * 60,
    )
    worker.run()
    assert clock.sleeps == [12 * 60]


def test_elapsed_time_is_deducted():
    """check 耗时计入间隔。"""
    queue = MemoryQueue()
    queue.reset(['a.top', 'b.top'])
    clock = FakeClock()

    class TimedPlatform(ScriptPlatform):
        def check(self, domain):
            clock.now += 2.0  # 查询耗时 2 秒
            return super().check(domain)

    platform = TimedPlatform([Verdict.AVAILABLE, Verdict.AVAILABLE])
    worker = Worker(platform, queue, delay=3.0, clock=clock)
    worker.run()
    assert clock.sleeps == [1.0]  # 3 秒间隔 - 已耗 2 秒


def test_transient_error_releases_domain():
    worker, _, queue, _ = _make(
        [TransientError('超时'), Verdict.AVAILABLE], ['a.top', 'b.top']
    )
    worker.run()
    # a.top 回池且没有其它平台，最终残留在队列
    assert queue.pending() == ['a.top']


def test_parse_error_releases_domain():
    worker, _, queue, _ = _make(
        [ParseError('无法解析'), Verdict.AVAILABLE], ['a.top', 'b.top']
    )
    worker.run()
    assert queue.pending() == ['a.top']


def test_rate_limit_backoff_doubles():
    script = [RateLimitedError('限流'), RateLimitedError('限流'), Verdict.AVAILABLE]
    worker, _, queue, clock = _make(script, ['a.top', 'b.top', 'c.top'])
    worker.run()
    assert clock.sleeps[:2] == [BACKOFF_BASE, BACKOFF_BASE * 2]


def test_rate_limit_backoff_capped():
    script = [RateLimitedError('限流')] * 4 + [Verdict.AVAILABLE]
    worker, _, _, clock = _make(script, ['a.top', 'b.top', 'c.top', 'd.top', 'e.top'])
    worker.run()
    expected = [30.0, 60.0, 120.0, min(240.0, BACKOFF_CAP)]
    assert clock.sleeps == expected


def test_rate_limit_streak_disables_after_five():
    script = [RateLimitedError('限流')] * 5 + [Verdict.AVAILABLE]
    worker, platform, queue, _ = _make(script, [f'{i}.top' for i in range(10)])
    worker.run()
    assert not worker.enabled
    assert len(platform.checked) == 5
    # 5 个失败回池 + 5 个未领取
    assert len(queue.pending()) == 10


def test_success_resets_rate_limit_streak():
    script = [
        RateLimitedError('限流'),
        Verdict.AVAILABLE,
        RateLimitedError('限流'),
        Verdict.AVAILABLE,
    ]
    worker, platform, _, clock = _make(script, ['a.top', 'b.top', 'c.top', 'd.top'])
    worker.run()
    # 连续计数被成功查询清零：两次退避都是首档 30 秒
    assert clock.sleeps == [BACKOFF_BASE, BACKOFF_BASE]
    assert worker.enabled


def test_config_error_releases_and_disables():
    worker, platform, queue, _ = _make(
        [ConfigError('密钥被拒'), Verdict.AVAILABLE],
        ['a.top', 'b.top'],
    )
    worker.run()
    assert not worker.enabled
    assert len(platform.checked) == 1
    # a.top 回池，b.top 未被查询
    assert sorted(queue.pending()) == ['a.top', 'b.top']


def test_platform_min_interval_declared_by_nic():
    """nic 平台的最小间隔由平台声明而不是 worker。"""
    from predeldomain.platform.nic import NicTopPlatform

    assert NicTopPlatform.min_interval >= 12 * 60


def test_unexpected_error_propagates():
    """非 PlatformError 的异常（编程错误）不被吞掉。"""
    worker, _, _, _ = _make([KeyError('bug')], ['a.top'])
    with pytest.raises(KeyError):
        worker.run()
