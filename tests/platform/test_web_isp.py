import json

import pytest

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.qcloud import parse_response as parse_qcloud
from predeldomain.platform.qcloud import QCloudPlatform
from predeldomain.platform.westxyz import parse_response as parse_westxyz
from predeldomain.platform.zzidc import parse_response as parse_zzidc

"""
三家网页平台的「响应 → 结论」解析测试。样本取自 2026-12-26/27 的实测响应。
"""

QCLOUD_UNREGISTERED = (
    '{"code":"FailedOperation.DomainNotRegisterFailed","message":"域名未注册",'
    '"data":{"Response":{"Error":{"Code":"FailedOperation.DomainNotRegisterFailed",'
    '"Message":"域名未注册"}}}}'
)
QCLOUD_REGISTERED = json.dumps(
    {
        'code': 0,
        'data': {
            'Response': {
                'WhoisInfo': {
                    'Info': '{"status": ["clientTransferProhibited"], '
                    '"nameservers": ["ns1.dyna-ns.net", "ns2.dyna-ns.net"]}'
                }
            }
        },
    },
    ensure_ascii=False,
)
# 实测：该接口对 .top 域名（含已注册的 baidu.top）一律返回此错误
QCLOUD_TOP_UNSUPPORTED = (
    '{"code":"FailedOperation.GetWhoisInfoFailed","message":"获取whois信息失败，请稍后重试。",'
    '"data":{"Response":{"Error":{"Code":"FailedOperation.GetWhoisInfoFailed",'
    '"Message":"获取whois信息失败，请稍后重试。"}}}}'
)

WESTXYZ_REGISTERED = (
    '{"id":"47927486","body":"Domain Name: baiducn.cn","expdate":"2027-10-03",'
    '"nameserver":"ns1.dyna-ns.net","regdate":"2026-10-03 23:04:36",'
    '"registrer":"Dynadot Inc","status":"clientTransferProhibited","code":200,"ismine":false}'
)
WESTXYZ_UNREGISTERED = (
    '{"regdate":"","expdate":"1970-01-01 08:00:00","status":"","nameserver":"",'
    '"body":"No matching record.<br/>","domain":"zzq7xk2mwp943v.cn","code":100,"ismine":false}'
)

ZZIDC_REGISTERED = '({dm:"baiducn.cn", tld:"cn", val: 2})'
ZZIDC_UNREGISTERED = '({dm:"zzq7xk2mwp943v.cn", tld:"cn", val: 1})'


class TestQcloud:
    def test_unregistered_is_available(self):
        assert parse_qcloud(QCLOUD_UNREGISTERED) is Verdict.AVAILABLE

    def test_registered_is_unavailable(self):
        assert parse_qcloud(QCLOUD_REGISTERED) is Verdict.UNAVAILABLE

    def test_business_error_is_transient(self):
        with pytest.raises(TransientError):
            parse_qcloud('{"code":"FailedOperation.SomeOtherFailure"}')

    def test_unknown_shape_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_qcloud('{"data": "nothing recognizable"}')

    def test_non_json_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_qcloud('<html>blocked</html>')

    def test_top_is_not_supported(self):
        """实测该接口不支持 .top：声明后缀，避免整批域名走一遍失败回池。"""
        platform = QCloudPlatform()
        assert platform.supports('example.cn')
        assert not platform.supports('example.top')

    def test_top_failure_response_is_transient(self):
        """即使收到 .top 的失败响应，也不得判为不可注册或可注册。"""
        with pytest.raises(TransientError):
            parse_qcloud(QCLOUD_TOP_UNSUPPORTED)


class TestWestxyz:
    def test_unregistered_is_available(self):
        assert parse_westxyz(WESTXYZ_UNREGISTERED) is Verdict.AVAILABLE

    def test_registered_is_unavailable(self):
        assert parse_westxyz(WESTXYZ_REGISTERED) is Verdict.UNAVAILABLE

    def test_unknown_code_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_westxyz('{"code":500,"err":"请重试"}')

    def test_missing_code_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_westxyz('{"regdate":"2020-01-01"}')

    def test_non_json_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_westxyz('')


class TestZzidc:
    def test_unregistered_is_available(self):
        assert parse_zzidc(ZZIDC_UNREGISTERED) is Verdict.AVAILABLE

    def test_registered_is_unavailable(self):
        assert parse_zzidc(ZZIDC_REGISTERED) is Verdict.UNAVAILABLE

    def test_unknown_val_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_zzidc('({dm:"x.cn", tld:"cn", val: 3})')

    def test_missing_val_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_zzidc('({dm:"x.cn", tld:"cn"})')
