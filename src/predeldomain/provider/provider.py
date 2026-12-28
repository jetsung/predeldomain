import contextlib
import os
import re
import socket
import sys
import time
from datetime import datetime
from urllib.parse import urlsplit

import requests

from predeldomain.utils.enum import Mode

"""
Provider 提供者：负责预删除域名列表的下载、筛选与分类。
可用性查询交给查询调度器（见 predeldomain.query）。
"""

# 下载列表的超时（秒），与 --timeout 的默认值一致
DEFAULT_TIMEOUT = 15
# 下载失败后的重试：间隔 10 秒，最多重试 5 次（不含首次尝试）
RETRY_INTERVAL = 10
MAX_RETRIES = 5


class DownloadError(Exception):
    """列表下载在全部尝试后仍失败。"""


def resolve_addresses(host: str, port: int) -> list[str]:
    """解析主机名，返回按出现顺序去重的 IP 地址；解析失败时返回空列表。"""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        return []
    addresses = []
    for info in infos:
        address = info[4][0]
        if address not in addresses:
            addresses.append(address)
    return addresses


def _rotate(infos: list, offset: int) -> list:
    """把解析结果按地址分组后轮转，使第 offset 个地址排在最前。"""
    groups: dict[str, list] = {}
    for info in infos:
        groups.setdefault(info[4][0], []).append(info)
    keys = list(groups)
    if len(keys) < 2:
        return infos
    shift = offset % len(keys)
    return [info for key in keys[shift:] + keys[:shift] for info in groups[key]]


@contextlib.contextmanager
def prefer_address(host: str, offset: int):
    """在此期间让 host 的解析结果从第 offset 个地址开始，其它主机不受影响。

    来源站点某个节点不接受请求时，连接往往在请求发出后才被重置，requests
    不会因此改试下一个地址，所以由下载逻辑在重试时轮转解析顺序来换节点。
    """
    original = socket.getaddrinfo

    def getaddrinfo(name, *args, **kwargs):
        infos = original(name, *args, **kwargs)
        if name is not None and str(name).lower() == host and offset > 0:
            return _rotate(infos, offset)
        return infos

    socket.getaddrinfo = getaddrinfo
    try:
        yield
    finally:
        socket.getaddrinfo = original


def _brief(error: BaseException) -> str:
    """取异常链最里层的说明，省去 requests 与 urllib3 外层的重试信息。"""
    current = error
    while True:
        inner = current.__cause__ or current.__context__
        if inner is None:
            break
        current = inner
    return f'{type(error).__name__}: {current}'


class Provider:
    data = []
    proxy_url = ''

    def __init__(
        self,
        length=3,
        mode=Mode.ALPHABETIC.value,  # noqa: F821
        output=False,
        timeout=DEFAULT_TIMEOUT,
        cdns=(),
    ):
        self.length = length
        self.mode = mode
        self.output = output
        self.timeout = timeout
        self.cdns = list(cdns)

        self.proxy_url = os.environ.get('PROXY', '')

    def _sources(self, url: str) -> list[tuple[str, str]]:
        """下载来源：先直连；设置了 PROXY 时只走代理，否则依次加上各 CDN。"""
        if self.proxy_url:
            return [('代理', self.proxy_url + url)]
        sources = [('直连', url)]
        sources.extend((f'CDN {cdn}', cdn + url) for cdn in self.cdns)
        return sources

    def download(self, url: str) -> requests.Response:
        """下载列表文件，返回状态码为 200 的响应。

        先直连；配置了 --cdn 时，直连的尝试全部失败后再依次经各 CDN 下载。
        连接失败、超时、中途断开或状态码不是 200 都算失败：间隔 10 秒重试，
        最多重试 5 次，每次重试换用解析到的下一个地址。所有来源都失败时
        抛出 DownloadError。
        """
        sources = self._sources(url)
        total = (MAX_RETRIES + 1) * len(sources)
        tried = 0
        last_error = ''
        for label, target in sources:
            parts = urlsplit(target)
            host = parts.hostname or ''
            for attempt in range(MAX_RETRIES + 1):
                if tried:
                    time.sleep(RETRY_INTERVAL)
                try:
                    with prefer_address(host, attempt):
                        response = requests.get(target, timeout=self.timeout)
                    if response.status_code == 200:
                        return response
                    last_error = f'status code: {response.status_code}'
                except requests.RequestException as e:
                    last_error = _brief(e)
                tried += 1
                if tried < total:
                    print(
                        f'{label}下载 {url} 失败（{last_error}），'
                        f'{RETRY_INTERVAL} 秒后进行第 {tried + 1} 次尝试',
                        file=sys.stderr,
                    )
                else:
                    print(
                        f'{label}下载 {url} 失败（{last_error}），已尝试 {tried} 次',
                        file=sys.stderr,
                    )
        raise DownloadError(
            f'Failed to download {url} after {tried} attempts '
            f'from {len(sources)} source(s), last error: {last_error}'
        )

    def entry(self):  # noqa: B027
        """
        主函数
        """
        pass

    def data_all(self):
        """
        获取所有数据
        """
        return self.data

    def data_early(self):
        """
        获取昨日数据
        """
        return self.data[0] if len(self.data) > 0 else []

    def data_today(self):
        """
        获取今日数据
        """
        return self.data[1] if len(self.data) > 1 else []

    def data_tomorrow(self):
        """
        获取明日数据
        """
        return self.data[2] if len(self.data) > 2 else []

    def data_future(self):
        """
        获取未来数据
        """
        return self.data[3:] if len(self.data) > 3 else []

    def match_mode(self, data):
        """
        匹配模式
        """
        if self.mode == Mode.ALPHANUMERIC.value and not re.match(
            r'^[a-zA-Z0-9]+$', data
        ):
            return False
        if self.mode == Mode.NUMERIC.value and not re.match(r'^[0-9]+$', data):
            return False
        if self.mode == Mode.ALPHABETIC.value and not re.match(r'^[a-zA-Z]+$', data):
            return False
        return True

    def remove_file(self, file_name: str):
        """
        删除文件
        """
        if os.path.isfile(file_name):
            os.remove(file_name)

    def should_download_file(self, file_name: str):
        """
        检查是否需要下载文件
        """
        if not os.path.isfile(file_name):
            return True
        file_time = datetime.fromtimestamp(os.path.getmtime(file_name))
        return file_time.date() != datetime.now().date()
