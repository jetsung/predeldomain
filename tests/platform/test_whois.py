import pytest

import predeldomain.platform.whois_lookup as whois_lookup
from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import RateLimitedError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.whois_lookup import WhoisPlatform


def test_query_returning_none_is_available(monkeypatch):
    monkeypatch.setattr(whois_lookup.whois, 'query', lambda *a, **k: None)
    platform = WhoisPlatform()
    assert platform.check('zzq7xk2mwp943v.cn') is Verdict.AVAILABLE


def test_query_returning_domain_is_unavailable(monkeypatch):
    class FakeDomain:
        expiration_date = '2027-01-01'

    monkeypatch.setattr(whois_lookup.whois, 'query', lambda *a, **k: FakeDomain())
    platform = WhoisPlatform()
    assert platform.check('baiducn.cn') is Verdict.UNAVAILABLE


def test_query_timeout_is_transient(monkeypatch):
    def raise_timeout(*args, **kwargs):
        raise TimeoutError('query took more then 15 seconds')

    monkeypatch.setattr(whois_lookup.whois, 'query', raise_timeout)
    platform = WhoisPlatform()
    with pytest.raises(TransientError):
        platform.check('baiducn.cn')


def test_missing_system_command_is_config_error(monkeypatch):
    def raise_missing(*args, **kwargs):
        raise FileNotFoundError(2, 'No such file or directory', 'whois')

    monkeypatch.setattr(whois_lookup.whois, 'query', raise_missing)
    platform = WhoisPlatform()
    with pytest.raises(ConfigError) as excinfo:
        platform.check('baiducn.cn')
    assert 'whois' in str(excinfo.value)


def test_forces_no_library_cache(monkeypatch):
    seen = {}

    def fake_query(domain, force=False, timeout=None):
        seen['force'] = force
        seen['timeout'] = timeout
        return None

    monkeypatch.setattr(whois_lookup.whois, 'query', fake_query)
    platform = WhoisPlatform(timeout=7.0)
    platform.check('example.cn')
    assert seen['force'] is True
    assert seen['timeout'] == 7.0


def test_int_timeout_is_coerced_to_float(monkeypatch):
    """CLI 传入 int 超时；whois 库严格要求 float。"""
    seen = {}

    def fake_query(domain, force=False, timeout=None):
        seen['timeout'] = timeout
        return None

    monkeypatch.setattr(whois_lookup.whois, 'query', fake_query)
    platform = WhoisPlatform(timeout=15)  # int，同 CLI --timeout
    platform.check('example.cn')
    assert isinstance(seen['timeout'], float)
    assert seen['timeout'] == 15.0


def test_quota_exceeded_is_rate_limited(monkeypatch):
    """注册局限流必须归为「被限流」以触发退避，而不是普通瞬时错误。"""

    def raise_quota(*args, **kwargs):
        raise whois_lookup.whois.WhoisQuotaExceeded('Queried interval is too short.')

    monkeypatch.setattr(whois_lookup.whois, 'query', raise_quota)
    platform = WhoisPlatform()
    with pytest.raises(RateLimitedError):
        platform.check('example.cn')


def _inject_whois_output(monkeypatch, root, domain: str, text: str):
    """用 whois 库自带的测试钩子，让库解析固定的 whois 输出而不联网。"""
    case_dir = root / domain
    case_dir.mkdir()
    (case_dir / 'input').write_text(text, encoding='utf-8')
    monkeypatch.setenv('TEST_WHOIS_PYTHON', str(root))


def test_real_library_throttle_text_is_not_misread_as_available(monkeypatch, tmp_path):
    """端到端：CNNIC 真实限流文本经 whois 库 → 被限流（回池），绝不判为可注册。"""
    _inject_whois_output(
        monkeypatch,
        tmp_path,
        'throttled.cn',
        'fgets: Connection reset by peer\nQueried interval is too short.\n',
    )
    platform = WhoisPlatform()
    with pytest.raises(RateLimitedError):
        platform.check('throttled.cn')


def test_real_library_connection_reset_is_not_misread_as_available(
    monkeypatch, tmp_path
):
    """连接被重置但没有限流文案：库无法解析 → 瞬时错误（回池）。"""
    _inject_whois_output(
        monkeypatch, tmp_path, 'reset.cn', 'fgets: Connection reset by peer\n'
    )
    platform = WhoisPlatform()
    with pytest.raises(TransientError):
        platform.check('reset.cn')


def test_real_library_no_match_is_available(monkeypatch, tmp_path):
    """真正的未注册文案 → 可注册。"""
    _inject_whois_output(monkeypatch, tmp_path, 'free.cn', 'No matching record.\n')
    platform = WhoisPlatform()
    assert platform.check('free.cn') is Verdict.AVAILABLE
