import socket

import pytest
import requests

import predeldomain.provider.provider as provider_module
from predeldomain.provider.provider import _rotate
from predeldomain.provider.provider import DownloadError
from predeldomain.provider.provider import MAX_RETRIES
from predeldomain.provider.provider import Provider
from predeldomain.provider.provider import resolve_addresses
from predeldomain.provider.provider import RETRY_INTERVAL
from predeldomain.provider.provider_cn import CN
from predeldomain.provider.provider_top import TOP

"""
列表下载测试：假的 requests.get 与假的域名解析，不联网。
"""

URL = 'https://lists.example.com/del/today.txt'
HOST = 'lists.example.com'
ADDRESSES = ['10.0.0.1', '10.0.0.2', '10.0.0.3']
OTHER_HOST = 'cdn.example.com'
OTHER_ADDRESSES = ['10.1.0.1', '10.1.0.2']
MIRROR = 'mirror.example.com'
MIRROR_ADDRESSES = ['10.9.0.1', '10.9.0.2']

_REAL_GETADDRINFO = socket.getaddrinfo


class FakeResponse:
    def __init__(self, status_code=200, text='', content=b''):
        self.status_code = status_code
        self.text = text
        self.content = content


def _infos(addresses):
    return [
        (socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 443))
        for address in addresses
    ]


def _reset_error():
    """与真实情况相同的异常链：外层是 requests 的错误，里层是连接被重置。"""
    inner = ConnectionResetError(104, 'Connection reset by peer')
    try:
        raise inner
    except ConnectionResetError:
        try:
            raise requests.exceptions.ConnectionError('Connection aborted.')
        except requests.exceptions.ConnectionError as outer:
            return outer


def _firsts(calls, host=HOST):
    return [call['first'][host] for call in calls]


@pytest.fixture
def no_sleep(monkeypatch):
    """重试之间的退避不真正等待，返回每次请求的等待秒数。"""
    waits = []
    monkeypatch.setattr(provider_module.time, 'sleep', waits.append)
    return waits


@pytest.fixture
def fake_dns(monkeypatch):
    """三个已登记的主机各自解析到固定地址，其它主机走真实解析。"""

    def getaddrinfo(name, *args, **kwargs):
        host = str(name).lower()
        if host == HOST:
            return _infos(ADDRESSES)
        if host == OTHER_HOST:
            return _infos(OTHER_ADDRESSES)
        if host == MIRROR:
            return _infos(MIRROR_ADDRESSES)
        return _REAL_GETADDRINFO(name, *args, **kwargs)

    monkeypatch.setattr(socket, 'getaddrinfo', getaddrinfo)
    return getaddrinfo


@pytest.fixture
def fake_get(monkeypatch):
    """按顺序返回 outcomes，最后一项重复使用。

    每次调用都记下请求地址、超时，以及此刻各已登记主机解析到的首地址——
    即轮转生效后调用方实际看到的顺序。
    """
    state = {'outcomes': [], 'calls': []}

    def get(url, timeout=None, **kwargs):
        first = {}
        for host in (HOST, OTHER_HOST, MIRROR):
            try:
                infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            except socket.gaierror:
                continue
            first[host] = infos[0][4][0]
            if host == HOST:
                first['order'] = [info[4][0] for info in infos]
        state['calls'].append({'url': url, 'timeout': timeout, 'first': first})
        outcomes = state['outcomes']
        outcome = outcomes[min(len(state['calls']), len(outcomes)) - 1]
        if isinstance(outcome, BaseException):
            raise outcome
        if isinstance(outcome, int):
            return FakeResponse(outcome, text='ok', content=b'ok')
        return outcome

    monkeypatch.setattr(requests, 'get', get)
    return state


def test_download_returns_first_success(fake_get, fake_dns, no_sleep):
    fake_get['outcomes'] = [200]

    response = Provider().download(URL)

    assert response.status_code == 200
    assert len(fake_get['calls']) == 1
    assert fake_get['calls'][0]['url'] == URL
    assert fake_get['calls'][0]['timeout'] == 15
    assert _firsts(fake_get['calls']) == [ADDRESSES[0]]
    assert no_sleep == []


def test_timeout_comes_from_option(fake_get, fake_dns, no_sleep):
    fake_get['outcomes'] = [200]

    Provider(timeout=7).download(URL)

    assert fake_get['calls'][0]['timeout'] == 7


def test_retry_moves_to_next_address(fake_get, fake_dns, no_sleep):
    """前两个节点连接被重置，第三个成功：每次重试换下一个节点，退避递增。"""
    fake_get['outcomes'] = [_reset_error(), _reset_error(), 200]

    response = Provider().download(URL)

    assert response.status_code == 200
    assert _firsts(fake_get['calls']) == ADDRESSES
    assert fake_get['calls'][1]['first']['order'] == [
        '10.0.0.2',
        '10.0.0.3',
        '10.0.0.1',
    ]
    assert no_sleep == [RETRY_INTERVAL, RETRY_INTERVAL]


