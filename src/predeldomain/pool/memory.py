import time
from collections import OrderedDict
from threading import Condition
from threading import Lock

from predeldomain.platform.base import Verdict
from predeldomain.pool.base import ClaimState
from predeldomain.pool.base import DomainQueue
from predeldomain.pool.base import ResultStore
from predeldomain.pool.base import StoredResult

"""
进程内存实现
"""

DEFAULT_TTL = 3600.0


class MemoryQueue(DomainQueue):
    """进程内存待查队列。

    领取、完成、回池都在同一把锁内完成（含无可领取与在途数的联合判定），
    等待通过 Condition 唤醒。
    """

    def __init__(self):
        self._lock = Lock()
        self._cond = Condition(self._lock)
        self._queue: OrderedDict[str, None] = OrderedDict()
        self._inflight: dict[str, str] = {}
        self._tried: dict[str, set[str]] = {}

    def reset(self, domains: list[str]) -> None:
        with self._lock:
            self._queue = OrderedDict((d, None) for d in domains)
            self._inflight.clear()
            self._tried.clear()
            self._cond.notify_all()

    def claim(self, platform_name: str) -> tuple[ClaimState, str | None]:
        with self._lock:
            for domain in self._queue:
                if platform_name not in self._tried.get(domain, set()):
                    del self._queue[domain]
                    self._inflight[domain] = platform_name
                    return ClaimState.CLAIMED, domain

            if self._inflight:
                return ClaimState.BLOCKED, None
            return ClaimState.DONE, None

    def complete(self, domain: str, verdict: Verdict, platform_name: str) -> None:
        with self._lock:
            self._inflight.pop(domain, None)
            self._queue.pop(domain, None)
            self._cond.notify_all()

    def release(self, domain: str, platform_name: str) -> None:
        with self._lock:
            self._inflight.pop(domain, None)
            self._tried.setdefault(domain, set()).add(platform_name)
            self._queue[domain] = None
            self._cond.notify_all()

    def pending(self) -> list[str]:
        with self._lock:
            return list(self._queue)

    def wait_for_change(self, timeout: float) -> None:
        with self._cond:
            self._cond.wait(timeout)


class MemoryResultStore(ResultStore):
    """进程内存结果存储；程序结束后不保留。"""

    def __init__(self, ttl: float = DEFAULT_TTL):
        self._ttl = ttl
        self._results: dict[str, StoredResult] = {}

    def get(self, domain: str) -> StoredResult | None:
        result = self._results.get(domain)
        if result is None:
            return None
        if time.time() - result.checked_at >= self._ttl:
            del self._results[domain]
            return None
        return result

    def store(self, domain: str, verdict: Verdict, platform_name: str) -> None:
        self._results[domain] = StoredResult(
            verdict=verdict, platform=platform_name, checked_at=time.time()
        )
