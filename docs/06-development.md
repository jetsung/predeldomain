# 本地开发

## 工具链

| 工具 | 用途 | 安装 |
|---|---|---|
| Python 3.10 – 3.15 | 运行时；开发用的版本固定在 `.python-version`（3.15） | [mise](https://mise.jdx.dev)：`mise use python` |
| [uv](https://docs.astral.sh/uv/) | 虚拟环境、依赖安装、锁文件、构建 | `mise use uv` |
| [just](https://just.systems/) | 运行常用任务，入口是仓库根的 `justfile` | `mise use just` |
| ruff | 静态检查与格式化 | 开发依赖 |
| pytest | 测试框架 | 开发依赖 |
| zensical | 构建文档站点 | `mise use zensical` 或 `pip install zensical` |
| prek（可选） | 提交前钩子 | `mise use prek` |

## 搭建环境

```bash
git clone https://github.com/jetsung/predeldomain.git
cd predeldomain
just sync
```

`just sync` 即 `uv sync --frozen --all-extras`：按 `uv.lock` 一次装好运行依赖、`redis`
extra 与 `dev` 组，并创建 `.venv`。解释器用 `.python-version` 指定的版本
（3.15）；本机没有时 uv 会自行下载。

依赖声明在 `pyproject.toml`：运行依赖在 `[project] dependencies`，Redis 客户端
是可选 extra `redis`，开发依赖在 `[dependency-groups] dev`（ruff、pytest、
fakeredis）。

锁文件是仓库根的 `uv.lock`，它是通用锁，同时覆盖 Python 3.10 – 3.15。修改
依赖声明后重新解析：

```bash
just lock            # 已锁定的版本尽量保留
just lock-upgrade    # 把全部依赖升级到约束允许的最新版本
```

CI 用 `uv sync --locked` 安装：`uv.lock` 与 `pyproject.toml` 不一致时直接
失败，所以改了依赖不要忘记 `just lock`。

## justfile

常用任务都收在仓库根的 `justfile` 里，`just` 不带参数即列出全部任务。Python
相关命令一律经 `uv run` 执行，总是使用项目的 `.venv`，所以不必先激活环境。
除 `lock` 与 `lock-upgrade` 外，所有 uv 命令都带 `--frozen`：只按现有 `uv.lock`
装环境，不检查也不改写锁文件——否则本机索引配置（如 `UV_DEFAULT_INDEX` 指向
镜像）会让 uv 把锁文件里的源地址批量重写成镜像地址，产生无关 diff。

| 分组 | 任务 | 说明 |
|---|---|---|
| 依赖 | `just sync` | 安装依赖，等同 `uv sync --frozen --all-extras` |
| 依赖 | `just lock` | 重新解析依赖并写入 `uv.lock`，已锁定的版本尽量保留 |
| 依赖 | `just lock-upgrade` | 同上，但把全部依赖升级到约束允许的最新版本 |
| 运行 | `just run <参数>` | 运行命令行，参数原样透传，如 `just run -s top -w rdap -o` |
| 运行 | `just probe <平台> <域名>` | 对平台做一次真实查询 |
| 检查 | `just lint` | 静态检查，只报告不修改 |
| 检查 | `just format` | 格式化并自动修复可修复的问题，**会修改文件** |
| 检查 | `just test <参数>` | 全部测试，参数透传，如 `just test tests/query -q` |
| 检查 | `just check` | 提交前的全量检查：lint、格式校验、全部测试，都不修改文件 |
| 构建 | `just build` | 构建 wheel 与 sdist 到 `dist/` |
| 构建 | `just docker <目标>` | 用 buildx bake 构建镜像；不带参数是 `default`，国内源用 `just docker local-cn` |
| 文档 | `just docs-build <参数>` | 构建文档站点到 `site/`，如 `just docs-build --strict` |
| 文档 | `just docs-serve` | 本地预览文档站点，文件变更后自动重建 |
| 提交前 | `just prek <参数>` | 运行提交前钩子，如 `just prek --all-files` |

带 `<参数>` 的任务把参数原样交给底层命令，以 `--` 开头的选项也可以直接写
在任务名后面。不带任务名时执行的是配方 `default`，它只用来列出任务。

!!! note "检查与修复是两回事"

    `lint` 和 `check` 只读不写；`format` 负责修改文件。改动之后先 `just format`，
    再 `just check`。

### 与 CI 的对应

`.github/workflows/ci.yml` 不调用 `just`，而是直接写命令。ruff 与 pytest 的参数
与上表逐字一致，唯一区别是 justfile 一侧给 `uv run` 加了 `--frozen`（防止本机
索引配置改写 `uv.lock`，原因见上），CI 一侧则用 `uv sync --locked` 装依赖：

| justfile | ci.yml |
|---|---|
| `uv run --frozen ruff check . --no-fix` | `uv run ruff check . --no-fix` |
| `uv run --frozen ruff format --check .` | `uv run ruff format --check .` |
| `uv run --frozen pytest` | `uv run pytest -v`（只多了 `-v`） |

改其中一边时另一边要跟着改。

## 构建

=== "wheel 与 sdist"

    ```bash
    just build      # 产物在 dist/：wheel 与 sdist 各一个
    ```

    构建后端是 hatchling，只打包 `src/predeldomain/`。版本号取自
    `pyproject.toml` 的 `version`，程序内通过包元数据读取，不要在代码里
    另写一份。

=== "Docker"

    两份构建文件除镜像源外完全一致，构建上下文是仓库根目录：

    | 文件 | apk | pip | 用途 |
    |---|---|---|---|
    | `docker/Dockerfile` | 官方源 | 官方源 | CI 与上线构建 |
    | `docker/CN.Dockerfile` | 清华镜像 | 阿里云 PyPI | 中国网络环境本地构建 |

    ```bash
    docker build -f docker/Dockerfile    -t predeldomain:dev .   # 官方源
    docker build -f docker/CN.Dockerfile -t predeldomain:dev .   # 国内镜像源

    # 或通过 buildx bake
    docker buildx bake -f docker/docker-bake.hcl default     # 官方源
    docker buildx bake -f docker/docker-bake.hcl local-cn    # 国内镜像源
    ```

    镜像是多阶段构建：builder 阶段打出 wheel，运行阶段安装
    `<wheel>[redis]` 与系统 `whois` 命令。`.dockerignore` 把虚拟环境、测试、
    构建产物、文档站点等排除在上下文之外。发布流程见
    `.github/workflows/docker-*.yml`：`dev*` 分支推 `:dev`，`test` 分支推
    `:main`，标签推 `:<版本号>` 与 `:latest`。

!!! note "修改 Dockerfile 时"

    两份文件要同步修改，只让镜像源配置不同。CI 用的是 `docker/Dockerfile`；
    `CN.Dockerfile` 只用于本地。

## 测试

```bash
just test                   # 全部测试，秒级完成
just test tests/query -q    # 只跑某一目录
```

测试不联网，按模块分目录：

| 目录 | 覆盖内容 |
|---|---|
| `tests/platform/` | 每个平台「响应 → 结论」的纯函数，样本取自真实响应；云厂商签名用固定输入的锚定向量 |
| `tests/pool/` | 待查池与结果池，同一组用例在内存与 `fakeredis` 上参数化运行 |
| `tests/query/` | Worker 的限速、退避、停用；调度器的回池与收尾；竞态回归（连续 200 轮） |
| `tests/` | 命令行解析、`entry` 编排、README、文档地址与平台登记表的一致性 |

`pyproject.toml` 里设置了 `filterwarnings = error`：任何警告都会让测试失败，
不要用忽略警告的方式让测试通过。

### 平台的真实查询验证

单元测试只能验证解析逻辑。接入新平台或平台疑似失效时，用探测脚本对真实
接口做一次查询，它会打印原始结论或失败原因：

```bash
just probe rdap baidu.top
just probe qcloud baiducn.cn
```

`nic` 每小时只允许 5 次，验证它时注意配额。腾讯云、阿里云需要先导出密钥。

## 提交前检查

提交钩子见 `prek.toml`：pre-commit 阶段运行 ruff 检查与格式化，以及行尾空白、
文件末尾换行等文件卫生检查。prek 是独立的程序，不依赖开发依赖里的任何包。

```bash
prek install            # 首次：写入 .git/hooks
just prek --all-files   # 手动全量跑一遍
```

## CI

`.github/workflows/` 下按用途拆分：

| 工作流 | 触发 | 内容 |
|---|---|---|
| `ci.yml` | 推送到 `main` / `dev*`，以及 PR | 用 uv 按 `uv.lock` 安装依赖；ruff 检查与格式校验；Python 3.10 – 3.15 矩阵跑测试与冒烟 |
| `docs.yml` | `docs/**` 或 `zensical.toml` 变更 | 构建文档站点并发布到 gh-pages，可选同步到 SSH 服务器与 EdgeOne Pages |
| `docker-dev.yml` | 推送到 `dev*` | 分架构构建，合并为多架构清单 `:dev` |
| `docker-main.yml` | 推送到 `test` | 同上，推 `:main` |
| `docker-release.yml` | 推送标签，或手动触发 | 推 `:<版本号>` 与 `:latest`，可选同步到 Docker Hub / 阿里云 / 腾讯云 |
| `publish.yml` | 推送 `v*` 标签 | 用 `uv build` 构建 wheel 与 sdist，创建 GitHub Release 并发布到 PyPI |

CI 中的检查命令与本地一致；推送前先在本地跑一遍 `just check`。CI 把
`uv.lock` 与 `pyproject.toml` 不一致的情况直接判为失败，改了依赖记得先
`just lock`。

## 文档站点

文档源在 `docs/`（zensical，配置见 `zensical.toml`），构建输出到 `site/`：

```bash
just docs-build           # 构建到 site/
just docs-build --strict  # 严格模式：有警告即失败
just docs-serve           # 本地预览（热更新）
```

章节顺序即 `zensical.toml` 里 `nav` 的顺序，与 `docs/` 下的序号一致。写法
上可用标签页（`=== "标题"`）、提示块（`!!! note` / `!!! warning`）、Mermaid
图等扩展。推送 `docs/**` 或 `zensical.toml` 变更时，GitHub Actions
（`.github/workflows/docs.yml`）会自动构建并发布。

构建还会生成 `llms.txt` 索引与 `llms-full.txt` 合并全文（zensical 的 `llmstxt`
插件，配置见 `zensical.toml` 的 `[project.plugins.llmstxt]`），供 LLM 工具读取。
索引链接基于 `site_url`（`https://predeldomain.gcli.cn`），新增文档页时记得把
它加进 `llmstxt.sections` 的 `Documentation` 列表，否则不会出现在索引里。

文档中出现的命令与参数应当与实际行为一致：`tests/test_readme_platforms.py`
会检查 README 的平台表是否覆盖全部平台，修改平台时记得同步；
`tests/test_docs_addresses.py` 会检查 README、文档与元数据里的仓库地址是否
一致、有没有再用到迁移前的旧命名空间。

## 新增查询平台

1. 在 `src/predeldomain/platform/` 新建模块，继承 `Platform`（HTTP 平台继承
   `HttpPlatform`，自动获得超时与状态码分类）。
2. 用类属性声明自己：`name`（命令行用的名字）、`supported_suffixes`（支持的
   后缀，`None` 表示不限）、`required_env`（凭据环境变量，为空表示免密钥）、
   `min_interval`（最小请求间隔，秒）。
3. 实现 `check(domain)`：返回 `Verdict.AVAILABLE` / `Verdict.UNAVAILABLE`，
   查询失败抛 `PlatformError` 的子类。把「响应 → 结论」写成**不联网的纯函数**
   （如 `parse_response(text)`），发请求的部分保持很薄。
4. 在 `platform/registry.py` 的 `_REGISTRY` 登记一行。
5. 在 `tests/platform/` 加测试：用真实响应样本覆盖「未注册」「已注册」
   「响应缺少已知标志」三种情况，后者必须抛 `ParseError`。
6. 用探测脚本对真实接口验证一个已注册和一个未注册的域名。
7. 同步文档：`docs/04-platforms.md` 的总览表与说明、README 的平台表。

平台名未登记时命令行会直接报错并列出全部可用名字，所以第 4 步不做就无法
使用。调度器、缓存池与命令行参数都不需要改动。

## 新增列表来源（后缀）

1. 在 `src/predeldomain/provider/` 新增 `Provider` 的子类，实现列表下载与
   `entry()`，把结果放进 `self.data`，顺序固定为 `[早期, 今日, 明日, 后期]`，
   各元素是去掉后缀的域名主体列表。
2. 在 `app/entry.py` 的 `functions` 字典里注册后缀。
3. 在 `__init__.py` 的 `-s/--suffix` 参数里加上新的取值。
4. 确认各查询平台对该后缀的支持情况，必要时调整平台的 `supported_suffixes`。

## 代码结构速览

完整说明见[架构设计](01-architecture.md)。

```text
src/predeldomain/
├── __init__.py          命令行参数、main()
├── app/entry.py         编排、结果文件、通知
├── provider/            预删除列表来源（.cn / .top）
├── platform/            查询平台：base / http / registry + 10 个实现
├── pool/                缓存池：base / memory / redis_pool
├── query/               调度器：worker（一线程一平台）/ scheduler
└── utils/enum.py        字符模式枚举
```
