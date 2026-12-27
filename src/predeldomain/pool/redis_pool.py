import json
import time
from threading import Lock

from predeldomain.platform.base import Verdict
from predeldomain.pool.base import ClaimState
from predeldomain.pool.base import DomainQueue
from predeldomain.pool.base import QUEUE_TTL
from predeldomain.pool.base import ResultStore
from predeldomain.pool.base import StoredResult

"""
Redis / Valkey 实现

设计 D2：原子性由进程内锁保证，Redis 只负责存储。
设计 D6：运行级键每次运行重建，全部以 predeldomain: 开头并带过期时间。
"""

try:
    import redis
except ImportError:  # pragma: no cover - 安装了 redis extra 的环境不会走到这里
    redis = None

KEY_PREFIX = 'predeldomain'
INSTALL_HINT = '未安装 Redis 客户端库，请安装带 Redis 支持的版本: pip install "predeldomain[redis]"'
DEFAULT_TTL = 3600.0


def create_redis_client(url: str):
    """创建并探活 Redis / Valkey 客户端；失败时给出明确报错，不回退内存。"""
    if redis is None:
        raise RuntimeError(INSTALL_HINT)
    try:
        client = redis.Redis.from_url(url, decode_responses=True)
        client.ping()
    except ValueError as e:
        raise RuntimeError(f'无效的 Redis / Valkey 连接地址 {url!r}: {e}') from e
    except Exception as e:
        raise RuntimeError(f'无法连接 Redis / Valkey ({url}): {e}') from e
    return client


class RedisQueue(DomainQueue):
    def __init__(self, client, namespace: str, ttl: int = QUEUE_TTL):
        self._client = client
        self._ns = namespace
        self._ttl = ttl
        self._lock = Lock()
        self._key_queue = f'{KEY_PREFIX}:queue:{namespace}'
        self._key_inflight = f'{KEY_PREFIX}:inflight:{namespace}'
        self._key_tried = f'{KEY_PREFIX}:tried:{namespace}'
        self._key_seq = f'{KEY_PREFIX}:seq:{namespace}'

    def _expire_all(self) -> None:
        for key in (
            self._key_queue,
            self._key_inflight,
            self._key_tried,
            self._key_seq,
        ):
            self._client.expire(key, self._ttl)

    def reset(self, domains: list[str]) -> None:
        with self._lock:
            pipe = self._client.pipeline()
            pipe.delete(self._key_queue, self._key_inflight, self._key_tried)
            pipe.delete(self._key_seq)
            for index, domain in enumerate(domains, start=1):
                pipe.zadd(self._key_queue, {domain: index})
            pipe.execute()
            self._expire_all()

    def _tried_map(self) -> dict[str, set[str]]:
        raw = self._client.hgetall(self._key_tried)
        return {d: set(json.loads(platforms)) for d, platforms in raw.items()}

    def claim(self, platform_name: str) -> tuple[ClaimState, str | None]:
        with self._lock:
            candidates = self._client.zrange(self._key_queue, 0, -1)
            tried = self._tried_map()
            inflight = set(self._client.hkeys(self._key_inflight))
            for domain in candidates:
                if domain in inflight:
                    continue
                if platform_name in tried.get(domain, set()):
                    continue
                pipe = self._client.pipeline()
                pipe.zrem(self._key_queue, domain)
                pipe.hset(self._key_inflight, domain, platform_name)
                pipe.execute()
                return ClaimState.CLAIMED, domain

            if inflight:
                return ClaimState.BLOCKED, None
            return ClaimState.DONE, None

    def complete(self, domain: str, verdict: Verdict, platform_name: str) -> None:
        with self._lock:
            self._client.hdel(self._key_inflight, domain)
            self._client.hdel(self._key_tried, domain)
            self._expire_all()

    def release(self, domain: str, platform_name: str) -> None:
        with self._lock:
            pipe = self._client.pipeline()
            pipe.hdel(self._key_inflight, domain)
            tried = sorted(self._tried_map().get(domain, set()) | {platform_name})
            pipe.hset(self._key_tried, domain, json.dumps(tried))
            score = self._client.incr(self._key_seq)
            pipe.zadd(self._key_queue, {domain: score})
            pipe.execute()
            self._expire_all()

    def pending(self) -> list[str]:
        with self._lock:
            return list(self._client.zrange(self._key_queue, 0, -1))

    def wait_for_change(self, timeout: float) -> None:
        time.sleep(timeout)


class RedisResultStore(ResultStore):
    def __init__(self, client, ttl: float = DEFAULT_TTL):
        self._client = client
        self._ttl = ttl

    def _key(self, domain: str) -> str:
        return f'{KEY_PREFIX}:result:{domain}'

    def get(self, domain: str) -> StoredResult | None:
        raw = self._client.get(self._key(domain))
        if raw is None:
            return None
        data = json.loads(raw)
        result = StoredResult(
            verdict=Verdict(data['verdict']),
            platform=data['platform'],
            checked_at=data['checked_at'],
        )
        # 双保险：Redis TTL 之外再按构造时给定的有效期判断
        if time.time() - result.checked_at >= self._ttl:
            return None
        return result

    def store(self, domain: str, verdict: Verdict, platform_name: str) -> None:
        data = {
            'verdict': verdict.value,
            'platform': platform_name,
            'checked_at': time.time(),
        }
        # Redis SET EX 只接受整秒；小于 1 秒的有效期由 get 中的 checked_at 判断保证
        self._client.set(self._key(domain), json.dumps(data), ex=max(1, int(self._ttl)))
