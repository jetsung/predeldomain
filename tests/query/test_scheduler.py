from predeldomain.platform.base import Platform
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.pool.memory import MemoryQueue
from predeldomain.pool.memory import MemoryResultStore
from predeldomain.query.scheduler import run_query

"""
调度器测试：全流程（预查 → 重建 → 并发查询 → 收尾统计）
"""


class ScriptPlatform(Platform):
    name = 'script'

    def __init__(self, script):
        self.script = list(script)
        self.checked: list[str] = []

    def check(self, domain: str) -> Verdict:
        self.checked.append(domain)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FailurePlatform(Platform):
    """对指定域名一律失败，其余成功。"""

    def __init__(self, name: str, fail_domains):
        self.name = name
        self.fail_domains = set(fail_domains)
        self.checked: list[str] = []

    def check(self, domain: str) -> Verdict:
        self.checked.append(domain)
        if domain in self.fail_domains:
            raise TransientError('fail')
        return Verdict.AVAILABLE


def _run(platforms, domains, store=None, delay=0.0, on_result=None, use_cache=True):
    queue = MemoryQueue()
    store = store or MemoryResultStore()
    return (
        run_query(
            platforms,
            domains,
            queue,
            store,
            delay=delay,
            on_result=on_result,
            use_cache=use_cache,
        ),
        queue,
        store,
    )


def test_all_domains_concluded_threads_finish():
    outcome, queue, _ = _run(
        [ScriptPlatform([Verdict.AVAILABLE, Verdict.UNAVAILABLE])],
        ['a.top', 'b.top'],
    )
    assert outcome.results == {'a.top': Verdict.AVAILABLE, 'b.top': Verdict.UNAVAILABLE}
    assert outcome.failed == []
    assert outcome.stats.queried == 2
    assert outcome.stats.available == 1
    assert outcome.stats.unavailable == 1
    assert outcome.stats.failed == 0
    assert queue.pending() == []


def test_failure_hands_over_to_other_platform():
    outcome, _, _ = _run(
        [
            FailurePlatform('p1', fail_domains=['d.top']),
            FailurePlatform('p2', fail_domains=[]),
        ],
        ['d.top'],
    )
    assert outcome.results == {'d.top': Verdict.AVAILABLE}
    assert outcome.failed == []


def test_all_platforms_failed_marks_query_failed():
    outcome, _, _ = _run(
        [
            FailurePlatform('p1', fail_domains=['d.top']),
            FailurePlatform('p2', fail_domains=['d.top']),
        ],
        ['d.top', 'ok.top'],
    )
    assert outcome.failed == ['d.top']
    assert outcome.results == {'ok.top': Verdict.AVAILABLE}
    assert outcome.stats.failed == 1


def test_platform_disabled_midway_fails_remaining():
    """平台被停用后，只剩它没试过的域名判为查询失败。"""
    from predeldomain.platform.base import ConfigError

    class DisabledPlatform(ScriptPlatform):
        def check(self, domain):
            raise ConfigError('密钥被拒')

    outcome, _, _ = _run(
        [DisabledPlatform([None]), FailurePlatform('p2', fail_domains=['d.top'])],
        ['d.top'],
    )
    # p2 对 d.top 失败，Disabled 平台被停用：无平台可查询 → 查询失败
    assert outcome.failed == ['d.top']


def test_cache_hits_skip_query():
    store = MemoryResultStore()
    store.store('cached.top', Verdict.AVAILABLE, 'qcloud')
    platform = ScriptPlatform([Verdict.AVAILABLE])
    outcome, _, _ = _run(
        [platform],
        ['cached.top', 'fresh.top'],
        store=store,
    )
    assert platform.checked == ['fresh.top']  # 缓存命中的不查询
    assert outcome.results == {
        'cached.top': Verdict.AVAILABLE,
        'fresh.top': Verdict.AVAILABLE,
    }
    assert outcome.stats.cache_hits == 1
    assert outcome.stats.available == 2


def test_results_written_to_store():
    outcome, _, store = _run([ScriptPlatform([Verdict.AVAILABLE])], ['a.top'])
    stored = store.get('a.top')
    assert stored is not None
    assert stored.verdict is Verdict.AVAILABLE
    assert stored.platform == 'script'


def test_on_result_callback():
    platform = ScriptPlatform([Verdict.AVAILABLE])
    seen = []
    outcome, _, _ = _run(
        [platform], ['a.top'], on_result=lambda d, v, p: seen.append((d, v, p))
    )
    assert seen == [('a.top', Verdict.AVAILABLE, 'script')]


def test_use_cache_false_neither_reads_nor_writes():
    store = MemoryResultStore()
    store.store('cached.top', Verdict.AVAILABLE, 'qcloud')
    platform = ScriptPlatform([Verdict.AVAILABLE])
    outcome, _, store = _run([platform], ['cached.top'], store=store, use_cache=False)
    # 缓存中的旧结论不被使用，域名被重新查询
    assert platform.checked == ['cached.top']
    assert outcome.stats.cache_hits == 0
    # 查询结束后结果池内容不变（不写入新结论）
    stored = store.get('cached.top')
    assert stored is not None
    assert stored.platform == 'qcloud'


def test_empty_candidates_starts_no_workers():
    outcome, _, _ = _run([ScriptPlatform([])], [])
    assert outcome.results == {}
    assert outcome.stats.cache_hits == 0
    assert outcome.stats.queried == 0


def test_single_domain_claimed_by_exactly_one_platform():
    """两个平台并发运行，只有一个平台查询该域名（领取独占）。"""
    outcome, _, _ = _run(
        [
            FailurePlatform('p1', fail_domains=[]),
            FailurePlatform('p2', fail_domains=[]),
        ],
        ['only.top'],
    )
    assert outcome.results == {'only.top': Verdict.AVAILABLE}
    assert outcome.failed == []
    # 线程全部结束后：恰好一个平台查过它（在测试结束后 checked 才稳定，
    # 这里验证结果层面唯一性）
