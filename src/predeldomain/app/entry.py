import json
import sys
import threading
from datetime import datetime
from os import environ

from predeldomain.platform.base import Verdict
from predeldomain.platform.registry import get_platform
from predeldomain.pool.memory import MemoryQueue
from predeldomain.pool.memory import MemoryResultStore
from predeldomain.pool.redis_pool import create_redis_client
from predeldomain.pool.redis_pool import RedisQueue
from predeldomain.pool.redis_pool import RedisResultStore
from predeldomain.provider.provider import Provider
from predeldomain.provider.provider_cn import CN
from predeldomain.provider.provider_top import TOP
from predeldomain.query.scheduler import run_query

"""
应用编排：筛选 → 入池 → 调度查询 → 回填 → 落盘
"""

_print_lock = threading.Lock()


def write_log(provider, suffix, type='text'):
    """
    处理数据
    """

    if len(provider.data) < 2:
        return

    today = datetime.now().date()
    today_str = f'{suffix}_{today}'
    file_log = f'{today_str}.log'
    file_log_prev = f'{today_str}_prev.log'
    file_log_next = f'{today_str}_next.log'
    file_log_json = f'{today_str}_json.log'

    data = provider.data_all()
    data_early = provider.data_early()
    data_today = provider.data_today()

    if type == 'text':
        if len(data_early) > 0:
            with open(file_log_prev, 'w') as f:
                f.write(f'.{suffix}\n'.join(data_early) + f'.{suffix}\n')
        if len(data_today) > 0:
            with open(file_log, 'w') as f:
                f.write(f'.{suffix}\n'.join(data_today) + f'.{suffix}\n')

        for i in range(2, len(data)):
            if i == 2:
                wmode = 'w'
                title = '明天过期'
            else:
                wmode = 'a'
                title = '明天以后过期'

            data_str = f'.{suffix}\n'.join(data[i]) + f'.{suffix}\n'
            with open(file_log_next, wmode) as f:
                f.write(f'============={title}=====================\n{data_str}')

    elif type == 'json':
        data_json = json.dumps(data, indent=4)
        with open(file_log_json, 'w') as f:
            f.write(data_json)


def write_available_results(suffix: str, results: dict[str, Verdict]):
    """
    将可注册域名写入结果文件：每行一个完整域名，按字典序排序，供外部推送脚本读取
    """
    available = sorted(
        domain for domain, verdict in results.items() if verdict is Verdict.AVAILABLE
    )

    today = datetime.now().date()
    file_results = f'{suffix}_{today}_available.log'
    with open(file_results, 'w', encoding='utf-8') as f:
        for domain in available:
            f.write(f'{domain}\n')


def parse_platform_names(whois_value: str) -> list[str]:
    """解析逗号分隔的平台名。"""
    return [name.strip() for name in whois_value.split(',') if name.strip()]


def parse_cdn_prefixes(cdn_value: str) -> list[str]:
    """解析逗号分隔的 CDN 前缀。"""
    return [prefix.strip() for prefix in cdn_value.split(',') if prefix.strip()]


def resolve_platforms(names: list[str], sample_domain: str, timeout: float):
    """构造平台实例并做可用性筛选；未登记的名字直接退出。"""
    platforms = []
    skipped = []
    for name in names:
        try:
            platform = get_platform(name, timeout=timeout)
        except ValueError as e:
            print(f'错误: {e}', file=sys.stderr)
            sys.exit(1)

        if not platform.supports(sample_domain):
            suffix = sample_domain.rsplit('.', 1)[-1]
            skipped.append((name, f'不支持后缀 .{suffix}'))
            continue
        if not platform.is_configured():
            envs = ', '.join(platform.required_env)
            skipped.append((name, f'缺少凭据（需要环境变量 {envs}）'))
            continue
        platforms.append(platform)
    return platforms, skipped


def make_pools(args, suffix: str):
    """按配置创建待查池与结果池；指定外部缓存时连接失败即退出。"""
    url = args.redis or environ.get('REDIS_URL', '')
    date = datetime.now().strftime('%Y-%m-%d')
    if url:
        client = create_redis_client(url)
        queue = RedisQueue(client, f'{suffix}:{date}')
        store = RedisResultStore(client, ttl=args.cache_ttl)
    else:
        queue = MemoryQueue()
        store = MemoryResultStore(ttl=args.cache_ttl)
    return queue, store


def entry(args):
    """
    主函数
    """

    functions = {'top': TOP, 'cn': CN}

    if args.suffix not in functions:
        raise Exception(f'Unsupported suffix: {args.suffix}')

    suffix = args.suffix
    names = parse_platform_names(args.whois)

    # 解析平台并做可用性筛选（在下载列表之前，配置错误尽早失败）
    platforms = []
    if names:
        platforms, skipped = resolve_platforms(names, f'example.{suffix}', args.timeout)
        for name, reason in skipped:
            print(f'跳过平台 {name}: {reason}', file=sys.stderr)
        if not platforms:
            print('错误: 没有可用的查询平台', file=sys.stderr)
            sys.exit(1)
        queue, store = make_pools(args, suffix)

    # 下载并筛选预删除域名列表（--timeout 作用于列表下载；直连失败后依次尝试 --cdn）
    cdns = parse_cdn_prefixes(args.cdn or environ.get('CDN', ''))
    provider: Provider = functions.get(suffix)(
        length=args.length,
        mode=args.mode,
        output=args.output,
        timeout=args.timeout,
        cdns=cdns,
    )
    provider.entry()

    if names:
        candidates = provider.data_today()
        domains = [f'{domain}.{suffix}' for domain in candidates]

        def on_result(domain, verdict, platform_name):
            if not provider.output:
                return
            value = verdict is Verdict.AVAILABLE
            with _print_lock:
                print(f'{domain} is available: {value} (via {platform_name})')

        outcome = run_query(
            platforms,
            domains,
            queue,
            store,
            delay=args.delay,
            on_result=on_result,
            use_cache=not args.no_cache,
        )

        # 回填今日列表：只保留可注册的域名
        available = {
            domain
            for domain, verdict in outcome.results.items()
            if verdict is Verdict.AVAILABLE
        }
        provider.data[1] = sorted(
            domain for domain in candidates if f'{domain}.{suffix}' in available
        )

        stats = outcome.stats
        if stats.failed > 0:
            print(
                f'查询失败的域名（已排除）: {", ".join(outcome.failed)}',
                file=sys.stderr,
            )
        print(
            f'统计: 已查询 {stats.queried}，可注册 {stats.available}，'
            f'不可注册 {stats.unavailable}，查询失败 {stats.failed}，'
            f'缓存命中 {stats.cache_hits}',
            file=sys.stderr,
        )

        # 导出可注册结果文件，供外部推送脚本读取
        write_available_results(suffix, outcome.results)

    write_log(provider, suffix, args.type)
