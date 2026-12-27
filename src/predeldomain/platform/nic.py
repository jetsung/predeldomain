from predeldomain.platform.base import ParseError
from predeldomain.platform.base import RateLimitedError
from predeldomain.platform.base import Verdict
from predeldomain.platform.http import HttpPlatform

"""
nic.top 注册局网页接口平台

接口限制每 IP 每小时 5 次，且要求提交不带后缀的域名主体。
"""

WHOIS_NIC_TOP_URL = 'https://www.nic.top/cn/whoischeck.asp'

#: 5 次/小时 → 相邻请求至少 12 分钟
MIN_INTERVAL_SECONDS = 720.0


class NicTopPlatform(HttpPlatform):
    name = 'nic'
    supported_suffixes = ('.top',)
    min_interval = MIN_INTERVAL_SECONDS

    def check(self, domain: str) -> Verdict:
        body = domain.rsplit('.', 1)[0]
        response = self.request(
            'POST',
            WHOIS_NIC_TOP_URL,
            data={'domainName': body},
            headers={'Referer': 'https://www.nic.top/cn/'},
        )
        return parse_response(response.text)


def parse_response(text: str) -> Verdict:
    """「响应体 → 结论」：先识别限流，再以文案与 whois 信息判定。"""
    if '查询过于频繁' in text:
        raise RateLimitedError(f'接口限流: {text[:80]}')
    if 'is available' in text:
        return Verdict.AVAILABLE
    if 'Domain Name:' in text:
        return Verdict.UNAVAILABLE
    raise ParseError(f'无法识别的响应: {text[:80]}')
