import base64
import hashlib
import hmac
import json
import os
import time
import urllib.parse
import uuid

from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.http import HttpPlatform

"""
阿里云官方 API 平台（domain.aliyuncs.com，RPC 风格 HMAC-SHA1 签名）
"""

ENDPOINT = 'domain.aliyuncs.com'
ACTION = 'CheckDomain'
VERSION = '2018-01-29'

#: Avail 取值 → 不可注册（0 不可注册、3 预登记、4 可删除预订、-2 暂停注册、-3 黑名单）
UNAVAILABLE_AVAIL = frozenset({'0', '3', '4', '-2', '-3'})

#: 这类错误码表示凭据被拒绝
CONFIG_ERROR_PREFIXES = ('InvalidAccessKeyId', 'SignatureDoesNotMatch')


def percent_encode(value: str) -> str:
    """阿里云 RPC 签名的 URL 编码：RFC3986 保留字之外全部编码。"""
    return urllib.parse.quote(str(value), safe='-_.~')


def sign(params: dict, access_key_secret: str) -> str:
    """RPC 风格签名：参数排序拼接后以 HMAC-SHA1 计算并 base64。"""
    query = '&'.join(
        f'{percent_encode(k)}={percent_encode(v)}' for k, v in sorted(params.items())
    )
    string_to_sign = 'GET&' + percent_encode('/') + '&' + percent_encode(query)
    key = (access_key_secret + '&').encode('utf-8')
    digest = hmac.new(key, string_to_sign.encode('utf-8'), hashlib.sha1).digest()
    return base64.b64encode(digest).decode('ascii')


def parse_response(text: str) -> Verdict:
    """「响应体 → 结论」：Avail 为 1 可注册，0/3/4/-2/-3 不可注册，其余失败。"""
    try:
        resp = json.loads(text)
    except ValueError as e:
        raise ParseError(f'响应不是 JSON: {text[:80]}') from e
    if not isinstance(resp, dict):
        raise ParseError(f'响应不是对象: {text[:80]}')

    if 'Code' in resp:
        code = str(resp['Code'])
        message = resp.get('Message', '')
        if code.startswith(CONFIG_ERROR_PREFIXES):
            raise ConfigError(f'阿里云鉴权失败 {code}: {message}')
        raise TransientError(f'阿里云业务错误 {code}: {message}')

    avail = resp.get('Avail')
    if avail is None:
        raise ParseError(f'响应缺少 Avail: {text[:80]}')

    avail = str(avail)
    if avail == '1':
        return Verdict.AVAILABLE
    if avail in UNAVAILABLE_AVAIL:
        return Verdict.UNAVAILABLE
    # '-1' 异常与未知取值都归为查询失败，回池重试
    raise TransientError(f'无法识别的 Avail={avail}: {text[:80]}')


class AliyunPlatform(HttpPlatform):
    name = 'aliyun'
    required_env = ('ALIYUN_ACCESS_KEY_ID', 'ALIYUN_ACCESS_KEY_SECRET')

    def check(self, domain: str) -> Verdict:
        params = {
            'Action': ACTION,
            'Version': VERSION,
            'Format': 'JSON',
            'AccessKeyId': os.environ['ALIYUN_ACCESS_KEY_ID'],
            'SignatureMethod': 'HMAC-SHA1',
            'SignatureVersion': '1.0',
            'SignatureNonce': str(uuid.uuid4()),
            'Timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'DomainName': domain,
        }
        signature = sign(params, os.environ['ALIYUN_ACCESS_KEY_SECRET'])
        query = '&'.join(
            f'{percent_encode(k)}={percent_encode(v)}'
            for k, v in sorted({**params, 'Signature': signature}.items())
        )
        response = self.request('GET', f'https://{ENDPOINT}/?{query}')
        return parse_response(response.text)
