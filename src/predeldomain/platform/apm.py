import json

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.http import HttpPlatform

"""
APM（whois.apm.cn）网页接口平台

接口带配额（实测上限 20 次，时间窗口未说明），定位为补充渠道：
配额耗尽时响应归为查询失败回池，由其它平台接手，不会误判结论。
"""

WHOIS_APM_URL = 'https://whois.apm.cn/api/whois'


def parse_response(text: str) -> Verdict:
    """「响应体 → 结论」：ok 为 true 时以 record.available 的布尔值判定。

    record.errors 不参与判定：主数据源（cnnic whois）不完整时接口会
    自动降级到备用数据源（如 4.cn）并给出确定的 available，errors 只
    记录降级原因。
    """
    try:
        resp = json.loads(text)
    except ValueError as e:
        raise ParseError(f'响应不是 JSON: {text[:80]}') from e
    if not isinstance(resp, dict):
        raise ParseError(f'响应不是对象: {text[:80]}')

    if resp.get('ok') is not True:
        raise TransientError(f'业务状态 ok={resp.get("ok")!r}: {text[:80]}')

    record = resp.get('record')
    if not isinstance(record, dict):
        raise ParseError(f'响应缺少 record 对象: {text[:80]}')
    available = record.get('available')
    if available is True:
        return Verdict.AVAILABLE
    if available is False:
        return Verdict.UNAVAILABLE
    raise ParseError(f'available 不是布尔值: {text[:80]}')


class ApmPlatform(HttpPlatform):
    name = 'apm'
    # 实测（2027-01-01）.cn 与 .top 样本均验证可用；其它后缀未验证，不声明支持
    supported_suffixes = ('.cn', '.top')

    def check(self, domain: str) -> Verdict:
        response = self.request(
            'GET',
            WHOIS_APM_URL,
            params={'domain': domain},
            headers={'Referer': 'https://whois.apm.cn/'},
        )
        return parse_response(response.text)
