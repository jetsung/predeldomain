# 快速开始

predeldomain 是一次性运行的命令行工具：执行、查询、落盘、退出。以下按
「安装 → 首次运行 → 查看结果」走通，再给出 Docker 用法与通知配置。

## 前置要求

- Python 3.10 – 3.15
- 使用 `whois` 查询平台时需要系统自带的 `whois` 命令（Debian / Ubuntu：
  `apt install whois`；Alpine：`apk add whois`；macOS 自带）。其它平台不需要。
- 使用 Redis / Valkey 缓存池时安装带 Redis 客户端的版本：
  `pip install "predeldomain[redis]"`

## 安装

=== "pip"

    ```bash
    pip install predeldomain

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

## 推送通知

结果可以推送到 [PushDeer](http://www.pushdeer.com/) 或
[Lark](https://www.larksuite.com/)，只发今日和明日的数据。设置对应的环境
变量即启用，不设置则跳过：

```bash
export PUSHDEER_TOKEN=""

export LARK_TOKEN=""
export LARK_SECRET=""
```

依赖 [ipush](https://pypi.org/project/ipush/) 库，其它渠道可自行扩展
`app/entry.py` 的 `notify()`。

## 下一步

- 全部参数与环境变量见[配置参考](03-configuration.md)
- 各查询平台的能力、限制与组合建议见[查询平台](04-platforms.md)
