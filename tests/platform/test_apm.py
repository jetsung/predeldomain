import json

import pytest

from predeldomain.platform.apm import ApmPlatform
from predeldomain.platform.apm import parse_response as parse_apm
from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict

"""
APM（whois.apm.cn）平台的「响应 → 结论」解析测试。
样本取自 2027-01-01 的实测响应（仓库根 apm.log）。
"""

# 已注册（gcli.cn，数据源 whois / whois.cnnic.cn），截取自实测响应
APM_UNAVAILABLE = json.dumps(  # .cn 样本
    {
        'ok': True,
        'record': {
            'domain': 'gcli.cn',
            'tld': 'cn',
            'available': False,
            'source': 'whois',
            'server': 'whois.cnnic.cn',
            'registrar': '浙江贰贰网络有限公司',
            'expiresAt': '2029-02-24 04:04:23',
            'errors': [],
            'cached': False,
        },
        'changed': False,
        'cached': False,
        'quota': {'used': 3, 'limit': 20},
    },
    ensure_ascii=False,
)
# 已注册（baidu.top，数据源 whois / whois.nic.top），截取自 2027-01-01 实测响应
APM_UNAVAILABLE_TOP = json.dumps(
    {
        'ok': True,
        'record': {
            'domain': 'baidu.top',
            'tld': 'top',
            'available': False,
            'source': 'whois',
            'server': 'whois.nic.top',
            'errors': [],
            'cached': False,
        },
        'changed': False,
        'cached': False,
        'quota': {'used': 11, 'limit': 20},
    },
    ensure_ascii=False,
)
# 可注册（skiy.cn）：主数据源不完整、自动降级到 4.cn，errors 非空但结论确定
APM_AVAILABLE_DEGRADED = json.dumps(
    {
        'ok': True,
        'record': {
            'domain': 'skiy.cn',
            'tld': 'cn',
            'available': True,
            'source': '4cn',
            'server': 'whois.4.cn',
            'errors': ['WHOIS 服务器 whois.cnnic.cn 返回内容不完整'],
            'cached': False,
        },
        'changed': False,
        'cached': False,
        'quota': {'used': 6, 'limit': 20},
    },
    ensure_ascii=False,
)
# ok 不为 true：业务侧查询失败（配额耗尽等可能的形态之一）
APM_OK_FALSE = json.dumps(
    {'ok': False, 'record': None, 'quota': {'used': 20, 'limit': 20}}
)
# ok 缺失
APM_OK_MISSING = json.dumps({'record': {'available': True}})
# record 不是对象
APM_RECORD_NOT_OBJECT = json.dumps({'ok': True, 'record': 'null'})
# available 不是布尔值
APM_AVAILABLE_NOT_BOOL = json.dumps({'ok': True, 'record': {'available': 'true'}})
# available 缺失
APM_AVAILABLE_MISSING = json.dumps({'ok': True, 'record': {'domain': 'x.cn'}})


class TestApm:
    def test_unregistered_is_available(self):
        assert parse_apm(APM_AVAILABLE_DEGRADED) is Verdict.AVAILABLE

    def test_degraded_errors_do_not_change_verdict(self):
        """errors 非空（数据源降级原因）但 available 确定：以 available 为准。"""
        resp = json.loads(APM_AVAILABLE_DEGRADED)
        assert resp['record']['errors']  # 样本确实带降级原因
        assert parse_apm(APM_AVAILABLE_DEGRADED) is Verdict.AVAILABLE

    def test_registered_is_unavailable(self):
        assert parse_apm(APM_UNAVAILABLE) is Verdict.UNAVAILABLE

    def test_top_registered_is_unavailable(self):
        """2027-01-01 实测：baidu.top → 不可注册（数据源 whois.nic.top）。"""
        assert parse_apm(APM_UNAVAILABLE_TOP) is Verdict.UNAVAILABLE

    def test_ok_false_is_transient(self):
        with pytest.raises(TransientError):
            parse_apm(APM_OK_FALSE)

    def test_ok_missing_is_transient(self):
        with pytest.raises(TransientError):
            parse_apm(APM_OK_MISSING)

    def test_record_not_object_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_apm(APM_RECORD_NOT_OBJECT)

    def test_available_not_bool_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_apm(APM_AVAILABLE_NOT_BOOL)

    def test_available_missing_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_apm(APM_AVAILABLE_MISSING)

    def test_non_json_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_apm('<html>blocked</html>')

    def test_only_cn_and_top_are_supported(self):
        """实测样本为 .cn 与 .top（2027-01-01）；其它后缀未验证，不声明支持。"""
        platform = ApmPlatform()
        assert platform.supports('example.cn')
        assert platform.supports('example.top')
        assert not platform.supports('example.com')
        assert platform.name == 'apm'
        assert platform.required_env == ()
