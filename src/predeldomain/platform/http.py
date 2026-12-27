import requests

from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import Platform
from predeldomain.platform.base import RateLimitedError
from predeldomain.platform.base import TransientError

"""
HTTP 平台公共部分：Session、超时、公共请求头与状态码到失败分类的映射
"""

DEFAULT_TIMEOUT = 15.0

BROWSER_HEADERS = {
    'Accept': 'application/json, text/javascript, */*; q=0.01',
    'Accept-Language': 'en-US,en;q=0.9',
    'User-Agent': (
        'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 '
        '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
    ),
    'X-Requested-With': 'XMLHttpRequest',
}


class HttpPlatform(Platform):
    """基于 HTTP 的平台基类：每实例一个 Session，统一超时与错误分类。

    平台实例只在单个 worker 线程中使用，Session 无需加锁。
    """

    def __init__(self, timeout: float = DEFAULT_TIMEOUT):
        self.timeout = timeout
        self._session: requests.Session | None = None

    @property
    def session(self) -> requests.Session:
        if self._session is None:
            self._session = requests.Session()
            self._session.headers.update(BROWSER_HEADERS)
        return self._session

    def request(self, method: str, url: str, **kwargs) -> requests.Response:
        """发起请求；网络异常与 429/401/403/5xx 归为对应失败分类。"""
        kwargs.setdefault('timeout', self.timeout)
        try:
            response = self.session.request(method, url, **kwargs)
        except requests.Timeout as e:
            raise TransientError(f'请求超时: {url}') from e
        except requests.RequestException as e:
            raise TransientError(f'连接失败: {e}') from e

        if response.status_code == 429:
            raise RateLimitedError(f'HTTP 429: {url}')
        if response.status_code in (401, 403):
            raise ConfigError(f'HTTP {response.status_code}: {url}')
        if response.status_code >= 500:
            raise TransientError(f'HTTP {response.status_code}: {url}')
        return response
