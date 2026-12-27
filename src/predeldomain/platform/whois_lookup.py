import whois

from predeldomain.platform.base import ConfigError
from predeldomain.platform.base import Platform
from predeldomain.platform.base import RateLimitedError
from predeldomain.platform.base import TransientError
from predeldomain.platform.base import Verdict

"""
whois 标准协议平台

依赖 python-whois 库，而该库通过子进程调用系统 whois 命令工作。
注册局 whois 服务器普遍限制查询频率（如 CNNIC 返回「Queried interval is
too short」），库对此抛 WhoisQuotaExceeded。
"""

INSTALL_HINT = (
    '运行环境缺少系统 whois 命令，请先安装（如 apt install whois / apk add whois）'
)


class WhoisPlatform(Platform):
    name = 'whois'

    def __init__(self, timeout: float = 15.0):
        self.timeout = timeout

    def check(self, domain: str) -> Verdict:
        try:
            # whois 库的 timeout 参数严格要求 float（CLI 传入的是 int）
            result = whois.query(domain, force=True, timeout=float(self.timeout))
        except FileNotFoundError as e:
            raise ConfigError(INSTALL_HINT) from e
        except whois.WhoisQuotaExceeded as e:
            # 注册局限流：按「被限流」处理以触发退避，避免持续撞限流
            raise RateLimitedError(f'whois 服务限流: {e}') from e
        except Exception as e:
            # 库在超时与查询失败时抛出的异常类型不稳定，统一回池重试
            raise TransientError(f'whois 查询失败: {e}') from e
        return Verdict.AVAILABLE if result is None else Verdict.UNAVAILABLE
