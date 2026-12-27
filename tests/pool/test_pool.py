import threading

import pytest

from predeldomain.platform.base import Verdict
from predeldomain.pool.base import ClaimState
from predeldomain.pool.memory import MemoryQueue
from predeldomain.pool.redis_pool import RedisQueue

"""
池的同一组用例在内存与 fakeredis 两种实现上运行（参数化夹具）。
"""

IMPLEMENTATIONS = ['memory', 'redis']


@pytest.fixture(params=IMPLEMENTATIONS)
def make_queue(request, fake_redis):
    def _make() -> MemoryQueue | RedisQueue:
        if request.param == 'memory':
            return MemoryQueue()
        return RedisQueue(fake_redis, 'test:top:2026-12-27')

    return _make


def claim_all(queue, platform: str) -> list[str]:
    """领到空为止。"""
    claimed = []
    while True:
        state, domain = queue.claim(platform)
        if state is not ClaimState.CLAIMED:
            return claimed
        claimed.append(domain)


def test_reset_and_pending(make_queue):
    queue = make_queue()
    queue.reset(['a.top', 'b.top', 'c.top'])
    assert queue.pending() == ['a.top', 'b.top', 'c.top']


def test_reset_clears_leftover_state(make_queue):
    queue = make_queue()
    queue.reset(['a.top', 'b.top'])
    queue.claim('p1')
    queue.release('a.top', 'p1')  # p1 已在 a.top 上失败

    queue.reset(['a.top', 'b.top'])
    # 遗留的失败记录已清除：p1 可以重新领取 a.top
    assert claim_all(queue, 'p1') == ['a.top', 'b.top']


def test_claim_is_exclusive(make_queue):
    queue = make_queue()
    queue.reset(['only.top'])
    assert queue.claim('p1') == (ClaimState.CLAIMED, 'only.top')
    assert queue.claim('p2')[0] is ClaimState.BLOCKED


def test_claim_fifo_order(make_queue):
    queue = make_queue()
    queue.reset(['a.top', 'b.top', 'c.top'])
    assert queue.claim('p1') == (ClaimState.CLAIMED, 'a.top')
    assert queue.claim('p1') == (ClaimState.CLAIMED, 'b.top')
    assert queue.claim('p1') == (ClaimState.CLAIMED, 'c.top')


def test_release_returns_for_other_platforms(make_queue):
    queue = make_queue()
    queue.reset(['a.top', 'b.top'])
    queue.claim('p1')
    queue.release('a.top', 'p1')

    # p2 能领到回池的 a.top（可能先领到 b.top）
    p2_got = claim_all(queue, 'p2')
    assert 'a.top' in p2_got
    # p1 在 a.top 上失败过，领不到它
    p1_got = claim_all(queue, 'p1')
    assert 'a.top' not in p1_got


def test_same_platform_never_reclaims_failed_domain(make_queue):
    queue = make_queue()
    queue.reset(['a.top'])
    queue.claim('p1')
    queue.release('a.top', 'p1')
    # p1 是唯一平台且已在 a.top 上失败：无可领取
    assert queue.claim('p1') == (ClaimState.DONE, None)


def test_done_when_nothing_pending_or_inflight(make_queue):
    queue = make_queue()
    queue.reset([])
    assert queue.claim('p1') == (ClaimState.DONE, None)

    queue.reset(['a.top'])
    queue.claim('p1')
    assert queue.claim('p2') == (ClaimState.BLOCKED, None)
    queue.complete('a.top', Verdict.AVAILABLE, 'p1')
    assert queue.claim('p2') == (ClaimState.DONE, None)


def test_complete_removes_from_pending(make_queue):
    queue = make_queue()
    queue.reset(['a.top', 'b.top'])
    queue.claim('p1')
    queue.complete('a.top', Verdict.AVAILABLE, 'p1')
    assert queue.pending() == ['b.top']


def test_concurrent_claim_same_domain(make_queue):
    """两个线程同时领取最后一个域名，只有一个成功。"""
    queue = make_queue()
    queue.reset(['last.top'])
    barrier = threading.Barrier(2, timeout=5)
    results = []

    def worker(platform):
        barrier.wait()
        results.append(queue.claim(platform))

    threads = [threading.Thread(target=worker, args=(f'p{i}',)) for i in (1, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    claimed = [r for r in results if r[0] is ClaimState.CLAIMED]
    blocked = [r for r in results if r[0] is ClaimState.BLOCKED]
    assert len(claimed) == 1
    assert claimed[0][1] == 'last.top'
    assert len(blocked) == 1


def test_redis_keys_use_namespace_prefix(fake_redis):
    queue = RedisQueue(fake_redis, 'top:2026-12-27')
    queue.reset(['a.top'])
    queue.claim('p1')
    keys = fake_redis.keys()
    assert keys
    assert all(key.startswith('predeldomain:') for key in keys)
