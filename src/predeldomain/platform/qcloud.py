import json

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.http import HttpPlatform

"""
腾讯云（dnspod capi 网页接口）平台
"""

WHOIS_TENCENT_URL = (
    'https://dnspod.cloud.tencent.com/cgi/capi'
    '?action=DescribeWhoisInfoSpecial&csrfCode=&innerCapiMark=1'
)

REQUEST_DATA = {
    'Version': '2018-08-08',
    'serviceType': 'domain',
    'api': 'DescribeWhoisInfoSpecial',
    'dpNodeCustomClientIPField': 'RealClientIP',
}


def parse_response(text: str) -> Verdict:
    """「响应体 → 结论」：message 含「未注册」为可注册，code 0 为已注册。"""
    try:
        resp = json.loads(text)
    except ValueError as e:
        raise ParseError(f'响应不是 JSON: {text[:80]}') from e
    if not isinstance(resp, dict):
        raise ParseError(f'响应不是对象: {text[:80]}')

    message = resp.get('message')
    if isinstance(message, str) and '未注册' in message:
        return Verdict.AVAILABLE

    code = resp.get('code')
    if code == 0:
        return Verdict.UNAVAILABLE
    if isinstance(code, str) and 'DomainNotRegisterFailed' in code:
        return Verdict.AVAILABLE
    if isinstance(code, str):
        # 其它业务错误（查询失败、限流等）回池重试
        raise TransientError(f'业务错误 {code}: {text[:80]}')
    raise ParseError(f'无法识别的响应: {text[:80]}')


class QCloudPlatform(HttpPlatform):
    name = 'qcloud'
    # 实测（2026-12-27）：该接口对 .com/.net/.org/.xyz/.cn 正常，
    # 但对 .top 一律返回 FailedOperation.GetWhoisInfoFailed，故只声明 .cn
    supported_suffixes = ('.cn',)

    def check(self, domain: str) -> Verdict:
        data = {**REQUEST_DATA, 'DomainName': domain}
        response = self.request(
            'POST',
            WHOIS_TENCENT_URL,
            json=data,
            headers={
                'Origin': 'https://whois.cloud.tencent.com',
                'Referer': 'https://whois.cloud.tencent.com/',
                'Content-Type': 'application/json; charset=UTF-8',
            },
        )
        return parse_response(response.text)
