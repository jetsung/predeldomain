# predeldomain 本地开发任务。
#
# 工具链：uv 负责虚拟环境、依赖安装、锁文件与构建；just、prek、zensical 可经 mise
# 安装，也可单独安装。Python 版本见 .python-version，提交前钩子见 prek.toml。
# Python 相关命令一律经 `uv run` 执行：总是使用项目的 .venv，锁文件更新后自动同步。
# 本文件在 uv 0.13.9、just 1.59.0、prek 0.6.2 下验证。
# 除 lock 与 lock-upgrade 外，所有 uv 命令都带 --frozen：只按现有 uv.lock 装环境，
# 不检查也不改写锁文件。否则本机的索引配置（如 UV_DEFAULT_INDEX 指向镜像）会让
# uv 把 uv.lock 里的源批量重写成镜像地址，产生与改动无关的大 diff。

# 默认：列出全部任务
default:
    @just --list

# ---- 依赖 ----

# 安装运行依赖、redis extra 与 dev 组（首次使用或 uv.lock 变更后）
[group('依赖')]
@sync:
    uv sync --frozen --all-extras

# 按 pyproject.toml 重新解析依赖并写入 uv.lock，已锁定的版本尽量保留
[group('依赖')]
@lock:
    uv lock

# 同 lock，但把全部依赖升级到约束允许的最新版本
[group('依赖')]
@lock-upgrade:
    uv lock --upgrade

# ---- 运行 ----

# 运行命令行，参数原样透传。例如：just run --help
[group('运行')]
@run *args:
    uv run --frozen predeldomain {{ args }}

# 对某个查询平台做一次真实查询。例如：just probe rdap baidu.top
[group('运行')]
@probe *args:
    uv run --frozen python scripts/probe_platform.py {{ args }}

# ---- 检查（ruff 与 pytest 的参数与 CI 逐字对齐；lint 与 check 只读，不改文件）----

# 静态检查，只报告不修改
[group('检查')]
@lint:
    uv run --frozen ruff check . --no-fix

# 格式化并自动修复可修复的问题（会修改文件）
[group('检查')]
@format:
    uv run --frozen ruff format .
    uv run --frozen ruff check . --fix

# 运行全部测试，参数原样透传。例如：just test tests/query -q
[group('检查')]
@test *args:
    uv run --frozen pytest {{ args }}

# 提交前的全量检查：lint、格式校验、全部测试（都不修改文件）
[group('检查')]
@check: lint
    uv run --frozen ruff format --check .
    uv run --frozen pytest

# ---- 构建 ----

# 构建 wheel 与 sdist 到 dist/
[group('构建')]
@build:
    uv build

# 用 buildx bake 构建镜像，参数是 bake 的目标名。例如：just docker、just docker local-cn
[group('构建')]
@docker *targets="default":
    docker buildx bake -f docker/docker-bake.hcl {{ targets }}

# ---- 文档（zensical，源 docs/，产物 site/）----

# 构建文档站点到 site/（--clean 先清理旧产物）。例如：just docs-build --strict
[group('文档')]
@docs-build *args:
    zensical build --clean {{ args }}

# 本地预览文档站点，文件变更后自动重建
[group('文档')]
@docs-serve *args:
    zensical serve {{ args }}

# ---- 提交前 ----

# 运行提交前钩子。例如：just prek --all-files
[group('提交前')]
@prek *args:
    prek run {{ args }}
