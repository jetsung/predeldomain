import argparse
import importlib.metadata
import sys

from predeldomain.app.entry import entry
from predeldomain.platform.registry import list_platforms

PLATFORM_NAMES = ', '.join(list_platforms())


def get_version() -> str:
    try:
        return importlib.metadata.version('predeldomain')
    except importlib.metadata.PackageNotFoundError:
        return 'unknown'


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description='The domain to be pre-deleted.')

    parser.add_argument(
        '-d',
        '--delay',
        type=int,
        default=3,
        metavar='[1-30]',
        choices=range(1, 30),
        help='Per-platform request interval in seconds: 1s to 30s',
    )
    parser.add_argument(
        '-l',
        '--length',
        type=int,
        default=3,
        metavar='[1-10]',
        choices=range(1, 11),
        help='Length: 1 to 10',
    )
    parser.add_argument(
        '-m',
        '--mode',
        type=int,
        choices=[1, 2, 3],
        default=1,
        help='Mode: 1. Alphanumeric, 2. Numeric, 3. Alphabetic',
    )
    parser.add_argument(
        '-o',
        '--output',
        action='store_true',
        help='Output: print data to stdout',
    )
    parser.add_argument(
        '-s',
        '--suffix',
        type=str,
        choices=['cn', 'top'],
        default='cn',
        help="Suffix: 'cn' or 'top'",
    )
    parser.add_argument(
        '-t',
        '--type',
        type=str,
        choices=['text', 'json'],
        default='text',
        help="Save type: 'text' or 'json'",
    )
    parser.add_argument(
        '-w',
        '--whois',
        '--platform',
        dest='whois',
        type=str,
        default='',
        help=f'Query platforms, comma-separated: {PLATFORM_NAMES}. Empty: no query',
    )
    parser.add_argument(
        '-r',
        '--redis',
        type=str,
        default='',
        help='Redis/Valkey URL for the query pools (or env REDIS_URL)',
    )
    parser.add_argument(
        '-c',
        '--cache-ttl',
        type=int,
        default=3600,
        metavar='SECONDS',
        help='Result cache TTL in seconds (default 3600)',
    )
    parser.add_argument(
        '-n',
        '--no-cache',
        action='store_true',
        help='Disable result cache reuse',
    )
    parser.add_argument(
        '-T',
        '--timeout',
        type=int,
        default=15,
        metavar='SECONDS',
        help='Per-request timeout in seconds (default 15)',
    )
    parser.add_argument(
        '-C',
        '--cdn',
        default='',
        metavar='PREFIXES',
        help='CDN prefixes for the list download, tried after the direct '
        'download fails, comma-separated (or env CDN)',
    )
    parser.add_argument(
        '-v',
        '--version',
        action='version',
        version='%(prog)s ' + get_version(),
        help='Print version',
    )

    return parser


def parse_arguments() -> argparse.Namespace:
    return build_parser().parse_args()


def main():
    try:
        args = parse_arguments()
        entry(args)

    except KeyboardInterrupt:
        print('已中断', file=sys.stderr)
        sys.exit(130)
    except Exception as e:
        print(f'Error: {e}', file=sys.stderr)
        sys.exit(1)
