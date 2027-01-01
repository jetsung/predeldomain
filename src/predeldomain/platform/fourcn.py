import json

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.http import HttpPlatform

"""
四麦/数麦（whois.4.cn）whois 接口平台

平台名 4cn 非合法 Python 标识符（不能以数字开头），故模块名取 fourcn、
类名取 FourCnPlatform；registry 以类属性 name（字符串 '4cn'）作登记键。
与 apm 的降级数据源同源（parser 同为 Duomai_Domain_Whois_Parser_Default）。
"""

MAIN_URL = 'https://whois.4.cn/api/main'

#: meta_data 兜底判定文案：可注册（.cn 为 No matching record.，.top 为 does not exist）
AVAILABLE_MARKERS = ('No matching record', 'does not exist')
#: meta_data 兜底判定文案：已注册（完整 whois 以 Domain Name: 开头）
UNAVAILABLE_MARKER = 'Domain Name:'


def parse_response(text: str) -> Verdict:
    """「响应体 → 结论」：retcode 为 0 时以 data.flag 判定，meta_data 兜底。

    flag 是稳定二值标志（"0" 可注册 / "1" 已注册）且后缀无关；meta_data
    文案因后缀与数据源而异，仅在 flag 异常时兜底，避免把确定结论误判为
    解析失败。data 中的注册信息字段一律不参与判定。
    """
    try:
        resp = json.loads(text)
    except ValueError as e:
        raise ParseError(f'响应不是 JSON: {text[:80]}') from e
    if not isinstance(resp, dict):
        raise ParseError(f'响应不是对象: {text[:80]}')

    retcode = resp.get('retcode')
    if retcode != 0:
        raise TransientError(f'业务状态 retcode={retcode!r}: {text[:80]}')

    data = resp.get('data')
    if not isinstance(data, dict):
        raise ParseError(f'响应缺少 data 对象: {text[:80]}')

    flag = data.get('flag')
    if flag == '0':
        return Verdict.AVAILABLE
    if flag == '1':
        return Verdict.UNAVAILABLE

    # flag 非 "0"/"1"：回退 meta_data 文案判定
    meta = data.get('meta_data')
    if isinstance(meta, str):
        if any(marker in meta for marker in AVAILABLE_MARKERS):
            return Verdict.AVAILABLE
        if UNAVAILABLE_MARKER in meta:
            return Verdict.UNAVAILABLE
    raise ParseError(f'flag 与 meta_data 均无法识别: {text[:80]}')


class FourCnPlatform(HttpPlatform):
    name = '4cn'
    # 实测（2027-01-01）.cn 与 .top 样本均验证可用；其它后缀未验证，不声明支持
    supported_suffixes = ('.cn', '.top')

    def check(self, domain: str) -> Verdict:
        response = self.request(
            'POST',
            MAIN_URL,
            data={'domain': domain},
            headers={
                'Origin': 'https://whois.4.cn',
                'Referer': 'https://whois.4.cn/',
            },
        )
        return parse_response(response.text)
