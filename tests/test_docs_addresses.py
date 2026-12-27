"""文档与元数据里的仓库地址保持一致，且不再出现迁移前的旧命名空间。"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
README = ROOT / 'README.md'
GETTING_STARTED = ROOT / 'docs' / '02-getting-started.md'
PYPROJECT = ROOT / 'pyproject.toml'

DOCUMENTS = [README, *sorted((ROOT / 'docs').rglob('*.md'))]
METADATA = [PYPROJECT, ROOT / 'docker' / 'docker-bake.hcl', ROOT / 'zensical.toml']

# 四个镜像仓库里的镜像名，README 与快速开始都列出它们
IMAGES = (
    'jetsung/predeldomain',
    'ghcr.io/jetsung/predeldomain',
    'ccr.ccs.tencentyun.com/jetsung/predeldomain',
    'registry.cn-guangzhou.aliyuncs.com/jetsung/predeldomain',
)


def _relative(path):
    return path.relative_to(ROOT).as_posix()


def _lines_with(path, needle):
    """返回 path 中包含 needle 的行号。"""
    lines = path.read_text(encoding='utf-8').splitlines()
    return [number for number, line in enumerate(lines, 1) if needle in line]


def _url(field):
    """读取 pyproject.toml 中 [project.urls] 的某个链接。"""
    text = PYPROJECT.read_text(encoding='utf-8')
    match = re.search(rf'^{field} = "([^"]+)"', text, flags=re.M)
    assert match, f'pyproject.toml 中没有 {field} 链接'
    return match.group(1)


@pytest.mark.parametrize('path', DOCUMENTS + METADATA, ids=_relative)
def test_old_namespace_is_gone(path):
    """仓库已从 idev（idevsig）迁到 jetsung，旧命名空间不得再出现。"""
    for needle in ('idevsig', '/idev/'):
        lines = _lines_with(path, needle)
        assert not lines, f'{_relative(path)} 第 {lines} 行仍在使用 {needle}'


def test_images_belong_to_the_repository():
    """四个镜像名的最后两段都是 Repository 链接里的 owner/repo。"""
    repository = _url('Repository')
    owner_repo = repository.removesuffix('.git').rsplit('github.com/', 1)[-1]
    assert owner_repo == 'jetsung/predeldomain'
    for image in IMAGES:
        image_owner_repo = '/'.join(image.split('/')[-2:])
        assert image_owner_repo == owner_repo, f'镜像 {image} 不属于 {owner_repo}'


@pytest.mark.parametrize('path', [README, GETTING_STARTED], ids=_relative)
def test_documents_list_every_image(path):
    """README 与快速开始都列出全部四个镜像。"""
    for image in IMAGES:
        lines = _lines_with(path, f'`{image}`')
        assert lines, f'{_relative(path)} 中没有镜像 {image}'


def test_project_links_agree():
    """Documentation 与 Repository 指向同一个仓库，文档站点的地址也一致。"""
    repository = _url('Repository')
    assert _url('Documentation') == repository.removesuffix('.git')

    zensical = (ROOT / 'zensical.toml').read_text(encoding='utf-8')
    assert _url('Documentation') in zensical


@pytest.mark.parametrize('path', [README, GETTING_STARTED], ids=_relative)
def test_installing_from_source_points_to_the_repository(path):
    """README 与快速开始的源码安装地址就是 Repository 链接。"""
    lines = _lines_with(path, _url('Repository'))
    assert lines, f'{_relative(path)} 的源码安装地址不是 Repository 链接'
