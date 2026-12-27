import hashlib
import hmac
import json
import os
import time
from datetime import datetime
from datetime import timezone

from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.http import HttpPlatform

"""
腾讯云官方 API 平台（domain.tencentcloudapi.com，TC3-HMAC-SHA256 签名）
"""

ENDPOINT = 'domain.tencentcloudapi.com'
ACTION = 'CheckDomain'
VERSION = '2018-08-08'
SERVICE = 'domain'


def sign(
    secret_id: str,
    secret_key: str,
    timestamp: int,
    payload: str,
    service: str = SERVICE,
    host: str = ENDPOINT,
    action: str = ACTION,
) -> str:
    """TC3-HMAC-SHA256 签名，返回 Authorization 头的值。"""
    date = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime('%Y-%m-%d')

    canonical_request = (
        'POST\n'
        '/\n'
        '\n'
        f'content-type:application/json; charset=utf-8\n'
        f'host:{host}\n'
        f'x-tc-action:{action.lower()}\n'
        '\n'
        'content-type;host;x-tc-action\n'
        + hashlib.sha256(payload.encode('utf-8')).hexdigest()
    )

    string_to_sign = (
        'TC3-HMAC-SHA256\n'
        f'{timestamp}\n'
        f'{date}/{service}/tc3_request\n'
        + hashlib.sha256(canonical_request.encode('utf-8')).hexdigest()
    )

    def _hmac(key: bytes, msg: str) -> bytes:
        return hmac.new(key, msg.encode('utf-8'), hashlib.sha256).digest()

    k_date = _hmac(('TC3' + secret_key).encode('utf-8'), date)
    k_service = _hmac(k_date, service)
    k_signing = _hmac(k_service, 'tc3_request')
    signature = hmac.new(
        k_signing, string_to_sign.encode('utf-8'), hashlib.sha256
    ).hexdigest()

    return (
        f'TC3-HMAC-SHA256 Credential={secret_id}/{date}/{service}/tc3_request, '
        'SignedHeaders=content-type;host;x-tc-action, '
        f'Signature={signature}'
    )


def parse_response(text: str) -> Verdict:
    """「响应体 → 结论」：Available 字段为结论，Error 按错误码分类。"""
    try:
        resp = json.loads(text)
    except ValueError as e:
        raise ParseError(f'响应不是 JSON: {text[:80]}') from e
    if not isinstance(resp, dict):
        raise ParseError(f'响应不是对象: {text[:80]}')

    body = resp.get('Response')
    if not isinstance(body, dict):
        raise ParseError(f'响应缺少 Response: {text[:80]}')

    if 'Error' in body:
        code = str(body['Error'].get('Code', ''))
        message = body['Error'].get('Message', '')
        if code.startswith('AuthFailure'):
            raise ConfigError(f'腾讯云鉴权失败 {code}: {message}')
        raise TransientError(f'腾讯云业务错误 {code}: {message}')

    available = body.get('Available')
    if available is True:
        return Verdict.AVAILABLE
    if available is False:
        return Verdict.UNAVAILABLE
    raise ParseError(f'响应缺少 Available: {text[:80]}')


class TencentCloudPlatform(HttpPlatform):
    name = 'tencent'
    required_env = ('TENCENT_SECRET_ID', 'TENCENT_SECRET_KEY')

    def check(self, domain: str) -> Verdict:
        payload = json.dumps(
            {'DomainName': domain}, separators=(',', ':'), ensure_ascii=False
        )
        timestamp = int(time.time())
        headers = {
            'Content-Type': 'application/json; charset=utf-8',
            'X-TC-Action': ACTION,
            'X-TC-Version': VERSION,
            'X-TC-Timestamp': str(timestamp),
            'Authorization': sign(
                os.environ['TENCENT_SECRET_ID'],
                os.environ['TENCENT_SECRET_KEY'],
                timestamp,
                payload,
            ),
        }
        response = self.request(
            'POST',
            f'https://{ENDPOINT}/',
            data=payload.encode('utf-8'),
            headers=headers,
        )
        return parse_response(response.text)
