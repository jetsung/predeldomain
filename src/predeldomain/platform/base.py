import os
from abc import ABC
from abc import abstractmethod
from enum import Enum

"""
平台契约：结论三态、失败分类与平台抽象基类
"""


class Verdict(Enum):
    """查询结论。查询失败不用此枚举表达，而是抛出 PlatformError。"""

    AVAILABLE = 'available'
    UNAVAILABLE = 'unavailable'


class PlatformError(Exception):
    """查询失败。reason 为四类失败原因之一（规格：availability-platform）。"""

    reason = '查询失败'


class TransientError(PlatformError):
    """瞬时错误：超时、连接失败、HTTP 5xx、业务侧查询失败。"""

    reason = '瞬时错误'


class RateLimitedError(PlatformError):
    """被限流：请求过于频繁（HTTP 429、限流文案等）。"""

    reason = '被限流'


class ConfigError(PlatformError):
    """凭据或配置错误：密钥被拒、凭据缺失、依赖的外部命令不存在。"""

    reason = '凭据或配置错误'


class ParseError(PlatformError):
    """响应无法解析：拿到了响应但不含任何已知的注册状态标志。"""

    reason = '响应无法解析'


class Platform(ABC):
    """查询平台统一契约。

    子类声明平台名、支持的后缀、凭据环境变量与最小请求间隔，
    并实现 check()；check 只返回确定的结论，失败抛 PlatformError 子类。
    """

    #: 平台名（registry 与命令行 -w 使用的名字）
    name: str = ''
    #: 支持的后缀集合（形如 ('.top',)）；None 表示不限后缀。
    #: 无法用静态集合表达时（如 rdap），覆写 supports()。
    supported_suffixes: tuple[str, ...] | None = None
    #: 凭据所需的环境变量名；为空表示无需凭据
    required_env: tuple[str, ...] = ()
    #: 相邻两次请求的最小间隔（秒）；0 表示只遵守用户设定的 --delay
    min_interval: float = 0.0

    def supports(self, domain: str) -> bool:
        """该平台是否能查询此域名。"""
        if self.supported_suffixes is None:
            return True
        parts = domain.rsplit('.', 1)
        if len(parts) != 2 or not parts[0]:
            return False
        return f'.{parts[1]}' in self.supported_suffixes

    def is_configured(self) -> bool:
        """凭据是否齐全。无凭据要求的平台恒为 True。"""
        return all(os.environ.get(env) for env in self.required_env)

    @abstractmethod
    def check(self, domain: str) -> Verdict:
        """查询单个域名的注册状态。

        返回 AVAILABLE / UNAVAILABLE；查询本身失败时抛出
        TransientError / RateLimitedError / ConfigError / ParseError。
        """
