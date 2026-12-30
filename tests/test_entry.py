import pytest

import predeldomain.app.entry as entry_module
from predeldomain.app.entry import entry
from predeldomain.app.entry import make_pools
from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import Platform
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict

"""
entry 编排测试：固定的列表样本 + 假平台，不联网。
"""

CN_SAMPLE = """[abc1.cn]
[abc2.cn]
[abc3.cn]
[ab12.cn]
"""

TOP_CSV = 'domain,date\n' + '\n'.join(
    f'{name}.top,2020/01/0{day} 10:00'
    for name, day in [('abc1', 1), ('abc2', 2), ('abc3', 3)]
)


class FakePlatform(Platform):
    def __init__(self, name, verdict=Verdict.AVAILABLE, error=None, suffixes=None):
        self.name = name
        self.verdict = verdict
        self.error = error
        self.supported_suffixes = suffixes
        self.required_env = ()
        self.checked = []

    def check(self, domain):
        self.checked.append(domain)
        if self.error is not None:
            raise self.error
        return self.verdict


class _DomainPlatform(Platform):
    """按域名返回指定结论的平台：Verdict 或异常实例。"""

    def __init__(self, name, results: dict):
        self.name = name
        self.results = results
        self.required_env = ()
        self.checked = []

    def check(self, domain):
        self.checked.append(domain)
        outcome = self.results.get(domain, Verdict.UNAVAILABLE)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _domain_platform(name, results: dict):
    return _DomainPlatform(name, results)


@pytest.fixture
def fake_registry(monkeypatch):
    """get_platform 按注册表返回预构造的假平台。"""
    registry: dict[str, Platform] = {}

    def fake_get_platform(name, timeout):
        if name not in registry:
            raise ValueError(f'未识别的查询平台: {name}')
        return registry[name]

    monkeypatch.setattr(entry_module, 'get_platform', fake_get_platform)
    return registry


@pytest.fixture
def cn_provider_mock(monkeypatch):
    monkeypatch.setattr(
        entry_module.CN,
        'download_txt',
        lambda self, url: CN_SAMPLE,
    )


def _args(**kwargs):
    import argparse

    defaults = {'whois': '', 'suffix': 'cn', 'type': 'text', 'cdn': ''}
    defaults.update(kwargs)
    return argparse.Namespace(
        delay=0,
        length=4,
        mode=1,
        output=defaults.get('output', False),
        suffix=defaults['suffix'],
        type=defaults['type'],
        whois=defaults['whois'],
        redis=defaults.get('redis', ''),
        cache_ttl=defaults.get('cache_ttl', 3600),
        no_cache=defaults.get('no_cache', False),
        timeout=defaults.get('timeout', 15),
        cdn=defaults['cdn'],
    )


def test_entry_passes_timeout_to_list_download(cn_provider_mock, tmp_path, monkeypatch):
    """--timeout 同时作用于列表下载。"""
    monkeypatch.chdir(tmp_path)
    seen = {}
    real_init = entry_module.CN.__init__

    def init(self, *args, **kwargs):
        real_init(self, *args, **kwargs)
        seen['timeout'] = self.timeout

    monkeypatch.setattr(entry_module.CN, '__init__', init)
    entry(_args(timeout=7))

    assert seen['timeout'] == 7


def test_cdn_argument_reaches_provider(cn_provider_mock, tmp_path, monkeypatch):
    """--cdn 解析为前缀列表传给 Provider。"""
    monkeypatch.chdir(tmp_path)
    seen = {}
    real_init = entry_module.CN.__init__

    def init(self, *args, **kwargs):
        real_init(self, *args, **kwargs)
        seen['cdns'] = self.cdns

    monkeypatch.setattr(entry_module.CN, '__init__', init)
    entry(_args(cdn='https://a.example/, https://b.example/'))

    assert seen['cdns'] == ['https://a.example/', 'https://b.example/']


def test_cdn_falls_back_to_environment(cn_provider_mock, tmp_path, monkeypatch):
    """未给 --cdn 时使用环境变量 CDN。"""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('CDN', 'https://a.example/')
    seen = {}
    real_init = entry_module.CN.__init__

    def init(self, *args, **kwargs):
        real_init(self, *args, **kwargs)
        seen['cdns'] = self.cdns

    monkeypatch.setattr(entry_module.CN, '__init__', init)
    entry(_args())

    assert seen['cdns'] == ['https://a.example/']


