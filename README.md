# 预删除域名获取

`.cn`, `.top` 预删除的域名获取。


<a href="https://pypi.org/project/predeldomain" target="_blank">
    <img src="https://img.shields.io/pypi/v/predeldomain.svg" alt="Package version">
</a>

<a href="https://pypi.org/project/predeldomain" target="_blank">
    <img src="https://img.shields.io/pypi/pyversions/predeldomain.svg" alt="Supported Python versions">
</a>

---


## 使用方法
### 1. 安装依赖包：
- 方式一：通过 pypi
```bash
pip install predeldomain
```
- 方式二：通过代码仓库
```bash
pip install git+https://github.com/jetsung/predeldomain.git

# 指定分支（如开发分支 dev）
pip install git+https://github.com/jetsung/predeldomain.git@dev
```
- 方式三：通过本地仓库
```bash
pip install -e .
```
- 方式四：通过 wheel 包
```bash
pip install predeldomain-X.X.X-py3-none-any.whl
```

- 方式五：**Docker**

> **版本：** `latest`, `main`, <`TAG`>

| Registry                                                                                        | Image
|---------------------------------------------------------------------------------------------------|----------------------------
| [**Docker Hub**](https://hub.docker.com/r/jetsung/predeldomain)                                           | `jetsung/predeldomain`
| [**GitHub Container Registry**](https://github.com/jetsung/predeldomain/pkgs/container/predeldomain)            | `ghcr.io/jetsung/predeldomain`
| **Tencent Cloud Container Registry** | `ccr.ccs.tencentyun.com/jetsung/predeldomain`
| **Aliyun Container Registry** | `registry.cn-guangzhou.aliyuncs.com/jetsung/predeldomain`

- 方式六：通过 [**uv**](https://docs.astral.sh/uv/)

```bash
# 安装 uv（已安装可跳过）
curl -LsSf https://astral.sh/uv/install.sh | sh

# 作为全局命令行工具安装
uv tool install predeldomain

# 从 GitHub 源码安装（最新开发版）
uv tool install git+https://github.com/jetsung/predeldomain.git

# 指定分支（如开发分支 dev）
uv tool install git+https://github.com/jetsung/predeldomain.git@dev

# 需要 Redis / Valkey 缓存池时
uv tool install "predeldomain[redis]"

predeldomain --help
```

不想安装时，可用 `uvx` 临时运行：

```bash
uvx predeldomain -s cn -l 4 -m 3 -w qcloud
```

在已有项目中作为依赖管理时：

```bash
uv add predeldomain
uv run predeldomain -s cn -l 4 -m 3
```

### 2. 使用帮助

```bash
» predeldomain --help
usage: predeldomain [-h] [-d [1-30]] [-l [1-10]] [-m {1,2,3}] [-o]
                    [-s {cn,top}] [-t {text,json}] [-w WHOIS] [-r REDIS]
                    [-c SECONDS] [-n] [-T SECONDS] [-C PREFIXES] [-v]

The domain to be pre-deleted.

options:
  -h, --help            show this help message and exit
  -d, --delay [1-30]    Per-platform request interval in seconds: 1s to 30s
  -l, --length [1-10]   Length: 1 to 10
  -m, --mode {1,2,3}    Mode: 1. Alphanumeric, 2. Numeric, 3. Alphabetic
  -o, --output          Output: print data to stdout
  -s, --suffix {cn,top}
                        Suffix: 'cn' or 'top'
  -t, --type {text,json}
                        Save type: 'text' or 'json'
  -w, --whois, --platform WHOIS
                        Query platforms, comma-separated: qcloud, westxyz,
                        zzidc, nic, whois, rdap, tencent, aliyun, guokeyun,
                        guokeyun_whois, apm, 4cn. Empty: no query
  -r, --redis REDIS     Redis/Valkey URL for the query pools (or env
                        REDIS_URL)
  -c, --cache-ttl SECONDS
                        Result cache TTL in seconds (default 3600)
  -n, --no-cache        Disable result cache reuse
  -T, --timeout SECONDS
                        Per-request timeout in seconds (default 15)
  -C, --cdn PREFIXES    CDN prefixes for the list download, tried after the
                        direct download fails, comma-separated (or env CDN)
  -v, --version         Print version
```
1. length: 长度，不含后缀
2. mode: 模式， 1. 数字 + 字母, 2. 数字, 3. 字母
3. suffix: 域名后缀， 'cn' 或者 'top'
4. type: 保存类型， 'text' 或者 'json' （数据保存的格式）
5. whois: 查询平台，支持逗号分隔的多个平台（别名 `--platform`），详见下文[查询平台](#3-查询平台)一节。
   > `留空`，则不查询，直接根据官网提供的数据判断；\
   > 每个平台使用独立的线程串行查询，同一域名同一时刻只由一个平台查询；\
   > 某平台查询失败的域名会由其它平台接手重试。
6. version: 版本信息
7. delay: 每个平台线程自己的请求间隔，单位秒，默认为 3。
8. output: 是否输出到控制台，默认为 `False`。
9. redis / cache-ttl / no-cache / timeout: 缓存池配置，详见下文[缓存池](#4-缓存池)一节。
10. cdn: 直连下载失败后依次尝试的 CDN 前缀，多个用逗号分隔，也可用环境变量 `CDN`；设置了 `PROXY` 时不生效。

> 结果将保存到本地文件；可注册结果另存为独立的结果文件，供外部脚本读取后推送（见[结果文件与外部推送](#5-结果文件与外部推送)）。\
> 数据拆分为 `早期`、`今日`、`明日`、`后期`。`log` text 日志方式则拆成三个文件 *早期*(`_prev.log`)、*今日*、明日及后期(`_next.log`)。json 日志方式则保存为 `_json.log`，以数组形式组合再转为 `JSON` 日志。\
> 可使用代理（解决 GitHub 获取域名列表缓慢的问题）。\
> 列表下载失败时自动重试、换用来源站点的其它地址并依次尝试 `--cdn` 指定的 CDN，进度在标准错误输出。\
> 查询结束后会在标准错误输出统计：已查询、可注册、不可注册、查询失败、缓存命中；查询失败的域名不会进入今日列表。

### 3. 查询平台

`-w` / `--whois` 支持逗号分隔的多个平台（如 `-w qcloud,rdap`），每个平台使用独立线程串行查询；某平台查询失败的域名会由其它平台接手重试。

```bash
# 查 4 位纯字母的 .cn 是否可注册，并逐个打印结论
predeldomain -s cn -l 4 -m 3 -w qcloud,westxyz,zzidc,guokeyun,apm,4cn -d 1 -o
```

| 平台 | 说明 | 需要的环境变量 |
| --- | --- | --- |
| `qcloud` | 腾讯云网页接口（dnspod capi），仅支持 `.cn` | 无 |
| `westxyz` | 西部数码（`west.xyz`）网页接口 | 无 |
| `zzidc` | 景安网络（`zzidc.com`）网页接口 | 无 |
| `nic` | nic.top 注册局接口，仅支持 `.top` | 无 |
| `whois` | 标准 WHOIS 协议（依赖系统 `whois` 命令） | 无 |
| `rdap` | RDAP 标准协议（仅限 IANA 登记了 RDAP 服务的后缀，如 `.top`） | 无 |
| `tencent` | 腾讯云官方 API `CheckDomain` | `TENCENT_SECRET_ID`、`TENCENT_SECRET_KEY` |
| `aliyun` | 阿里云官方 API `CheckDomain` | `ALIYUN_ACCESS_KEY_ID`、`ALIYUN_ACCESS_KEY_SECRET` |
| `guokeyun` | 国科云 `checkDomain` 接口，仅支持 `.cn` | 无 |
| `guokeyun_whois` | 国科云 whois 接口（备用渠道），仅支持 `.cn` | 无 |
| `apm` | APM（`whois.apm.cn`）网页接口，支持 `.cn` / `.top` | 无 |
| `4cn` | 四麦/数麦 whois 接口（`whois.4.cn`），支持 `.cn` / `.top` | 无 |

> 未配置凭据的平台会自动跳过；不支持所查后缀的平台（如查 `.top` 时的 `qcloud`）也会被跳过并在标准错误提示。
>
> `nic` 限制每 IP 每小时 5 次查询，`apm` 限制每天 20 次（匿名额度，次日重置），批量查询请与免配额的平台组合使用。注册局 whois 服务器会限制查询频率，`whois` 平台被限流时会自动退避，查 `.cn` 时同样建议与其它平台组合使用。
>
> 排查平台问题：`python scripts/probe_platform.py <平台名> <域名>`。

### 4. 缓存池

查询使用两种池：**待查池**（尚未得出结论的域名）与**结果池**（已得出的结论）。未配置 Redis 时使用进程内存；配置后落到 Redis / Valkey，中断后再次运行时直接复用仍在有效期内的结果。

```bash
# 方式一：环境变量
export REDIS_URL="redis://127.0.0.1:6379/0"

# 方式二：命令行参数（优先于环境变量）
predeldomain -s cn -w qcloud --redis "redis://127.0.0.1:6379/0"
```

> Redis / Valkey 连接不可用时程序直接报错退出，不会退回内存。\
> 结果有效期默认 3600 秒（`--cache-ttl` 可调，`--no-cache` 关闭复用）。\
> 查询失败的结论不进入结果池，再次运行时会重新查询。\
> 需要安装 Redis 客户端库：`pip install "predeldomain[redis]"`。

### 5. 结果文件与外部推送

查询结束后，可注册域名会写入当前目录的结果文件 `{suffix}_{日期}_available.log`（如 `cn_2026-12-30_available.log`）：每行一个完整域名，按字典序排序；无可注册域名时生成空文件。未启用查询平台（`-w` 留空）时不生成结果文件。

本项目不再内置推送。需要推送时，安装 [**ipush**](https://pypi.org/project/ipush/) 库编写外部脚本，读取结果文件后发送：

```bash
pip install -U ipush
```

```python
# push_available.py：读取结果文件，推送今日可注册域名
import os
import sys

from ipush import PushDeer

notify = PushDeer(token=os.environ['PUSHDEER_TOKEN'])

with open(sys.argv[1], encoding='utf-8') as f:
    domains = [line.strip() for line in f if line.strip()]

if domains:
    res = notify.send('今日可注册域名:\n' + '\n'.join(domains), title='预删除域名查询')
    if not res.ok:
        print(f'推送失败: {res.error}')
```

```bash
export PUSHDEER_TOKEN=""
predeldomain -s cn -l 4 -m 3 -w qcloud,westxyz \
  && python push_available.py "cn_$(date +%F)_available.log"
```

所有平台遵循同一套接口，换渠道只需替换 `notify` 的构造，`send()` 用法完全一致：

```python
from ipush import Lark  # Lark / 飞书群机器人

notify = Lark(token='...', secret='...')

from ipush import Dingtalk  # 钉钉群机器人

notify = Dingtalk(token='...', secret='...')

from ipush import Telegram  # Telegram Bot

notify = Telegram(token='...', chat_id='...')

from ipush import Bark  # Bark (iOS)

notify = Bark(token='...')

from ipush import Pusher, push  # 按名称创建 / 一次性发送

notify = Pusher('pushdeer', token='...')
push('bark', '今日可注册域名: ...', token='...')
```

内置 Telegram、钉钉、飞书 / Lark、企业微信、Bark、Chanify、PushDeer、PushPlus 等 22 个平台，各平台凭据与接入说明见 [ipush 文档](https://pypush.gcli.cn/)。

## 开发

### 1. 前置开发环境

1. 使用 [**uv**](https://docs.astral.sh/uv/) 管理虚拟环境、依赖与锁文件，Python 版本见 `.python-version`
2. 使用 [**just**](https://just.systems/) 运行常用任务；`uv`、`just` 等工具可经 [mise](https://mise.jdx.dev) 安装

### 2. 开发流程

```bash
just sync      # 安装依赖（首次使用，或 uv.lock 变更后）
just check     # 提交前：静态检查、格式校验、全部测试
```

常用任务（`just` 列出全部）：

| 任务 | 说明 |
|---|---|
| `just sync` | 安装运行依赖、`redis` extra 与开发依赖 |
| `just lock` | 按 `pyproject.toml` 重新解析依赖并更新 `uv.lock` |
| `just run --help` | 运行命令行，参数原样透传 |
| `just lint` | 静态检查，只报告不修改 |
| `just format` | 格式化并自动修复可修复的问题 |
| `just test` | 全部测试，可附带参数，如 `just test -s` |
| `just check` | lint、格式校验、全部测试，都不修改文件 |
| `just build` | 构建 wheel 与 sdist 到 `dist/` |
| `just docker local-cn` | 用 buildx bake 构建镜像，不带参数时目标是 `default` |
| `just docs-build --strict` | 构建文档站点到 `site/` |
| `just prek --all-files` | 运行提交前钩子 |

完整的任务表与开发说明见[本地开发](docs/06-development.md)。

### Docker Buildx Bake

提供两份构建文件（除镜像源外完全一致）：`docker/Dockerfile`（官方源，供 CI/上线）与 `docker/CN.Dockerfile`（国内镜像源：apk 走清华，pip 走阿里云）。构建上下文是仓库根目录。

```bash
# 中国网络环境
docker build -f docker/CN.Dockerfile -t predeldomain:dev .

# 国际 / 上线构建
docker build -f docker/Dockerfile -t predeldomain:dev .

# 或通过 buildx bake
docker buildx bake -f docker/docker-bake.hcl --print   # 查看全部目标
docker buildx bake -f docker/docker-bake.hcl local-cn  # 国内镜像源
docker buildx bake -f docker/docker-bake.hcl default   # 官方源
```

> 镜像内已安装系统 `whois` 命令与 `redis` extra，`whois` 平台与 Redis 缓存池开箱可用。

## Mirrors

[MyCode](https://git.jetsung.com/jetsung/predeldomain) ● [AtomGit](https://atomgit.com/jetsung/predeldomain) ● [GitHub](https://github.com/jetsung/predeldomain)
