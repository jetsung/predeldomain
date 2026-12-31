import json

import pytest

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.guokeyun_whois import GuokeyunWhoisPlatform
from predeldomain.platform.guokeyun_whois import parse_response as parse_guokeyun_whois

"""
国科云 whois 接口平台的「响应 → 结论」解析测试。
样本取自 2026-12-31 的实测响应（仓库根 guokeyun.log）。
"""

WHOIS_AVAILABLE = json.dumps(
    {'status': 200, 'msg': 'ok', 'data': {'Whois Info': 'No matching record.,'}}
)
WHOIS_UNAVAILABLE = json.dumps(
    {
        'status': 200,
        'msg': 'ok',
        'data': {
            'Whois Info': (
                'Domain Name: asfd.cn,ROID: 20250104s10001s63611341-cn,'
                'Domain Status: ok,Registrant: 该域名已采取WHOIS隐私保护服务,'
                'Sponsoring Registrar: 成都西维数码科技有限公司,'
                'Registration Time: 2025-01-04 21:03:06'
            ),
            'Registration Time': ' 2025-01-04 21:03:06',
        },
    },
    ensure_ascii=False,
)
WHOIS_BAD_STATUS = json.dumps({'status': 500, 'msg': 'error', 'data': None})
WHOIS_RESULT_NOT_STR = json.dumps(
    {'status': 200, 'msg': 'ok', 'data': {'Whois Info': 1}}
)
WHOIS_DATA_NOT_OBJECT = json.dumps({'status': 200, 'msg': 'ok', 'data': 'null'})


class TestGuokeyunWhois:
    def test_unregistered_is_available(self):
        assert parse_guokeyun_whois(WHOIS_AVAILABLE) is Verdict.AVAILABLE

    def test_registered_is_unavailable(self):
        assert parse_guokeyun_whois(WHOIS_UNAVAILABLE) is Verdict.UNAVAILABLE

    def test_bad_status_is_transient(self):
        with pytest.raises(TransientError):
            parse_guokeyun_whois(WHOIS_BAD_STATUS)

    def test_whois_info_not_str_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_guokeyun_whois(WHOIS_RESULT_NOT_STR)

    def test_data_not_object_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_guokeyun_whois(WHOIS_DATA_NOT_OBJECT)

    def test_non_json_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_guokeyun_whois('<html>blocked</html>')

    def test_missing_whois_info_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_guokeyun_whois('{"status": 200, "msg": "ok", "data": {}}')

    def test_unrecognized_whois_info_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_guokeyun_whois(
                json.dumps({'status': 200, 'msg': 'ok', 'data': {'Whois Info': '???'}})
            )

    def test_only_cn_is_supported(self):
        """实测样本只有 .cn；其它后缀未验证，不声明支持。"""
        platform = GuokeyunWhoisPlatform()
        assert platform.supports('example.cn')
        assert not platform.supports('example.top')
        assert not platform.supports('example.com')
        assert platform.name == 'guokeyun_whois'
        assert platform.required_env == ()
