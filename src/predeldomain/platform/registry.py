from predeldomain.platform.aliyun import AliyunPlatform
from predeldomain.platform.apm import ApmPlatform
from predeldomain.platform.base import Platform
from predeldomain.platform.fourcn import FourCnPlatform
from predeldomain.platform.guokeyun import GuokeyunPlatform
from predeldomain.platform.guokeyun_whois import GuokeyunWhoisPlatform
from predeldomain.platform.nic import NicTopPlatform
from predeldomain.platform.qcloud import QCloudPlatform
from predeldomain.platform.rdap import RdapPlatform
from predeldomain.platform.tencent_cloud import TencentCloudPlatform
from predeldomain.platform.westxyz import WestXyzPlatform
from predeldomain.platform.whois_lookup import WhoisPlatform
from predeldomain.platform.zzidc import ZzidcPlatform

"""
平台注册表：按名字发现平台
"""


def list_platforms() -> list[str]:
    """全部内置平台名，与命令行帮助文本保持一致。"""
    return list(_REGISTRY)


def get_platform(name: str, timeout: float) -> Platform:
    """按名字构造平台实例；名字未登记时给出全部可用名字。"""
    cls = _REGISTRY.get(name)
    if cls is None:
        available = ', '.join(list_platforms())
        raise ValueError(f'未识别的查询平台: {name}（可用: {available}）')
    return cls(timeout=timeout)


_REGISTRY: dict[str, type[Platform]] = {
    QCloudPlatform.name: QCloudPlatform,
    WestXyzPlatform.name: WestXyzPlatform,
    ZzidcPlatform.name: ZzidcPlatform,
    NicTopPlatform.name: NicTopPlatform,
    WhoisPlatform.name: WhoisPlatform,
    RdapPlatform.name: RdapPlatform,
    TencentCloudPlatform.name: TencentCloudPlatform,
    AliyunPlatform.name: AliyunPlatform,
    GuokeyunPlatform.name: GuokeyunPlatform,
    GuokeyunWhoisPlatform.name: GuokeyunWhoisPlatform,
    ApmPlatform.name: ApmPlatform,
    FourCnPlatform.name: FourCnPlatform,
}
