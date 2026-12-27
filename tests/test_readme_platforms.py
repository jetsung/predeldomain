from pathlib import Path

from predeldomain.platform.registry import list_platforms

README = Path(__file__).parent.parent / 'README.md'


def test_readme_platform_table_covers_all_platforms():
    content = README.read_text(encoding='utf-8')
    for name in list_platforms():
        assert f'`{name}`' in content, f'README 缺少平台 {name}'
