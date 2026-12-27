from predeldomain.platform.base import Platform
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.pool.memory import MemoryQueue
from predeldomain.pool.memory import MemoryResultStore
from predeldomain.query.scheduler import run_query

"""
竞态回归（任务 6.3）：强制制造「无可领取判定」与「领取后立刻回池」交错，
连续运行 200 次，断言没有域名残留、调度在限定时间内返回。
"""


class FlakyPlatform(Platform):
    """按确定性模式失败的平台：fail_set 中的域名失败，其余成功。"""

    def __init__(self, name: str, fail_set):
        self.name = name
        self.fail_set = set(fail_set)
        self.checked: list[str] = []

    def check(self, domain: str) -> Verdict:
        self.checked.append(domain)
        if domain in self.fail_set:
            raise TransientError('fail')
        return Verdict.AVAILABLE


def _run_once(round_index: int, n_domains: int = 8):
    domains = [f'd{round_index}-{i}.top' for i in range(n_domains)]
    # 确定性的失败模式（随轮次变化）：p1 全部失败；p2 失败一部分；
    # p3 只失败「i % 4 == 3」的域名 → i%4==3 的域名在所有平台都失败
    p1 = FlakyPlatform('p1', fail_set=set(domains))
    p2 = FlakyPlatform('p2', fail_set={d for i, d in enumerate(domains) if i % 2 == 1})
    p3 = FlakyPlatform('p3', fail_set={d for i, d in enumerate(domains) if i % 4 == 3})

    queue = MemoryQueue()
    outcome = run_query([p1, p2, p3], domains, queue, MemoryResultStore(), delay=0.0)
    return domains, outcome, (p1, p2, p3)


def test_stress_no_domain_left_behind():
    for round_index in range(200):
        domains, outcome, platforms = _run_once(round_index)

        # 每个域名要么有结论，要么被判为查询失败——没有第三种状态
        concluded = set(outcome.results)
        failed = set(outcome.failed)
        assert concluded | failed == set(domains)
        assert not concluded & failed

        # i%4==3 的域名在全部三个平台上失败 → 查询失败；其余可注册
        expected_failed = {d for i, d in enumerate(domains) if i % 4 == 3}
        assert set(outcome.failed) == expected_failed
        assert outcome.stats.failed == len(expected_failed)
        assert outcome.stats.available == len(domains) - len(expected_failed)

        # 同一平台不重复查询同一域名
        for platform in platforms:
            assert len(platform.checked) == len(set(platform.checked))
            # 每个平台查询的域名都是候选集成员
            assert set(platform.checked) <= set(domains)


def test_stress_returns_within_time():
    import time

    start = time.monotonic()
    _run_once(999, n_domains=8)
    elapsed = time.monotonic() - start
    assert elapsed < 10.0  # 死锁会让这里挂死
