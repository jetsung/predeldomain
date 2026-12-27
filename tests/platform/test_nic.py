import pytest

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import RateLimitedError
from predeldomain.platform.base import Verdict
from predeldomain.platform.nic import MIN_INTERVAL_SECONDS
from predeldomain.platform.nic import NicTopPlatform
from predeldomain.platform.nic import parse_response

"""
nic.top 平台测试。样本取自 2026-12-26 实测响应。
"""

BODY_AVAILABLE = (
    '<div class="panel-body"><pre>example is available! '
    'Choose a registrar from below to register.</pre></div>'
)
BODY_REGISTERED = (
    '<div class="panel-body"><pre>Domain Name: baidu.top\n'
    'Registry Domain ID: D20150408G10001G_34497309-top\n'
    'Registrar: Key Systems LLC</pre></div>'
)
BODY_RATE_LIMITED = (
    '<div class="panel-body"><pre>查询过于频繁，每个IP每小时最多5次，'
    '请稍后再试 / Too many queries, max 5 per IP per hour.</pre></div>'
)


def test_available():
    assert parse_response(BODY_AVAILABLE) is Verdict.AVAILABLE


def test_registered_is_unavailable():
    assert parse_response(BODY_REGISTERED) is Verdict.UNAVAILABLE


def test_rate_limit_is_not_unavailable():
    with pytest.raises(RateLimitedError):
        parse_response(BODY_RATE_LIMITED)


def test_unknown_body_is_parse_error():
    with pytest.raises(ParseError):
        parse_response('<html>maintenance</html>')


def test_min_interval_covers_hourly_quota():
    assert MIN_INTERVAL_SECONDS >= 12 * 60


def test_submits_domain_body_without_suffix(monkeypatch):
    platform = NicTopPlatform()
    submitted = {}

    def fake_request(method, url, **kwargs):
        submitted['data'] = kwargs.get('data')
        return type('R', (), {'text': BODY_AVAILABLE, 'status_code': 200})()

    monkeypatch.setattr(platform, 'request', fake_request)
    assert platform.check('example.top') is Verdict.AVAILABLE
    assert submitted['data'] == {'domainName': 'example'}


def test_only_supports_top_suffix():
    platform = NicTopPlatform()
    assert platform.supports('example.top')
    assert not platform.supports('example.cn')
