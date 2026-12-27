#!/usr/bin/env python3
"""对指定平台发起一次真实查询，打印原始响应与结论。

用法:
    python scripts/probe_platform.py <平台名> <域名> [超时秒数]

示例:
    python scripts/probe_platform.py qcloud example.cn
    python scripts/probe_platform.py rdap baidu.top 30

用于接入新站点后的真实验证，以及平台失效时的排查。
"""

import sys

from predeldomain.platform.base import PlatformError
from predeldomain.platform.base import Verdict
from predeldomain.platform.registry import get_platform
from predeldomain.platform.registry import list_platforms

MAX_BODY = 400


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(
            f'用法: {argv[0]} <平台名> <域名> [超时秒数]\n'
            f'可用平台: {", ".join(list_platforms())}',
            file=sys.stderr,
        )
        return 2

    name, domain = argv[1], argv[2]
    timeout = float(argv[3]) if len(argv) > 3 else 30.0

    try:
        platform = get_platform(name, timeout=timeout)
    except ValueError as e:
        print(f'错误: {e}', file=sys.stderr)
        return 2

    prepare = getattr(platform, 'prepare', None)
    if callable(prepare):
        prepare()

    if not platform.is_configured():
        print(
            f'错误: 平台 {name} 缺少凭据，需要环境变量: '
            f'{", ".join(platform.required_env)}',
            file=sys.stderr,
        )
        return 2

    try:
        verdict = platform.check(domain)
    except PlatformError as e:
        print(f'结论: 查询失败（{e.reason}）')
        print(f'原因: {e}')
        return 1

    label = '可注册' if verdict is Verdict.AVAILABLE else '不可注册'
    print(f'结论: {label}')
    print(f'平台: {name}')
    print(f'域名: {domain}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
