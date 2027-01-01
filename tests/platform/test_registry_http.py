import pytest
import requests

from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import RateLimitedError
from predeldomain.platform.base import TransientError
from predeldomain.platform.http import DEFAULT_TIMEOUT
from predeldomain.platform.http import HttpPlatform
from predeldomain.platform.registry import get_platform
from predeldomain.platform.registry import list_platforms


class StubHttpPlatform(HttpPlatform):
    """实现 check 的最小 HTTP 平台，用于测试公共请求逻辑。"""

    name = 'stub'

    def check(self, domain):
        raise NotImplementedError


def _make(timeout: float = DEFAULT_TIMEOUT) -> StubHttpPlatform:
    return StubHttpPlatform(timeout=timeout)


def test_list_platforms_contains_required_names():
    assert list_platforms() == [
        'qcloud',
        'westxyz',
        'zzidc',
        'nic',
        'whois',
        'rdap',
        'tencent',
        'aliyun',
        'guokeyun',
        'guokeyun_whois',
        'apm',
        '4cn',
    ]


def test_get_unknown_platform_lists_available_names():
    with pytest.raises(ValueError) as excinfo:
        get_platform('isp', timeout=DEFAULT_TIMEOUT)
    message = str(excinfo.value)
    assert 'isp' in message
    for name in list_platforms():
        assert name in message


def test_get_platform_constructs_instance():
    platform = get_platform('nic', timeout=5.0)
    assert platform.name == 'nic'
    assert platform.timeout == 5.0


def _response(status_code):
    response = requests.Response()
    response.status_code = status_code
    return response


def test_http_429_is_rate_limited():
    platform = _make()
    response = _response(429)

    def fake_request(method, url, **kwargs):
        return response

    platform.session.request = fake_request
    with pytest.raises(RateLimitedError):
        platform.request('GET', 'https://example.com/')


def test_http_401_403_are_config_errors():
    for status in (401, 403):
        platform = _make()
        response = _response(status)
        platform.session.request = lambda *args, r=response, **kwargs: r
        with pytest.raises(ConfigError):
            platform.request('GET', 'https://example.com/')


def test_http_5xx_is_transient():
    platform = _make()
    response = _response(503)

    def fake_request(method, url, **kwargs):
        return response

    platform.session.request = fake_request
    with pytest.raises(TransientError):
        platform.request('GET', 'https://example.com/')


def test_http_timeout_is_transient():
    platform = _make()

    def fake_request(method, url, **kwargs):
        raise requests.Timeout('timed out')

    platform.session.request = fake_request
    with pytest.raises(TransientError):
        platform.request('GET', 'https://example.com/')


def test_http_connection_error_is_transient():
    platform = _make()

    def fake_request(method, url, **kwargs):
        raise requests.ConnectionError('refused')

    platform.session.request = fake_request
    with pytest.raises(TransientError):
        platform.request('GET', 'https://example.com/')


def test_http_success_passes_through():
    platform = _make()
    response = _response(200)

    seen = {}

    def fake_request(method, url, **kwargs):
        seen.update(kwargs, method=method, url=url)
        return response

    platform.session.request = fake_request
    result = platform.request('GET', 'https://example.com/', params={'a': 1})
    assert result is response
    assert seen['timeout'] == platform.timeout
    assert seen['params'] == {'a': 1}


def test_http_timeout_can_be_overridden():
    platform = _make(timeout=3.0)
    seen = {}

    def fake_request(method, url, **kwargs):
        seen.update(kwargs)
        return _response(200)

    platform.session.request = fake_request
    platform.request('GET', 'https://example.com/', timeout=1.0)
    assert seen['timeout'] == 1.0
