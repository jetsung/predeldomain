import re

import pytest

import predeldomain
from predeldomain import build_parser
from predeldomain import parse_arguments
from predeldomain.app.entry import parse_platform_names
from predeldomain.platform.registry import list_platforms

"""
CLI 参数测试
"""


def _argv(*args):
    import sys

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(sys, 'argv', ['predeldomain', *args])
    try:
        return parse_arguments()
    finally:
        monkeypatch.undo()


def _option_strings():
    """返回解析器上每个动作的选项名。

    依赖 argparse 的内部属性 `_actions`，只在此处使用。
    """
    return [action.option_strings for action in build_parser()._actions]


def test_multiple_platforms_parsed():
    args = _argv('-w', 'qcloud,westxyz, zzidc')
    assert parse_platform_names(args.whois) == ['qcloud', 'westxyz', 'zzidc']


def test_single_platform_parsed():
    args = _argv('-w', 'qcloud')
    assert parse_platform_names(args.whois) == ['qcloud']


def test_empty_platform_means_no_query():
    args = _argv()
    assert args.whois == ''
    assert parse_platform_names(args.whois) == []


def test_platform_alias_is_synonym():
    args_alias = _argv('--platform', 'rdap')
    args_whois = _argv('-w', 'rdap')
    assert args_alias.whois == args_whois.whois == 'rdap'


def test_defaults():
    args = _argv()
    assert args.delay == 3
    assert args.redis == ''
    assert args.cache_ttl == 3600
    assert args.no_cache is False
    assert args.timeout == 15


def test_help_lists_platforms_and_new_options(capsys):
    with pytest.raises(SystemExit) as excinfo:
        _argv('--help')
    assert excinfo.value.code == 0
    output = capsys.readouterr().out
    for name in list_platforms():
        assert name in output
    for flag in ('--redis', '--cache-ttl', '--no-cache', '--timeout'):
        assert flag in output
    # 按行首匹配，避免 -r 命中 request 之类的单词
    for short in ('-r', '-c', '-n', '-T'):
        assert re.search(rf'^\s+{re.escape(short)}\b', output, re.M), short
    assert 'isp' not in output
    assert 'Per-platform request interval' in output


def test_version_from_package_metadata(capsys):
    with pytest.raises(SystemExit) as excinfo:
        _argv('-v')
    assert excinfo.value.code == 0
    output = capsys.readouterr().out
    assert 'predeldomain' in output
    assert predeldomain.get_version() in output


def test_every_long_option_has_short_option():
    """每个 --xxx 长参数都带一个单字符短参。"""
    for option_strings in _option_strings():
        long_options = [s for s in option_strings if s.startswith('--')]
        has_short = any(len(s) == 2 for s in option_strings)
        for long_option in long_options:
            assert has_short, f'{long_option} 没有短参'


def test_short_options_are_unique():
    """没有两个参数共用同一个短参。"""
    short_options = [s for strings in _option_strings() for s in strings if len(s) == 2]
    assert len(short_options) == len(set(short_options))


@pytest.mark.parametrize(
    ('short_argv', 'long_argv'),
    [
        ('-r redis://127.0.0.1:6379/0', '--redis redis://127.0.0.1:6379/0'),
        ('-c 600', '--cache-ttl 600'),
        ('-n', '--no-cache'),
        ('-T 20', '--timeout 20'),
    ],
)
def test_short_option_equivalent_to_long(short_argv, long_argv):
    """短参与对应的长参数解析出的命名空间相同。"""
    assert _argv(*short_argv.split()) == _argv(*long_argv.split())


def test_output_flag():
    """--output 与 -o 等价，默认关闭。"""
    assert _argv().output is False
    assert _argv('--output').output is True
    assert _argv('-o').output is True


def test_ouput_is_rejected(capsys):
    """旧拼写 --ouput 不再被接受。"""
    with pytest.raises(SystemExit) as excinfo:
        _argv('--ouput')
    assert excinfo.value.code == 2
    assert 'unrecognized arguments: --ouput' in capsys.readouterr().err
