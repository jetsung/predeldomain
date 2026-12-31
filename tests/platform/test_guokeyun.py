import json

import pytest

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.guokeyun import GuokeyunPlatform
from predeldomain.platform.guokeyun import parse_response as parse_guokeyun

"""
国科云（guokeyun.com）平台的「响应 → 结论」解析测试。
样本取自 2026-12-31 的实测响应（仓库根 guokeyun.log）。
"""

GUOKEYUN_AVAILABLE = json.dumps(
    {
        'status': 200,
        'msg': 'ok',
        'data': {'result': True, 'realTime': 1, 'buyPrice': 280.00, 'beian': False},
    }
)
GUOKEYUN_UNAVAILABLE = json.dumps(
    {
        'status': 200,
        'msg': 'ok',
        'data': {
            'result': False,
            'realTime': 1,
            'reason': 'Domain Exist',
            'beian': False,
        },
    }
)
# status 非 200：业务侧查询失败
GUOKEYUN_BAD_STATUS = json.dumps({'status': 500, 'msg': 'error', 'data': None})
# result 不是布尔值
GUOKEYUN_RESULT_NOT_BOOL = json.dumps(
    {'status': 200, 'msg': 'ok', 'data': {'result': 'true'}}
)
# data 不是对象
GUOKEYUN_DATA_NOT_OBJECT = json.dumps({'status': 200, 'msg': 'ok', 'data': 'null'})


class TestGuokeyun:
    def test_unregistered_is_available(self):
        assert parse_guokeyun(GUOKEYUN_AVAILABLE) is Verdict.AVAILABLE

    def test_registered_is_unavailable(self):
        assert parse_guokeyun(GUOKEYUN_UNAVAILABLE) is Verdict.UNAVAILABLE

    def test_bad_status_is_transient(self):
        with pytest.raises(TransientError):
            parse_guokeyun(GUOKEYUN_BAD_STATUS)

    def test_result_not_bool_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_guokeyun(GUOKEYUN_RESULT_NOT_BOOL)

    def test_data_not_object_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_guokeyun(GUOKEYUN_DATA_NOT_OBJECT)

    def test_non_json_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_guokeyun('<html>blocked</html>')

    def test_missing_result_is_parse_error(self):
        with pytest.raises(ParseError):
            parse_guokeyun('{"status": 200, "msg": "ok", "data": {}}')

    def test_only_cn_is_supported(self):
        """实测样本只有 .cn；其它后缀未验证，不声明支持。"""
        platform = GuokeyunPlatform()
        assert platform.supports('example.cn')
        assert not platform.supports('example.top')
        assert not platform.supports('example.com')
        assert platform.name == 'guokeyun'
        assert platform.required_env == ()
