import sys
import time

from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import Platform
from predeldomain.platform.base import PlatformError
from predeldomain.platform.base import RateLimitedError
from predeldomain.pool.base import ClaimState
from predeldomain.pool.base import DomainQueue

"""
平台查询线程：每个平台独占一个线程，循环「领取 → 等够间隔 → 查询 → 回报」
"""

#: 限流退避：首次 30 秒，逐次翻倍，上限 15 分钟
BACKOFF_BASE = 30.0
BACKOFF_CAP = 15 * 60.0

#: 连续被限流达到该次数后停用平台
MAX_RATE_LIMIT_STREAK = 5

#: 暂无可领取时的等待时长（秒）
BLOCKED_WAIT = 0.5


class Clock:
    """可注入的时钟；测试用假时钟替换。"""

    def time(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class Worker:
    """单个平台的查询线程。"""

    def __init__(
        self,
        platform: Platform,
        queue: DomainQueue,
        delay: float = 3.0,
        clock: Clock | None = None,
        on_result=None,
        store=None,
    ):
        self.platform = platform
        self.queue = queue
        self.delay = delay
        self.clock = clock or Clock()
        self.on_result = on_result
        #: 结果池；None 表示关闭结果复用（不读也不写）
        self.store = store
        self.enabled = True

    @property
    def name(self) -> str:
        return self.platform.name

    def _interval(self) -> float:
        """相邻两次请求的最小间隔：用户延迟与平台声明的较大者。"""
        return max(self.delay, self.platform.min_interval)

    def _disable(self, reason: str) -> None:
        self.enabled = False
        print(f'平台 {self.name} 已停用: {reason}', file=sys.stderr)

    def run(self) -> None:
        backoff: float | None = None
        rate_limit_streak = 0
        last_request_at: float | None = None

        while self.enabled:
            if backoff is not None:
                self.clock.sleep(backoff)
                backoff = None

            state, domain = self.queue.claim(self.name)
            if state is ClaimState.DONE:
                break
            if state is ClaimState.BLOCKED:
                self.queue.wait_for_change(BLOCKED_WAIT)
                continue

            interval = self._interval()
            if last_request_at is not None:
                remaining = interval - (self.clock.time() - last_request_at)
                if remaining > 0:
                    self.clock.sleep(remaining)
            last_request_at = self.clock.time()

            try:
                verdict = self.platform.check(domain)
            except RateLimitedError as e:
                rate_limit_streak += 1
                self.queue.release(domain, self.name)
                if rate_limit_streak >= MAX_RATE_LIMIT_STREAK:
                    self._disable(f'连续 {rate_limit_streak} 次被限流')
                    break
                backoff = min(BACKOFF_BASE * 2 ** (rate_limit_streak - 1), BACKOFF_CAP)
                print(
                    f'平台 {self.name} 被限流（{e}），退避 {backoff:.0f} 秒',
                    file=sys.stderr,
                )
                continue
            except ConfigError as e:
                self.queue.release(domain, self.name)
                self._disable(str(e))
                break
            except PlatformError as e:
                self.queue.release(domain, self.name)
                print(
                    f'平台 {self.name} 查询 {domain} 失败（{e.reason}），回池',
                    file=sys.stderr,
                )
                continue

            if self.store is not None:
                self.store.store(domain, verdict, self.name)
            self.queue.complete(domain, verdict, self.name)
            rate_limit_streak = 0
            if self.on_result is not None:
                self.on_result(domain, verdict, self.name)
