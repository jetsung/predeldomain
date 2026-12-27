import re

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import Verdict
from predeldomain.platform.http import HttpPlatform

"""
景安网络（zzidc.com）平台
"""

WHOIS_ZZIDC_URL = 'https://www.zzidc.com/domain/checkDomain'

VAL_PATTERN = re.compile(r'val:\s*(-?\d+)')


def parse_response(text: str) -> Verdict:
    """「响应体 → 结论」：val 1 为可注册，2 为已注册，其余无法识别。"""
    match = VAL_PATTERN.search(text)
    if not match:
        raise ParseError(f'响应中没有 val 字段: {text[:80]}')
    val = match.group(1)
    if val == '1':
        return Verdict.AVAILABLE
    if val == '2':
        return Verdict.UNAVAILABLE
    raise ParseError(f'无法识别的 val={val}: {text[:80]}')


class ZzidcPlatform(HttpPlatform):
    name = 'zzidc'

    def check(self, domain: str) -> Verdict:
        response = self.request(
            'POST',
            WHOIS_ZZIDC_URL,
            data={'domain': domain},
            headers={
                'Origin': 'https://www.zzidc.com',
                'Referer': 'https://www.zzidc.com/',
                'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            },
        )
        return parse_response(response.text)