def test_other_hosts_are_not_rotated(fake_get, fake_dns, no_sleep):
    """轮转只作用于正在下载的主机，其它主机的解析顺序不变。"""
    fake_get['outcomes'] = [_reset_error(), 200]

    Provider().download(URL)

    assert _firsts(fake_get['calls'], OTHER_HOST) == [OTHER_ADDRESSES[0]] * 2
    assert _firsts(fake_get['calls']) == ADDRESSES[:2]


@pytest.mark.parametrize('count', [0, 1, 3, 9])
def test_attempts_are_fixed_regardless_of_addresses(
    fake_get, fake_dns, no_sleep, monkeypatch, count
):
    """无论解析到几个地址，失败后都间隔 10 秒重试，最多重试 5 次。"""
    monkeypatch.setattr(
        provider_module,
        'resolve_addresses',
        lambda host, port: ['10.0.0.1'] * count,
    )
    fake_get['outcomes'] = [_reset_error()]

    with pytest.raises(
        DownloadError, match=f'after {MAX_RETRIES + 1} attempts from 1 source'
    ):
        Provider().download(URL)

    assert len(fake_get['calls']) == MAX_RETRIES + 1
    assert no_sleep == [RETRY_INTERVAL] * MAX_RETRIES


def test_non_200_is_retried(fake_get, fake_dns, no_sleep):
    fake_get['outcomes'] = [403, 503, 200]

    response = Provider().download(URL)

    assert response.status_code == 200
    assert _firsts(fake_get['calls']) == ADDRESSES


def test_gives_up_with_last_status(fake_get, fake_dns, no_sleep):
    fake_get['outcomes'] = [404]

    with pytest.raises(
        DownloadError,
        match=(
            f'after {MAX_RETRIES + 1} attempts from 1 source\\(s\\), '
            'last error: status code: 404'
        ),
    ):
        Provider().download(URL)


def test_interrupted_download_is_retried(fake_get, fake_dns, no_sleep):
    """下到一半连接被断开同样算失败，换节点重试。"""
    fake_get['outcomes'] = [
        requests.exceptions.ChunkedEncodingError('Connection broken'),
        200,
    ]

    response = Provider().download(URL)

    assert response.status_code == 200
    assert len(fake_get['calls']) == 2


def test_gives_up_with_innermost_error(fake_get, fake_dns, no_sleep):
    """最终错误带上最里层的原因与地址，不再只有 urllib3 的外层说明。"""
    fake_get['outcomes'] = [_reset_error()]

    with pytest.raises(DownloadError, match='Connection reset by peer') as info:
        Provider().download(URL)

    assert URL in str(info.value)


def test_getaddrinfo_is_restored(fake_get, fake_dns, no_sleep):
    """无论成功还是失败，下载结束后解析函数都恢复原样。"""
    fake_get['outcomes'] = [_reset_error(), 200]
    Provider().download(URL)
    assert socket.getaddrinfo is fake_dns

    fake_get['outcomes'] = [_reset_error()]
    with pytest.raises(DownloadError):
        Provider().download(URL)
    assert socket.getaddrinfo is fake_dns


def test_dns_failure_still_retries(fake_get, no_sleep, monkeypatch):
    """域名解析失败时也按最少次数尝试，不提前崩溃。"""

    def failing(name, *args, **kwargs):
        raise socket.gaierror(-2, 'Name or service not known')

    monkeypatch.setattr(socket, 'getaddrinfo', failing)
    fake_get['outcomes'] = [
        requests.exceptions.ConnectionError('Name or service not known')
    ]

    with pytest.raises(DownloadError, match=f'after {MAX_RETRIES + 1} attempts'):
        Provider().download(URL)

    assert len(fake_get['calls']) == MAX_RETRIES + 1
    assert socket.getaddrinfo is failing


def test_retry_progress_goes_to_stderr(fake_get, fake_dns, no_sleep, capsys):
    """每次失败在标准错误提示进度，不污染标准输出。"""
    fake_get['outcomes'] = [_reset_error(), 200]

    Provider().download(URL)

    captured = capsys.readouterr()
    assert captured.out == ''
    assert f'下载 {URL} 失败' in captured.err
    assert f'{RETRY_INTERVAL} 秒后进行第 2 次尝试' in captured.err
    assert 'Connection reset by peer' in captured.err


def test_proxy_prefix_targets_the_proxy_server(
    fake_get, fake_dns, no_sleep, monkeypatch
):
    """设置 PROXY 后请求的是代理地址，换节点也针对代理服务器。"""
    monkeypatch.setenv('PROXY', 'https://mirror.example.com/')
    fake_get['outcomes'] = [_reset_error(), 200]

    response = Provider().download(URL)

    assert response.status_code == 200
    assert fake_get['calls'][0]['url'] == f'https://mirror.example.com/{URL}'
    assert _firsts(fake_get['calls'], MIRROR) == MIRROR_ADDRESSES
    assert _firsts(fake_get['calls']) == [ADDRESSES[0]] * 2