def test_no_platform_means_no_query(cn_provider_mock, tmp_path, monkeypatch):
    """未指定平台时不查询，今日列表保留全部候选。"""
    monkeypatch.chdir(tmp_path)
    entry(_args())

    from datetime import date

    log_file = tmp_path / f'cn_{date.today()}.log'
    content = log_file.read_text()
    for domain in ('ab12.cn', 'abc1.cn', 'abc2.cn', 'abc3.cn'):
        assert f'{domain}\n' in content


def test_entry_with_platforms_backfills_available_only(
    cn_provider_mock, fake_registry, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)

    fake_registry['qcloud'] = FakePlatform('qcloud', verdict=Verdict.AVAILABLE)
    fake_registry['westxyz'] = FakePlatform('westxyz', verdict=Verdict.UNAVAILABLE)
    fake_registry['zzidc'] = FakePlatform('zzidc', error=TransientError('超时'))

    entry(_args(whois='qcloud,westxyz,zzidc'))

    captured = capsys.readouterr()
    assert '统计: 已查询' in captured.err
    assert '查询失败' in captured.err

    # 日志文件里今日列表只包含可注册的域名
    from datetime import date

    log_file = tmp_path / f'cn_{date.today()}.log'
    content = log_file.read_text()
    assert 'abc1.cn' in content or 'abc2.cn' in content or 'abc3.cn' in content


def test_mixed_verdicts_filter_today_list(
    cn_provider_mock, fake_registry, tmp_path, monkeypatch, capsys
):
    """三个候选分别得出可注册/不可注册/查询失败 → 今日列表只含可注册。"""
    monkeypatch.chdir(tmp_path)

    # abc1、ab12 由 p1 判为可注册；abc2 由 p2 判为不可注册；abc3 三家全部失败
    transient = TransientError('超时')
    fake_registry['p1'] = _domain_platform(
        'p1',
        {
            'abc1.cn': Verdict.AVAILABLE,
            'ab12.cn': Verdict.AVAILABLE,
            'abc2.cn': transient,
            'abc3.cn': transient,
        },
    )
    fake_registry['p2'] = _domain_platform(
        'p2',
        {
            'abc1.cn': transient,
            'ab12.cn': transient,
            'abc2.cn': Verdict.UNAVAILABLE,
            'abc3.cn': transient,
        },
    )
    fake_registry['p3'] = _domain_platform(
        'p3',
        {
            'abc1.cn': transient,
            'ab12.cn': transient,
            'abc2.cn': transient,
            'abc3.cn': transient,
        },
    )
    entry(_args(whois='p1,p2,p3'))

    captured = capsys.readouterr()
    assert '可注册 2' in captured.err
    assert '不可注册 1' in captured.err
    assert '查询失败 1' in captured.err

    from datetime import date

    log_file = tmp_path / f'cn_{date.today()}.log'
    content = log_file.read_text()
    assert 'abc1.cn' in content  # 可注册
    assert 'ab12.cn' in content  # 可注册
    assert 'abc2.cn' not in content  # 不可注册
    assert 'abc3.cn' not in content  # 查询失败


