from dataclasses import dataclass
from threading import Thread

from predeldomain.platform.base import Platform
from predeldomain.platform.base import Verdict
from predeldomain.pool.base import DomainQueue
from predeldomain.pool.base import ResultStore
from predeldomain.query.worker import Worker

"""
调度器：预查结果池、重建待查池、启动与收尾、汇总统计
"""


@dataclass
class QueryStats:
    """一次运行的查询统计。"""

    available: int = 0
    unavailable: int = 0
    failed: int = 0
    cache_hits: int = 0

    @property
    def queried(self) -> int:
        """已查询数：完成查询与查询失败之和（不含缓存命中）。"""
        return self.available + self.unavailable + self.failed


@dataclass
class QueryOutcome:
    """一次运行的完整结果。"""

    #: 域名 → 结论（含缓存命中的）
    results: dict[str, Verdict]
    #: 已在所有平台上失败、被判定为查询失败的域名
    failed: list[str]
    stats: QueryStats


def run_query(
    platforms: list[Platform],
    candidates: list[str],
    queue: DomainQueue,
    store: ResultStore,
    delay: float = 3.0,
    on_result=None,
    use_cache: bool = True,
) -> QueryOutcome:
    """调度一次查询。

    platforms 必须已经过可用性筛选（支持后缀且凭据齐全）。
    candidates 为完整域名；结果池命中的直接采用，未命中的进入待查池。
    use_cache 为 False 时既不读取也不写入结果池。
    """
    stats = QueryStats()
    results: dict[str, Verdict] = {}

    # 预查结果池（D8：命中判断在入池之前）
    pending_candidates: list[str] = []
    if use_cache:
        for domain in candidates:
            stored = store.get(domain)
            if stored is not None:
                results[domain] = stored.verdict
                stats.cache_hits += 1
                if stored.verdict is Verdict.AVAILABLE:
                    stats.available += 1
                else:
                    stats.unavailable += 1
            else:
                pending_candidates.append(domain)
    else:
        pending_candidates = list(candidates)

    def _on_result(domain: str, verdict: Verdict, platform_name: str) -> None:
        results[domain] = verdict
        if verdict is Verdict.AVAILABLE:
            stats.available += 1
        else:
            stats.unavailable += 1
        if on_result is not None:
            on_result(domain, verdict, platform_name)

    if pending_candidates:
        queue.reset(pending_candidates)

        for platform in platforms:
            prepare = getattr(platform, 'prepare', None)
            if callable(prepare):
                prepare()

        pairs = []
        for platform in platforms:
            worker = Worker(
                platform,
                queue,
                delay=delay,
                on_result=_on_result,
                store=store if use_cache else None,
            )
            thread = Thread(target=worker.run, name=f'query-{worker.name}')
            pairs.append(thread)

        for thread in pairs:
            thread.start()
        for thread in pairs:
            thread.join()

    # 收尾：残留的域名（已在所有平台上失败）判为查询失败
    failed = queue.pending()
    stats.failed = len(failed)

    return QueryOutcome(results=results, failed=failed, stats=stats)
