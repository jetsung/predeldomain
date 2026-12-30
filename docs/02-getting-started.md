# 快速开始

predeldomain 是一次性运行的命令行工具：执行、查询、落盘、退出。以下按
「安装 → 首次运行 → 查看结果」走通，再给出 Docker 用法与通知配置。

## 前置要求

- Python 3.10 – 3.15
- 使用 `whois` 查询平台时需要系统自带的 `whois` 命令（Debian / Ubuntu：
  `apt install whois`；Alpine：`apk add whois`；macOS 自带）。其它平台不需要。
- 使用 Redis / Valkey 缓存池时安装带 Redis 客户端的版本：
  `pip install "predeldomain[redis]"`（uv：`uv tool install "predeldomain[redis]"`）

## 安装

=== "uv"

    [uv](https://docs.astral.sh/uv/) 是更快的 Python 包管理器，适合把
    predeldomain 装成全局命令行工具：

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

=== "pip"

    ```bash
    pip install predeldomain

    # 从 GitHub 源码安装（最新开发版）
    pip install git+https://github.com/jetsung/predeldomain.git

    # 指定分支（如开发分支 dev）
    pip install git+https://github.com/jetsung/predeldomain.git@dev

    # 需要 Redis / Valkey 缓存池时
    pip install "predeldomain[redis]"
    ```

=== "从源码"

    ```bash
    git clone https://github.com/jetsung/predeldomain.git
    cd predeldomain
    pip install .
    ```

    开发环境（可编辑安装，含测试依赖）见[本地开发](06-development.md)。

=== "Docker"

    官方镜像已内置系统 `whois` 命令与 Redis 客户端，`whois` 平台与缓存池
    开箱可用。标签：`latest`、`main`、`dev`、`<版本号>`。

    | Registry | 镜像 |
    |---|---|
    | [Docker Hub](https://hub.docker.com/r/jetsung/predeldomain) | `jetsung/predeldomain` |
    | [GitHub Container Registry](https://github.com/jetsung/predeldomain/pkgs/container/predeldomain) | `ghcr.io/jetsung/predeldomain` |
    | 腾讯云 | `ccr.ccs.tencentyun.com/jetsung/predeldomain` |
    | 阿里云 | `registry.cn-guangzhou.aliyuncs.com/jetsung/predeldomain` |

    用法见下方 [Docker](#docker)。

## 首次运行

```bash
# 默认：.cn，域名主体长度 ≤ 3，数字 + 字母；不查询可用性，直接输出今日列表
predeldomain

# .top：用 rdap 与 whois 两个平台并发查询，并把每个域名的结论打印出来
predeldomain -s top -w rdap,whois -o
```

只关心可以立刻注册的域名时必须给 `-w`：留空表示不查询，今日列表就是来源
列表里符合筛选条件的全部域名（其中绝大多数已被注册）。

查询结束后标准错误会输出一行统计：

```text
统计: 已查询 10，可注册 9，不可注册 1，查询失败 0，缓存命中 0
```

## 查看结果

结果文件写在**运行时所在的目录**，按后缀与日期命名：

| 文件 | 内容 |
|---|---|
| `{后缀}_{日期}.log` | 今日过期且可注册；为空时不生成 |
| `{后缀}_{日期}_prev.log` | 早期过期的域名 |
| `{后缀}_{日期}_next.log` | 明日过期 + 明日以后过期，两段各有标题行 |
| `{后缀}_{日期}_json.log` | 用 `-t json` 时的完整数组 |

```bash
predeldomain -s top -w rdap,whois      # 在当前目录生成 top_2026-12-27.log 等文件
cat top_2026-12-27.log                 # 今日可注册
sed -n '2,/=====/p' top_2026-12-27_next.log   # 明日过期
```

想换位置就先 `cd` 到目标目录再运行。

!!! warning "今日可注册的域名随时会被抢注"

    预删除域名在释放当天竞争激烈，尤其是 2–3 位的 `.cn`。查询结论只代表
    查询那一刻的状态，要注册请尽快到注册商处确认。

## Docker

镜像入口即 `predeldomain`，`docker run` 后面的参数原样传给它。镜像工作目录
为 `/app`，结果文件写到工作目录，因此要把一个宿主机目录挂进去。

=== "官方镜像"

    ```bash
    mkdir -p out
    docker run --rm \
      -e TZ=Asia/Shanghai \
      -v "$(pwd)/out:/out" -w /out \
      jetsung/predeldomain:latest \
      -s top -w rdap,whois -o
    ```

    结果落在 `./out`。国内拉取 Docker Hub 慢时，把镜像名换成腾讯云或阿里云
    的地址。

=== "源码构建"

    提供两份构建文件（除镜像源外完全一致）：`docker/Dockerfile`（官方源，
    供 CI / 上线）与 `docker/CN.Dockerfile`（国内镜像源：apk 走清华，pip 走
    阿里云）。构建上下文是仓库根目录。

    ```bash
    # 中国网络环境把 -f 换成 docker/CN.Dockerfile
    docker build -f docker/Dockerfile -t predeldomain:dev .

    mkdir -p out
    docker run --rm \
      -e TZ=Asia/Shanghai \
      -v "$(pwd)/out:/out" -w /out \
      predeldomain:dev \
      -s top -w rdap,whois -o
    ```

!!! warning "容器里务必设置 TZ"

    列表里的释放时间是北京时间，而镜像默认 UTC。不设置时区会让「今日」的
    判定与结果文件名的日期偏差 8 小时：北京时间 12 月 27 日凌晨到 8 点之间
    运行，会被当成 12 月 26 日。

=== "使用缓存池"

    镜像已带 Redis 客户端，把 Redis / Valkey 的地址传进去即可：

    ```bash
    docker run --rm \
      -e TZ=Asia/Shanghai \
      -v "$(pwd)/out:/out" -w /out \
      jetsung/predeldomain:latest \
      -s top -w rdap,whois --redis redis://host.docker.internal:6379/0
    ```

    容器访问宿主机上的 Redis 用 `host.docker.internal`（Linux 需加
    `--add-host=host.docker.internal:host-gateway`）。缓存池的行为见
    [缓存池](05-cache.md)。

## 结果文件与外部推送

查询结束后，可注册域名会写入当前目录的结果文件
`{suffix}_{日期}_available.log`（如 `cn_2026-12-30_available.log`）：每行一个
完整域名，按字典序排序；无可注册域名时生成空文件。未启用查询平台（`-w`
留空）时不生成结果文件。

本项目不再内置推送。需要推送时，安装 [ipush](https://pypi.org/project/ipush/)
库编写外部脚本，读取结果文件后发送：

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

### 更换推送渠道

ipush 的所有平台遵循同一套接口：构造时传入平台凭据，`send(message)` 发送并
返回统一的 `PushResult`（`res.ok` 判断成功、`res.error` 查看失败原因）。换
渠道只需替换 `notify` 的构造，脚本其余部分不变：

```python
from ipush import Lark      # Lark / 飞书群机器人
notify = Lark(token='...', secret='...')

from ipush import Dingtalk  # 钉钉群机器人
notify = Dingtalk(token='...', secret='...')

from ipush import Telegram  # Telegram Bot
notify = Telegram(token='...', chat_id='...')

from ipush import Bark      # Bark (iOS)
notify = Bark(token='...')

from ipush import Pusher, push  # 按名称创建 / 一次性发送
notify = Pusher('pushdeer', token='...')
push('bark', '今日可注册域名: ...', token='...')
```

常用平台与所需凭据：

| 渠道 | 构造 | 凭据 |
| :--- | :--- | :--- |
| PushDeer | `PushDeer(token=...)` | `PUSHDEER_TOKEN` |
| Lark / 飞书群 | `Lark(token=..., secret=...)` | `LARK_TOKEN`、`LARK_SECRET`（secret 可选） |
| 钉钉群 | `Dingtalk(token=..., secret=...)` | `DINGTALK_TOKEN`、`DINGTALK_SECRET`（secret 可选） |
| Telegram | `Telegram(token=..., chat_id=...)` | Bot Token 与 `chat_id` |
| Bark (iOS) | `Bark(token=...)` | Bark App 的推送 Key |
| 企业微信群 | `WeCom(token=...)` | 群机器人 Webhook Key |

内置 Telegram、钉钉、飞书 / Lark、企业微信、Bark、Chanify、PushDeer、
PushPlus 等 22 个平台；各平台凭据获取方式、`markdown` / `html` 格式与自建
服务地址见 [ipush 文档](https://pypush.gcli.cn/)。

## 下一步

- 全部参数与环境变量见[配置参考](03-configuration.md)
- 各查询平台的能力、限制与组合建议见[查询平台](04-platforms.md)