def test_unsupported_platform_skipped_with_notice(
    cn_provider_mock, fake_registry, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    fake_registry['nic'] = FakePlatform('nic', suffixes=('.top',))
    fake_registry['qcloud'] = FakePlatform('qcloud', verdict=Verdict.AVAILABLE)

    entry(_args(whois='nic,qcloud'))

    captured = capsys.readouterr()
    assert '跳过平台 nic' in captured.err
    assert '不支持后缀 .cn' in captured.err


def test_all_platforms_unusable_exits_nonzero(
    cn_provider_mock, fake_registry, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    fake_registry['nic'] = FakePlatform('nic', suffixes=('.top',))

    with pytest.raises(SystemExit) as excinfo:
        entry(_args(whois='nic'))
    assert excinfo.value.code == 1
    assert '没有可用的查询平台' in capsys.readouterr().err


def test_unknown_platform_name_exits_nonzero(
    cn_provider_mock, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as excinfo:
        entry(_args(whois='isp'))
    assert excinfo.value.code == 1
    captured = capsys.readouterr()
    assert '未识别' in captured.err
    assert 'qcloud' in captured.err


def test_detailed_output_includes_platform(
    cn_provider_mock, fake_registry, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    fake_registry['qcloud'] = FakePlatform('qcloud', verdict=Verdict.AVAILABLE)

    entry(_args(whois='qcloud', output=True))

    output = capsys.readouterr().out
    assert 'is available' in output
    assert 'via qcloud' in output


def test_redis_takes_priority_over_env(monkeypatch, tmp_path, capsys):
    """--redis 与 REDIS_URL 同时存在时以命令行参数为准。"""
    monkeypatch.setenv('REDIS_URL', 'redis://env-side:6379/0')
    seen = {}

    def fake_create(url):
        seen['url'] = url
        raise RuntimeError('停止')

    monkeypatch.setattr(entry_module, 'create_redis_client', fake_create)

    class _Args:
        redis = 'redis://cli-side:6379/0'
        cache_ttl = 3600

    with pytest.raises(RuntimeError):
        make_pools(_Args(), 'cn')
    assert seen['url'] == 'redis://cli-side:6379/0'

    # 只有环境变量时使用环境变量
    class _Args2:
        redis = ''
        cache_ttl = 3600

    with pytest.raises(RuntimeError):
        make_pools(_Args2(), 'cn')
    assert seen['url'] == 'redis://env-side:6379/0'


def test_unreachable_redis_exits_before_query(
    cn_provider_mock, fake_registry, tmp_path, monkeypatch, capsys
):
    """Redis 连接失败在任何域名查询之前抛出（main 会将其转换为非零退出）。"""
    monkeypatch.chdir(tmp_path)
    fake_registry['qcloud'] = FakePlatform('qcloud', verdict=Verdict.AVAILABLE)
    monkeypatch.setattr(
        entry_module,
        'create_redis_client',
        lambda url: (_ for _ in ()).throw(RuntimeError('无法连接')),
    )

    with pytest.raises(RuntimeError) as excinfo:
        entry(_args(whois='qcloud', redis='redis://127.0.0.1:1/0'))
    assert '无法连接' in str(excinfo.value)

    # 没有任何查询发生
    assert fake_registry['qcloud'].checked == []


def test_config_error_platform_disabled_but_run_continues(
    cn_provider_mock, fake_registry, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    fake_registry['bad'] = FakePlatform('bad', error=ConfigError('密钥被拒'))
    fake_registry['good'] = FakePlatform('good', verdict=Verdict.AVAILABLE)

    entry(_args(whois='bad,good'))

    captured = capsys.readouterr()
    assert '已停用' in captured.err
    assert '可注册' in captured.err  # good 平台完成了查询


def _available_results_path(tmp_path, suffix='cn'):
    from datetime import date

    return tmp_path / f'{suffix}_{date.today()}_available.log'


def test_available_results_file_written(
    cn_provider_mock, fake_registry, tmp_path, monkeypatch
):
    """查询完成后可注册域名写入 {suffix}_{date}_available.log：逐行、排序、不含不可注册。"""
    monkeypatch.chdir(tmp_path)
    fake_registry['p1'] = _domain_platform(
        'p1',
        {
            'abc2.cn': Verdict.AVAILABLE,
            'ab12.cn': Verdict.UNAVAILABLE,
            'abc1.cn': Verdict.AVAILABLE,
            'abc3.cn': Verdict.UNAVAILABLE,
        },
    )

    entry(_args(whois='p1'))

    results_file = _available_results_path(tmp_path)
    assert results_file.exists()
    lines = results_file.read_text(encoding='utf-8').splitlines()
    assert lines == ['abc1.cn', 'abc2.cn']


def test_available_results_file_empty_when_none_available(
    cn_provider_mock, fake_registry, tmp_path, monkeypatch
):
    """没有可注册域名时结果文件存在且为空。"""
    monkeypatch.chdir(tmp_path)
    fake_registry['p1'] = _domain_platform('p1', {})

    entry(_args(whois='p1'))

    results_file = _available_results_path(tmp_path)
    assert results_file.exists()
    assert results_file.read_text(encoding='utf-8') == ''


def test_no_platform_no_results_file(cn_provider_mock, tmp_path, monkeypatch):
    """未启用查询平台时不生成结果文件。"""
    monkeypatch.chdir(tmp_path)
    entry(_args())

    assert not _available_results_path(tmp_path).exists()


def test_push_credentials_have_no_effect(
    cn_provider_mock, fake_registry, tmp_path, monkeypatch
):
    """设置推送凭据不再产生任何推送行为，查询与结果文件导出不受影响。"""
    import sys

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('LARK_TOKEN', 'token')
    monkeypatch.setenv('LARK_SECRET', 'secret')
    monkeypatch.setenv('PUSHDEER_TOKEN', 'token')
    fake_registry['p1'] = _domain_platform('p1', {'abc1.cn': Verdict.AVAILABLE})

    entry(_args(whois='p1'))

    # entry 模块不再引用任何推送客户端，ipush 也未被执行进程加载
    assert not hasattr(entry_module, 'Lark')
    assert not hasattr(entry_module, 'PushDeer')
    assert 'ipush' not in sys.modules
    assert _available_results_path(tmp_path).read_text(encoding='utf-8') == 'abc1.cn\n'
