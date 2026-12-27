import socket

import pytest

import predeldomain.pool.redis_pool as redis_pool_module
from predeldomain.pool.redis_pool import create_redis_client


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def test_unreachable_server_raises_with_message():
    port = _free_port()
    with pytest.raises(RuntimeError) as excinfo:
        create_redis_client(f'redis://127.0.0.1:{port}/0')
    assert '无法连接' in str(excinfo.value)


def test_invalid_url_raises_with_message():
    with pytest.raises(RuntimeError) as excinfo:
        create_redis_client('not-a-valid-url')
    assert '无效' in str(excinfo.value)


def test_missing_client_library_raises_with_install_hint(monkeypatch):
    monkeypatch.setattr(redis_pool_module, 'redis', None)
    with pytest.raises(RuntimeError) as excinfo:
        create_redis_client('redis://127.0.0.1:6379/0')
    message = str(excinfo.value)
    assert 'predeldomain[redis]' in message
    assert '安装' in message


def test_create_client_ok(fake_redis_url):
    client = create_redis_client(fake_redis_url)
    assert client.ping() is True
