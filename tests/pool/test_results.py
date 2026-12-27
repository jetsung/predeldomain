import time

import pytest

from predeldomain.platform.base import Verdict
from predeldomain.pool.memory import MemoryResultStore
from predeldomain.pool.redis_pool import RedisResultStore

"""
结果池读写：同一组用例在内存与 fakeredis 两种实现上运行。
"""

IMPLEMENTATIONS = ['memory', 'redis']


@pytest.fixture(params=IMPLEMENTATIONS)
def make_store(request, fake_redis):
    def _make(ttl: float = 3600.0):
        if request.param == 'memory':
            return MemoryResultStore(ttl=ttl)
        return RedisResultStore(fake_redis, ttl=ttl)

    return _make


def test_store_and_get(make_store):
    store = make_store()
    store.store('a.top', Verdict.AVAILABLE, 'qcloud')
    result = store.get('a.top')
    assert result is not None
    assert result.verdict is Verdict.AVAILABLE
    assert result.platform == 'qcloud'


def test_missing_returns_none(make_store):
    store = make_store()
    assert store.get('nope.top') is None


def test_expired_returns_none(make_store):
    store = make_store(ttl=0.1)
    store.store('a.top', Verdict.AVAILABLE, 'qcloud')
    assert store.get('a.top') is not None
    time.sleep(0.15)
    assert store.get('a.top') is None


def test_overwrite_updates_result(make_store):
    store = make_store()
    store.store('a.top', Verdict.AVAILABLE, 'qcloud')
    store.store('a.top', Verdict.UNAVAILABLE, 'rdap')
    result = store.get('a.top')
    assert result.verdict is Verdict.UNAVAILABLE
    assert result.platform == 'rdap'


def test_redis_result_keys_use_prefix(fake_redis):
    store = RedisResultStore(fake_redis, ttl=3600)
    store.store('a.top', Verdict.AVAILABLE, 'qcloud')
    keys = fake_redis.keys()
    assert keys == ['predeldomain:result:a.top']
