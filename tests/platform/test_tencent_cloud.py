import json

import pytest

from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict
from predeldomain.platform.tencent_cloud import ACTION
from predeldomain.platform.tencent_cloud import parse_response
from predeldomain.platform.tencent_cloud import SERVICE
from predeldomain.platform.tencent_cloud import sign
from predeldomain.platform.tencent_cloud import TencentCloudPlatform
from predeldomain.platform.tencent_cloud import VERSION

"""
腾讯云平台测试。签名锚定向量的输入取自官方文档示例（时间戳 1551113065、
cvm DescribeInstances、payload 含「未命名」），密钥为文档示例密钥的
EXAMPLE 化身；签名期望值由本实现首次计算后锚定，用于锁定实现不漂移。
真实签名正确性由 8.4 的真实调用验证。

SecretId 不沿用文档示例值：它形如 AKID 加 32 位字母数字，会命中 GitHub
推送保护的密钥模式，推送被拒。SecretId 只出现在 Credential 段、不参与
签名计算，换成占位值不影响锚定的签名。
"""

DOC_PAYLOAD = (
    '{"Limit": 1, "Filters": [{"Values": ["未命名"], "Name": "instance-name"}]}'
)
ANCHOR_TIMESTAMP = 1551113065
ANCHOR_SECRET_ID = 'EXAMPLE_SECRET_ID'
ANCHOR_SECRET_KEY = 'Gu5t9xGARNpq86cd98joQYCN3EXAMPLE'
ANCHOR_SIGNATURE = (
    'TC3-HMAC-SHA256 '
    f'Credential={ANCHOR_SECRET_ID}/2019-02-25/cvm/tc3_request, '
    'SignedHeaders=content-type;host;x-tc-action, '
    'Signature=cad60d6debf468e221141dbfeb0acef785415fc93660e8a6c87fbd8768a5cd74'
)


def test_sign_anchor_vector():
    assert (
        sign(
            ANCHOR_SECRET_ID,
            ANCHOR_SECRET_KEY,
            ANCHOR_TIMESTAMP,
            DOC_PAYLOAD,
            service='cvm',
            host='cvm.tencentcloudapi.com',
            action='DescribeInstances',
        )
        == ANCHOR_SIGNATURE
    )


def test_sign_changes_with_key():
    a = sign('id-a', 'key-a', ANCHOR_TIMESTAMP, DOC_PAYLOAD)
    b = sign('id-b', 'key-b', ANCHOR_TIMESTAMP, DOC_PAYLOAD)
    assert a != b


def test_parse_available():
    text = json.dumps({'Response': {'Available': True, 'DomainName': 'example.top'}})
    assert parse_response(text) is Verdict.AVAILABLE


def test_parse_unavailable():
    text = json.dumps({'Response': {'Available': False, 'DomainName': 'example.top'}})
    assert parse_response(text) is Verdict.UNAVAILABLE


def test_business_error_is_transient():
    text = json.dumps(
        {
            'Response': {
                'Error': {
                    'Code': 'FailedOperation.CheckDomainFailed',
                    'Message': '域名查询失败',
                }
            }
        }
    )
    with pytest.raises(TransientError):
        parse_response(text)


def test_auth_failure_is_config_error():
    text = json.dumps(
        {
            'Response': {
                'Error': {
                    'Code': 'AuthFailure.SignatureFailure',
                    'Message': '签名错误',
                }
            }
        }
    )
    with pytest.raises(ConfigError):
        parse_response(text)


def test_missing_available_is_parse_error():
    with pytest.raises(ParseError):
        parse_response(json.dumps({'Response': {'DomainName': 'example.top'}}))


def test_check_builds_correct_request(monkeypatch):
    monkeypatch.setenv('TENCENT_SECRET_ID', 'test-id')
    monkeypatch.setenv('TENCENT_SECRET_KEY', 'test-key')
    platform = TencentCloudPlatform()
    seen = {}

    def fake_request(method, url, **kwargs):
        seen['method'] = method
        seen['url'] = url
        seen['headers'] = kwargs.get('headers', {})
        seen['payload'] = kwargs.get('data')
        return type('R', (), {'text': json.dumps({'Response': {'Available': True}})})()

    platform.request = fake_request
    assert platform.check('example.top') is Verdict.AVAILABLE

    assert seen['method'] == 'POST'
    assert seen['url'] == 'https://domain.tencentcloudapi.com/'
    headers = seen['headers']
    assert headers['X-TC-Action'] == ACTION
    assert headers['X-TC-Version'] == VERSION
    assert int(headers['X-TC-Timestamp']) > 0
    assert headers['Authorization'].startswith('TC3-HMAC-SHA256 Credential=test-id/')
    payload = json.loads(seen['payload'])
    assert payload == {'DomainName': 'example.top'}


def test_required_env():
    platform = TencentCloudPlatform()
    assert platform.required_env == ('TENCENT_SECRET_ID', 'TENCENT_SECRET_KEY')
    assert SERVICE == 'domain'
