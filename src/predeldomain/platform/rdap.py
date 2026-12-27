import json
import os
import sys

import requests

from predeldomain.platform.base import ParseError
from predeldomain.platform.base import Verdict
from predeldomain.platform.http import DEFAULT_TIMEOUT
from predeldomain.platform.http import HttpPlatform

"""
RDAP 标准协议平台

后缀 → RDAP 服务的映射来自 IANA 引导文件，按「下载 → 本地缓存 → 内置」三级回退。
"""

IANA_RDAP_URL = 'https://data.iana.org/rdap/dns.json'

#: 引导文件不可用时的最低限度映射
FALLBACK_SUFFIXES = {'.top': 'https://rdap.zdnsgtld.com/top/'}


def cache_path() -> str:
    base = os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')
    return os.path.join(base, 'predeldomain', 'rdap-dns.json')


def parse_bootstrap(text: str) -> dict[str, str]:
    """解析引导文件：services 为 [[后缀...], [服务地址...]] 的列表。"""
    data = json.loads(text)
    mapping: dict[str, str] = {}
    for tlds, urls in data.get('services', []):
        if not tlds or not urls:
            continue
        for tld in tlds:
            mapping[f'.{tld}'] = urls[0]
    return mapping


def parse_status(status_code: int) -> Verdict:
    """「HTTP 状态 → 结论」：200 已注册，404 可注册，其余无法识别。"""
    if status_code == 200:
        return Verdict.UNAVAILABLE
    if status_code == 404:
        return Verdict.AVAILABLE
    raise ParseError(f'RDAP HTTP {status_code}')


class RdapPlatform(HttpPlatform):
    name = 'rdap'

    def __init__(self, timeout: float = DEFAULT_TIMEOUT):
        super().__init__(timeout)
        self._suffix_map: dict[str, str] | None = None

    def prepare(self) -> None:
        """启动阶段加载映射。三级回退均告警到标准错误。"""
        if self._suffix_map is not None:
            return

        # 1) 下载引导文件
        try:
            response = requests.get(IANA_RDAP_URL, timeout=self.timeout)
            if response.status_code == 200:
                mapping = parse_bootstrap(response.text)
                self._suffix_map = mapping
                try:
                    path = cache_path()
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, 'w', encoding='utf-8') as f:
                        f.write(json.dumps(mapping))
                except OSError:
                    pass  # 缓存写入失败不影响本次运行
                return
            print(
                f'警告: RDAP 引导文件下载失败 HTTP {response.status_code}',
                file=sys.stderr,
            )
        except requests.RequestException as e:
            print(f'警告: RDAP 引导文件下载失败: {e}', file=sys.stderr)

        # 2) 本地缓存
        try:
            with open(cache_path(), encoding='utf-8') as f:
                self._suffix_map = json.loads(f.read())
            print('警告: RDAP 使用本地缓存的引导数据', file=sys.stderr)
            return
        except (OSError, ValueError):
            pass

        # 3) 内置最低限度映射
        self._suffix_map = dict(FALLBACK_SUFFIXES)
        print('警告: RDAP 使用内置的最低限度后缀映射（仅 .top）', file=sys.stderr)

    def supports(self, domain: str) -> bool:
        if self._suffix_map is None:
            self.prepare()
        parts = domain.rsplit('.', 1)
        return len(parts) == 2 and f'.{parts[1]}' in self._suffix_map

    def check(self, domain: str) -> Verdict:
        if self._suffix_map is None:
            self.prepare()
        parts = domain.rsplit('.', 1)
        endpoint = self._suffix_map[f'.{parts[1]}']
        response = self.request('GET', f'{endpoint}domain/{domain}')
        return parse_status(response.status_code)
