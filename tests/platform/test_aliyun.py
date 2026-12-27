import json

import pytest

from predeldomain.platform.aliyun import ACTION
from predeldomain.platform.aliyun import AliyunPlatform
from predeldomain.platform.aliyun import ENDPOINT
from predeldomain.platform.aliyun import parse_response
from predeldomain.platform.aliyun import percent_encode
from predeldomain.platform.aliyun import sign
from predeldomain.platform.aliyun import VERSION
from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import ParseError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict

"""
阿里云平台测试。签名锚定向量使用固定参数与 testid/testsecret，
期望值由本实现首次计算后锚定，用于锁定实现不漂移。
真实签名正确性由 8.4 的真实调用验证。
"""

ANCHOR_PARAMS = {
    'Action': 'CheckDomain',
    'Version': '2018-01-29',
    'Format': 'JSON',
    'AccessKeyId': 'testid',
    'SignatureMethod': 'HMAC-SHA1',
    'SignatureVersion': '1.0',
    'SignatureNonce': '831e0083-bd95-4bf3-8d4a-6d3dd1d2f4d7',
    'Timestamp': '2019-08-22T09:30:58Z',
    'DomainName': 'example.cn',
}
ANCHOR_SIGNATURE = 'NNqN7CeFkNQ/0thyWLBn5JdPGSA='


def test_sign_anchor_vector():
    assert sign(ANCHOR_PARAMS, 'testsecret') == ANCHOR_SIGNATURE


def test_sign_changes_with_secret():
    assert sign(ANCHOR_PARAMS, 'other') != ANCHOR_SIGNATURE


def test_percent_encode_rules():
    assert percent_encode('a b') == 'a%20b'
    assert percent_encode('a*b') == 'a%2Ab'
    assert percent_encode('a~b') == 'a~b'
    assert percent_encode('a:b') == 'a%3Ab'


def test_parse_available_with_string_avail():
    text = json.dumps({'RequestId': 'r1', 'Avail': '1', 'DomainName': 'example.cn'})
    assert parse_response(text) is Verdict.AVAILABLE


def test_parse_unavailable_values():
    for avail in ('0', '3', '4', '-2', '-3'):
        text = json.dumps({'Avail': avail, 'DomainName': 'example.cn'})
        assert parse_response(text) is Verdict.UNAVAILABLE, avail

    # 文档示例中 Avail 也可能以数字出现
    text = json.dumps({'Avail': 0, 'DomainName': 'example.cn'})
    assert parse_response(text) is Verdict.UNAVAILABLE


def test_parse_exception_value_is_transient():
    with pytest.raises(TransientError):
        parse_response(json.dumps({'Avail': '-1'}))


def test_parse_unknown_value_is_transient():
    with pytest.raises(TransientError):
        parse_response(json.dumps({'Avail': '9'}))


def test_auth_error_is_config_error():
    text = json.dumps(
        {
            'RequestId': 'r1',
            'Code': 'InvalidAccessKeyId.NotFound',
            'Message': 'key not found',
        }
    )
    with pytest.raises(ConfigError):
        parse_response(text)


def test_business_error_is_transient():
    text = json.dumps(
        {'RequestId': 'r1', 'Code': 'Throttling', 'Message': 'request limit'}
    )
    with pytest.raises(TransientError):
        parse_response(text)


def test_missing_avail_is_parse_error():
    with pytest.raises(ParseError):
        parse_response(json.dumps({'RequestId': 'r1'}))


def test_check_builds_correct_request(monkeypatch):
    monkeypatch.setenv('ALIYUN_ACCESS_KEY_ID', 'testid')
    monkeypatch.setenv('ALIYUN_ACCESS_KEY_SECRET', 'testsecret')
    platform = AliyunPlatform()
    seen = {}

    def fake_request(method, url, **kwargs):
        seen['method'] = method
        seen['url'] = url
        return type('R', (), {'text': json.dumps({'Avail': '1'})})()

    platform.request = fake_request
    assert platform.check('example.cn') is Verdict.AVAILABLE

    assert seen['method'] == 'GET'
    assert seen['url'].startswith(f'https://{ENDPOINT}/?')

    # URL 中的参数能还原出正确的签名
    from urllib.parse import parse_qs
    from urllib.parse import urlsplit

    query = parse_qs(urlsplit(seen['url']).query)
    assert query['Action'] == [ACTION]
    assert query['Version'] == [VERSION]
    assert query['DomainName'] == ['example.cn']
    assert query['AccessKeyId'] == ['testid']
    params = {k: v[0] for k, v in query.items()}
    signature = params.pop('Signature')
    assert signature == sign(params, 'testsecret')


def test_required_env():
    assert AliyunPlatform.required_env == (
        'ALIYUN_ACCESS_KEY_ID',
        'ALIYUN_ACCESS_KEY_SECRET',
    )
