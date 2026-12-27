import pytest

from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import ParseError
from predeldomain.platform.base import Platform
from predeldomain.platform.base import PlatformError
from predeldomain.platform.base import RateLimitedError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict


class NoSuffixPlatform(Platform):
    """未声明后缀范围的平台（不限后缀）。"""

    name = 'any'

    def check(self, domain):
        raise NotImplementedError


class FixedSuffixPlatform(Platform):
    """声明为固定集合的平台。"""

    name = 'top-only'
    supported_suffixes = ('.top',)

    def check(self, domain):
        raise NotImplementedError


class MappedPlatform(Platform):
    """按外部映射判定支持范围的平台（模拟 rdap）。"""

    name = 'mapped'
    _mapping = {'.top': 'https://rdap.example/top/'}

    def supports(self, domain: str) -> bool:
        parts = domain.rsplit('.', 1)
        return len(parts) == 2 and f'.{parts[1]}' in self._mapping

    def check(self, domain):
        raise NotImplementedError


class StaticPlatform(Platform):
    """返回固定结论的平台，用于失败分类断言。"""

    name = 'static'

    def __init__(self, result):
        self.result = result

    def check(self, domain):
        return self.result


def test_reason_strings():
    assert TransientError.reason == '瞬时错误'
    assert RateLimitedError.reason == '被限流'
    assert ConfigError.reason == '凭据或配置错误'
    assert ParseError.reason == '响应无法解析'
    assert issubclass(RateLimitedError, PlatformError)
    assert issubclass(TransientError, PlatformError)
    assert issubclass(ConfigError, PlatformError)
    assert issubclass(ParseError, PlatformError)


def test_verdict_values():
    assert Verdict.AVAILABLE.value == 'available'
    assert Verdict.UNAVAILABLE.value == 'unavailable'


def test_supports_without_declared_suffixes():
    platform = NoSuffixPlatform()
    assert platform.supports('example.top')
    assert platform.supports('example.cn')


def test_supports_with_fixed_suffixes():
    platform = FixedSuffixPlatform()
    assert platform.supports('example.top')
    assert not platform.supports('example.cn')
    assert not platform.supports('no-suffix')
    assert not platform.supports('.top')


def test_supports_with_external_mapping():
    platform = MappedPlatform()
    assert platform.supports('example.top')
    assert not platform.supports('example.cn')


def test_is_configured_with_credentials(monkeypatch):
    class CredPlatform(StaticPlatform):
        name = 'cred'
        required_env = ('FOO_ID', 'FOO_KEY')

    platform = CredPlatform(Verdict.AVAILABLE)

    monkeypatch.setenv('FOO_ID', 'id')
    monkeypatch.setenv('FOO_KEY', 'key')
    assert platform.is_configured()

    monkeypatch.setenv('FOO_KEY', '')
    assert not platform.is_configured()

    monkeypatch.delenv('FOO_KEY')
    assert not platform.is_configured()


def test_is_configured_without_credentials():
    platform = StaticPlatform(Verdict.AVAILABLE)
    assert platform.is_configured()


def test_check_is_abstract():
    class IncompletePlatform(Platform):
        name = 'incomplete'

    with pytest.raises(TypeError):
        IncompletePlatform()
