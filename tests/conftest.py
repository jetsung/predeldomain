import threading

import fakeredis
import pytest


@pytest.fixture
def fake_redis():
    """每个测试一个独立的 fakeredis 实例（与生产路径一致地解码响应）。"""
    server = fakeredis.FakeServer()
    return fakeredis.FakeStrictRedis(server=server, decode_responses=True)


@pytest.fixture
def fake_redis_url():
    """本地 TCP 版 fakeredis 的连接地址，供 create_redis_client 探活测试。"""
    tcp_server = fakeredis.TcpFakeServer(('127.0.0.1', 0))
    port = tcp_server.server_address[1]
    thread = threading.Thread(target=tcp_server.serve_forever, daemon=True)
    thread.start()
    yield f'redis://127.0.0.1:{port}/0'
    tcp_server.shutdown()
    tcp_server.server_close()
