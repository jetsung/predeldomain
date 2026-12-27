import json

import pytest

import predeldomain.platform.rdap as rdap_module
from predeldomain.platform.base import ParseError
from predeldomain.platform.base import RateLimitedError
from predeldomain.platform.base import Verdict
from predeldomain.platform.rdap import FALLBACK_SUFFIXES
from predeldomain.platform.rdap import parse_bootstrap
from predeldomain.platform.rdap import parse_status
from predeldomain.platform.rdap import RdapPlatform

BOOTSTRAP_TEXT = json.dumps(
    {
        'services': [
            [['top'], ['https://rdap.zdnsgtld.com/top/']],
            [['com', 'net'], ['https://rdap.verisign.com/com/v1/']],
            [['cn'], []],
        ]
    }
)


def test_parse_bootstrap():
    mapping = parse_bootstrap(BOOTSTRAP_TEXT)
    assert mapping['.top'] == 'https://rdap.zdnsgtld.com/top/'
    assert mapping['.com'] == 'https://rdap.verisign.com/com/v1/'
    assert '.cn' not in mapping


def test_parse_status():
    assert parse_status(200) is Verdict.UNAVAILABLE
    assert parse_status(404) is Verdict.AVAILABLE
    with pytest.raises(ParseError):
        parse_status(400)


def test_429_is_rate_limited_by_http_layer():
    platform = RdapPlatform()
    platform._suffix_map = {'.top': 'https://rdap.zdnsgtld.com/top/'}

    def fake_request(method, url, **kwargs):
        raise RateLimitedError('HTTP 429')

    platform.request = fake_request
    with pytest.raises(RateLimitedError):
        platform.check('example.top')


def test_bootstrap_download_succeeds(monkeypatch, tmp_path):
    class FakeResponse:
        status_code = 200
        text = BOOTSTRAP_TEXT

    downloads = []

    def fake_get(url, timeout=None):
        downloads.append(url)
        return FakeResponse()

    monkeypatch.setattr(rdap_module.requests, 'get', fake_get)
    monkeypatch.setattr(
        rdap_module, 'cache_path', lambda: str(tmp_path / 'rdap-dns.json')
    )

    platform = RdapPlatform()
    platform.prepare()
    assert downloads == [rdap_module.IANA_RDAP_URL]
    assert platform.supports('example.top')
    assert platform.supports('example.com')
    assert not platform.supports('example.cn')


def test_download_failure_falls_back_to_cache(monkeypatch, tmp_path, capsys):
    # 缓存文件存的是映射格式（{'.后缀': 服务地址}），与 prepare 首级下载后写入的一致
    cache_file = tmp_path / 'rdap-dns.json'
    cache_file.write_text(
        json.dumps({'.top': 'https://rdap.zdnsgtld.com/top/'}), encoding='utf-8'
    )

    def fake_get(url, timeout=None):
        raise rdap_module.requests.ConnectionError('refused')

    monkeypatch.setattr(rdap_module.requests, 'get', fake_get)
    monkeypatch.setattr(rdap_module, 'cache_path', lambda: str(cache_file))

    platform = RdapPlatform()
    platform.prepare()
    assert platform.supports('example.top')
    assert not platform.supports('example.cn')
    assert '本地缓存' in capsys.readouterr().err


def test_download_and_cache_failure_falls_back_to_builtin(monkeypatch, capsys):
    def fake_get(url, timeout=None):
        raise rdap_module.requests.ConnectionError('refused')

    monkeypatch.setattr(rdap_module.requests, 'get', fake_get)
    # /proc 下无法创建目录与文件，缓存读写必然失败，且不会残留真实文件
    monkeypatch.setattr(
        rdap_module, 'cache_path', lambda: '/proc/nonexistent/rdap-dns.json'
    )

    platform = RdapPlatform()
    platform.prepare()
    assert platform.supports('example.top')
    assert not platform.supports('example.cn')
    assert '内置' in capsys.readouterr().err


def test_builtin_fallback_contains_top():
    assert '.top' in FALLBACK_SUFFIXES


def test_unsupported_suffix_skips_request(monkeypatch):
    platform = RdapPlatform()
    platform._suffix_map = {'.top': 'https://rdap.zdnsgtld.com/top/'}

    def fail_request(method, url, **kwargs):
        raise AssertionError('不应发起请求')

    platform.request = fail_request
    assert platform.supports('example.top')
    assert not platform.supports('example.cn')
    assert not platform.supports('no-suffix')


def test_check_uses_endpoint_from_mapping(monkeypatch):
    platform = RdapPlatform()
    platform._suffix_map = {'.top': 'https://rdap.zdnsgtld.com/top/'}
    seen = {}

    def fake_request(method, url, **kwargs):
        seen['url'] = url
        return type('R', (), {'status_code': 404})()

    platform.request = fake_request
    assert platform.check('zzq7xk2mwp943v.top') is Verdict.AVAILABLE
    assert seen['url'] == 'https://rdap.zdnsgtld.com/top/domain/zzq7xk2mwp943v.top'
