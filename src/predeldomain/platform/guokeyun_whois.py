import json

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.http import HttpPlatform

"""
国科云（guokeyun.com）whois 接口平台

与 guokeyun.checkDomain 同站点的第二个接口，作为备用渠道：
checkDomain 被限流或改版时，把本平台登记进 registry 即可启用。
"""

WHOIS_URL = 'https://www.guokeyun.com/front/website/whois'

#: 可注册时 whois 信息里的固定文案
NO_MATCHING_RECORD = 'No matching record'


def parse_response(text: str) -> Verdict:
    """「响应体 → 结论」：whois 信息含 No matching record 为可注册。"""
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
    info = data.get('Whois Info')
    if not isinstance(info, str):
        raise ParseError(f'响应缺少 Whois Info: {text[:80]}')
    if NO_MATCHING_RECORD in info:
        return Verdict.AVAILABLE
    if 'Domain Name:' in info:
        return Verdict.UNAVAILABLE
    raise ParseError(f'无法识别的 Whois Info: {text[:80]}')


class GuokeyunWhoisPlatform(HttpPlatform):
    name = 'guokeyun_whois'
    # 与 guokeyun 一致：实测样本只有 .cn，其它后缀未验证，不声明支持
    supported_suffixes = ('.cn',)

    def check(self, domain: str) -> Verdict:
        response = self.request(
            'GET',
            WHOIS_URL,
            params={'domainName': domain},
            headers={'Referer': 'https://www.guokeyun.com/queryWhois.html'},
        )
        return parse_response(response.text)
