import json

import pytest

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.fourcn import FourCnPlatform
from predeldomain.platform.fourcn import parse_response as parse_4cn

"""
四麦/数麦（whois.4.cn）平台的「响应 → 结论」解析测试。
样本取自 2027-01-01 的实测响应（仓库根 4.log 与补充探测）。
"""

# 可注册（skiy.cn，.cn）：flag "0"，meta_data 为 No matching record.
FOURCN_AVAILABLE_CN = json.dumps(
    {
        'retcode': 0,
        'data': {
            'domain_name': 'skiy.cn',
            'flag': '0',
            'meta_data': 'No matching record.',
            'parser': 'Duomai_Domain_Whois_Parser_Default',
            'status': [],
            'nameserver': [],
        },
    }
)
# 可注册（未注册 .top）：flag "0"，meta_data 为 does not exist 文案
FOURCN_AVAILABLE_TOP = json.dumps(
    {
        'retcode': 0,
        'data': {
            'domain_name': '4540511q7x9.top',
            'flag': '0',
            'meta_data': 'The queried object does not exist: 4540511q7x9.top',
            'parser': 'Duomai_Domain_Whois_Parser_Default',
        },
    }
)
# 已注册（asdf.cn，.cn）：flag "1"，meta_data 含完整 whois
FOURCN_UNAVAILABLE_CN = json.dumps(
    {
        'retcode': 0,
        'data': {
            'domain_name': 'asdf.cn',
            'flag': '1',
            'meta_data': 'Domain Name: asdf.cn\nROID: 20040412s10001s01371236-cn\nRegistrant: 汤小波\nExpiration Time: 2027-04-12 11:30:11\n',
            'registrars': '阿里云计算有限公司（万网）',
            'nameserver': ['heidi.ns.cloudflare.com', 'dean.ns.cloudflare.com'],
        },
    },
    ensure_ascii=False,
)
# 已注册（baidu.top，.top）：flag "1"
FOURCN_UNAVAILABLE_TOP = json.dumps(
    {
        'retcode': 0,
        'data': {
            'domain_name': 'baidu.top',
            'flag': '1',
            'meta_data': 'Domain Name: baidu.top\nRegistry Domain ID: ...\n',
        },
    },
    ensure_ascii=False,
)
# retcode 非 0：业务侧查询失败（实测参数错误为 801，data 为空对象）
FOURCN_BAD_RETCODE = json.dumps({'retcode': 801, 'data': {}})
# retcode 缺失
FOURCN_RETCODE_MISSING = json.dumps({'data': {'flag': '0'}})
# flag 异常但 meta_data 可识别为可注册（兜底）
FOURCN_FLAG_ODD_AVAILABLE = json.dumps(
    {'retcode': 0, 'data': {'flag': '2', 'meta_data': 'No matching record.'}}
)
# flag 异常但 meta_data 可识别为已注册（兜底）
FOURCN_FLAG_ODD_UNAVAILABLE = json.dumps(
    {'retcode': 0, 'data': {'flag': '', 'meta_data': 'Domain Name: x.cn\n'}}
)
# flag 与 meta_data 均不可识别
FOURCN_UNRECOGNIZABLE = json.dumps(
    {'retcode': 0, 'data': {'flag': '9', 'meta_data': 'something unknown'}}
)
# data 不是对象
FOURCN_DATA_NOT_OBJECT = json.dumps({'retcode': 0, 'data': 'null'})


class TestFourCn:
    def test_cn_unregistered_is_available(self):
        assert parse_4cn(FOURCN_AVAILABLE_CN) is Verdict.AVAILABLE

    def test_top_unregistered_is_available(self):
        """2027-01-01 实测：未注册 .top 的 meta_data 为 does not exist 文案。"""
        assert parse_4cn(FOURCN_AVAILABLE_TOP) is Verdict.AVAILABLE

    def test_cn_registered_is_unavailable(self):
        assert parse_4cn(FOURCN_UNAVAILABLE_CN) is Verdict.UNAVAILABLE

    def test_top_registered_is_unavailable(self):
        """2027-01-01 实测：baidu.top → flag "1"。"""
        assert parse_4cn(FOURCN_UNAVAILABLE_TOP) is Verdict.UNAVAILABLE

    def test_bad_retcode_is_transient(self):
        with pytest.raises(TransientError):
            parse_4cn(FOURCN_BAD_RETCODE)

    def test_retcode_missing_is_transient(self):
        with pytest.raises(TransientError):
            parse_4cn(FOURCN_RETCODE_MISSING)

    def test_odd_flag_falls_back_to_meta_available(self):
        """flag 非 "0"/"1" 时回退 meta_data 文案：No matching record → 可注册。"""
        assert parse_4cn(FOURCN_FLAG_ODD_AVAILABLE) is Verdict.AVAILABLE

    def test_odd_flag_falls_back_to_meta_unavailable(self):
        """flag 非 "0"/"1" 时回退 meta_data 文案：Domain Name: → 不可注册。"""
        assert parse_4cn(FOURCN_FLAG_ODD_UNAVAILABLE) is Verdict.UNAVAILABLE

    def test_unrecognizable_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_4cn(FOURCN_UNRECOGNIZABLE)

    def test_data_not_object_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_4cn(FOURCN_DATA_NOT_OBJECT)

    def test_non_json_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_4cn('<html>blocked</html>')

    def test_only_cn_and_top_are_supported(self):
        """实测样本为 .cn 与 .top（2027-01-01）；其它后缀未验证，不声明支持。"""
        platform = FourCnPlatform()
        assert platform.supports('example.cn')
        assert platform.supports('example.top')
        assert not platform.supports('example.com')
        assert platform.name == '4cn'
        assert platform.required_env == ()