def test_cdn_is_used_after_direct_fails(fake_get, fake_dns, no_sleep, capsys):
    """直连的尝试全部失败后，改经 --cdn 指定的 CDN 下载。"""
    cdn = f'https://{MIRROR}/'
    provider = Provider(cdns=[cdn])
    fake_get['outcomes'] = [_reset_error()] * (MAX_RETRIES + 1) + [200]

    response = provider.download(URL)

    assert response.status_code == 200
    assert [call['url'] for call in fake_get['calls']] == [URL] * (MAX_RETRIES + 1) + [
        cdn + URL
    ]
    assert _firsts(fake_get['calls'][: MAX_RETRIES + 1]) == ADDRESSES * 2
    assert _firsts(fake_get['calls'][MAX_RETRIES + 1 :], MIRROR) == [
        MIRROR_ADDRESSES[0]
    ]
    captured = capsys.readouterr()
    assert captured.out == ''
    assert f'CDN {cdn} 下载 {URL} 失败' not in captured.err
    assert f'直连下载 {URL} 失败' in captured.err


def test_cdn_sources_are_tried_in_order(fake_get, fake_dns, no_sleep):
    """多个 CDN 按顺序尝试，前面的全部失败才轮到后面的。"""
    cdn_a = f'https://{OTHER_HOST}/'
    cdn_b = f'https://{MIRROR}/'
    provider = Provider(cdns=[cdn_a, cdn_b])
    fake_get['outcomes'] = [_reset_error()] * (MAX_RETRIES + 1) * 2 + [200]

    response = provider.download(URL)

    assert response.status_code == 200
    assert [call['url'] for call in fake_get['calls']] == (
        [URL] * (MAX_RETRIES + 1) + [cdn_a + URL] * (MAX_RETRIES + 1) + [cdn_b + URL]
    )


def test_proxy_disables_cdn(fake_get, fake_dns, no_sleep, monkeypatch):
    """设置了 PROXY 时所有请求都走代理，--cdn 不生效。"""
    monkeypatch.setenv('PROXY', f'https://{MIRROR}/')
    provider = Provider(cdns=[f'https://{OTHER_HOST}/'])
    fake_get['outcomes'] = [_reset_error(), 200]

    response = provider.download(URL)

    assert response.status_code == 200
    assert [call['url'] for call in fake_get['calls']] == [
        f'https://{MIRROR}/{URL}'
    ] * 2


def test_rotate_keeps_grouping_and_order():
    infos = _infos(['10.0.0.1', '10.0.0.2', '10.0.0.1', '10.0.0.3'])

    def order(rotated):
        return [info[4][0] for info in rotated]

    assert order(_rotate(infos, 0)) == ['10.0.0.1', '10.0.0.1', '10.0.0.2', '10.0.0.3']
    assert order(_rotate(infos, 1)) == ['10.0.0.2', '10.0.0.3', '10.0.0.1', '10.0.0.1']
    assert order(_rotate(infos, 2)) == ['10.0.0.3', '10.0.0.1', '10.0.0.1', '10.0.0.2']
    # 地址用完后回到开头
    assert order(_rotate(infos, 3)) == order(_rotate(infos, 0))
    assert order(_rotate(infos, 4)) == order(_rotate(infos, 1))


def test_rotate_single_address_is_untouched():
    infos = _infos(['10.0.0.1'])

    assert _rotate(infos, 1) is infos


def test_resolve_addresses_deduplicates_in_order(fake_dns, monkeypatch):
    assert resolve_addresses(HOST, 443) == ADDRESSES
    assert resolve_addresses(OTHER_HOST, 443) == OTHER_ADDRESSES

    def failing(name, *args, **kwargs):
        raise socket.gaierror(-2, 'Name or service not known')

    monkeypatch.setattr(socket, 'getaddrinfo', failing)
    assert resolve_addresses(HOST, 443) == []


def test_cn_download_txt_returns_text(monkeypatch):
    received = []
    monkeypatch.setattr(
        Provider,
        'download',
        lambda self, url: received.append(url) or FakeResponse(text='[abc.cn]\n'),
    )

    assert CN().download_txt(URL) == '[abc.cn]\n'
    assert received == [URL]


def test_top_download_csv_returns_bytes(monkeypatch):
    received = []
    monkeypatch.setattr(
        Provider,
        'download',
        lambda self, url: (
            received.append(url) or FakeResponse(content=b'domain,date\n')
        ),
    )

    assert TOP().download_csv() == b'domain,date\n'
    assert received == [TOP.file_url]
