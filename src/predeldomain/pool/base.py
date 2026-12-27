from abc import ABC
from abc import abstractmethod
from dataclasses import dataclass
from enum import Enum

from predeldomain.platform.base import Verdict

"""
缓存池契约：待查队列与结果存储
"""

#: 运行级键的过期时间（秒）
QUEUE_TTL = 24 * 3600


class ClaimState(Enum):
    """领取结果：领到域名 / 暂无可领但有在途 / 无可领且无在途。"""

    CLAIMED = 'claimed'
    BLOCKED = 'blocked'
    DONE = 'done'


@dataclass
class StoredResult:
    """结果池中的一条结论。"""

    verdict: Verdict
    platform: str
    checked_at: float


class DomainQueue(ABC):
    """待查队列。

    实现必须保证：领取是不可分割的操作（同一域名同一时刻至多一个平台持有）；
    失败回池的域名不会被已在它上面失败过的平台再次领取。
    """

    @abstractmethod
    def reset(self, domains: list[str]) -> None:
        """用本次候选域名重建待查池，清除上一次运行遗留的领取与失败记录。"""

    @abstractmethod
    def claim(self, platform_name: str) -> tuple[ClaimState, str | None]:
        """领取一个该平台尚未尝试过的域名。"""

    @abstractmethod
    def complete(self, domain: str, verdict: Verdict, platform_name: str) -> None:
        """查询成功：写入结果池并从待查与在途移除。"""

    @abstractmethod
    def release(self, domain: str, platform_name: str) -> None:
        """查询失败：记下已失败的平台，域名回到待查池。"""

    @abstractmethod
    def pending(self) -> list[str]:
        """待查池中剩余的域名（含在途）。"""

    @abstractmethod
    def wait_for_change(self, timeout: float) -> None:
        """等待池状态变化，至多 timeout 秒。"""


class ResultStore(ABC):
    """结果存储：以域名为键保存结论，带有效期。"""

    @abstractmethod
    def get(self, domain: str) -> StoredResult | None:
        """仍在有效期内的结论；不存在或已过期返回 None。"""

    @abstractmethod
    def store(self, domain: str, verdict: Verdict, platform_name: str) -> None:
        """写入结论（有效期在构造时给定）。"""
