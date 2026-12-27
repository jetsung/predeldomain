import json

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import Verdict
from predeldomain.platform.http import HttpPlatform

"""
西部数码（west.xyz）平台
"""

WHOIS_WESTXYZ_URL = (
    'https://www.west.xyz/web/whois/whoisinfo?domain={}&server=&refresh=0'
)


def parse_response(text: str) -> Verdict:
    """「响应体 → 结论」：code 100/200 时以 regdate 是否为空判定。"""
    try:
        resp = json.loads(text)
    except ValueError as e:
        raise ParseError(f'响应不是 JSON: {text[:80]}') from e
    if not isinstance(resp, dict):
        raise ParseError(f'响应不是对象: {text[:80]}')

    code = resp.get('code')
    if code in (100, 200):
        return Verdict.AVAILABLE if not resp.get('regdate') else Verdict.UNAVAILABLE
    raise ParseError(f'无法识别的响应 code={code!r}: {text[:80]}')


class WestXyzPlatform(HttpPlatform):
    name = 'westxyz'

    def check(self, domain: str) -> Verdict:
        response = self.request(
            'GET',
            WHOIS_WESTXYZ_URL.format(domain),
            headers={'Referer': 'https://www.west.xyz/en/domain/whois.asp'},
        )
        return parse_response(response.text)
