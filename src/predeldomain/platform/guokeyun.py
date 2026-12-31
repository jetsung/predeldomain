import json

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.http import HttpPlatform

"""
国科云（guokeyun.com）平台
"""

CHECK_DOMAIN_URL = 'https://www.guokeyun.com/front/domain/checkDomain'


def parse_response(text: str) -> Verdict:
    """「响应体 → 结论」：status 200 时以 data.result 的布尔值判定。"""
    try:
        resp = json.loads(text)
    except ValueError as e:
        raise ParseError(f'响应不是 JSON: {text[:80]}') from e
    if not isinstance(resp, dict):
        raise ParseError(f'响应不是对象: {text[:80]}')

    status = resp.get('status')
    if status != 200:
        raise TransientError(f'业务状态 {status!r}: {text[:80]}')

    data = resp.get('data')
    if not isinstance(data, dict):
        raise ParseError(f'响应缺少 data 对象: {text[:80]}')
    result = data.get('result')
    if result is True:
        return Verdict.AVAILABLE
    if result is False:
        return Verdict.UNAVAILABLE
    raise ParseError(f'result 不是布尔值: {text[:80]}')


class GuokeyunPlatform(HttpPlatform):
    name = 'guokeyun'
    # 实测（2026-12-31）只有 .cn 样本；其它后缀未验证，不声明支持
    supported_suffixes = ('.cn',)

    def check(self, domain: str) -> Verdict:
        response = self.request(
            'GET',
            CHECK_DOMAIN_URL,
            params={'domainName': domain},
            headers={'Referer': 'https://www.guokeyun.com/domainNameQuery.html'},
        )
        return parse_response(response.text)
