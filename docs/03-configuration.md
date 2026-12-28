# 配置参考

predeldomain 没有配置文件，全部通过**命令行参数**与**环境变量**配置。命令行
参数决定这一次运行查什么、怎么查；环境变量提供凭据、缓存地址与通知渠道。

## 命令行参数

| 参数 | 默认值 | 说明 |
|---|---|---|
| `-d`, `--delay` | `3` | 每个平台线程相邻两次请求的最小间隔（秒），取值 1–29。平台自己声明的最小间隔更大时以平台为准 |
| `-l`, `--length` | `3` | 域名主体长度上限（不含后缀），取值 1–10 |
| `-m`, `--mode` | `1` | 字符模式：`1` 数字 + 字母，`2` 纯数字，`3` 纯字母 |
| `-o`, `--output` | 关闭 | 在标准输出为每个域名打印一行结论与得出结论的平台 |
| `-s`, `--suffix` | `cn` | 域名后缀：`cn` 或 `top` |
| `-t`, `--type` | `text` | 结果文件格式：`text` 拆成多个文件，`json` 保存为完整数组 |
| `-w`, `--whois` / `--platform` | 空 | 查询平台，逗号分隔。**留空表示不查询可用性** |
| `-r`, `--redis` | 空 | Redis / Valkey 连接地址；给出时优先于环境变量 `REDIS_URL` |
| `-c`, `--cache-ttl` | `3600` | 结果池中结论的有效期（秒） |
| `-n`, `--no-cache` | 关闭 | 关闭结果复用：既不读取也不写入结果池 |
| `-T`, `--timeout` | `15` | 单次请求的超时（秒），下载预删除列表与平台查询共用 |
| `-C`, `--cdn` | 空 | 列表下载的 CDN 前缀，逗号分隔；直连的尝试全部失败后依次尝试，也可用环境变量 `CDN` |
| `-v`, `--version` | — | 打印版本号 |

!!! note "--whois 是沿用的历史名称"

    平台早已不止 WHOIS，`--whois` 是为兼容保留的原参数名；它另有同义别名
    `--platform`，两者完全等价。

!!! note "--delay 的取值范围"

    `--help` 中显示的是 `1s to 30s`，但实际可接受的最大值是 29。

`-w` 的完整用法与各平台说明见[查询平台](04-platforms.md)，`--redis`、
`--cache-ttl`、`--no-cache` 见[缓存池](05-cache.md)。

## 环境变量

| 变量 | 用途 | 未设置时 |
|---|---|---|
| `PROXY` | 下载预删除列表时前置到地址前的代理前缀 | 直连 |
| `CDN` | 列表下载的 CDN 前缀，逗号分隔，等价于 `--cdn` | 不使用 CDN |
| `REDIS_URL` | 缓存池的 Redis / Valkey 连接地址 | 使用进程内存 |
| `TENCENT_SECRET_ID` / `TENCENT_SECRET_KEY` | `tencent` 平台的 API 密钥 | `tencent` 不参与查询 |
| `ALIYUN_ACCESS_KEY_ID` / `ALIYUN_ACCESS_KEY_SECRET` | `aliyun` 平台的 AccessKey | `aliyun` 不参与查询 |
| `PUSHDEER_TOKEN` | PushDeer 推送 | 不推送 |
| `LARK_TOKEN` / `LARK_SECRET` | Lark 推送，两者都要设置 | 不推送 |
| `XDG_CACHE_HOME` | `rdap` 引导文件缓存所在目录的父目录 | `~/.cache` |

`PROXY` 的值会直接拼在列表下载地址之前，例如
`PROXY=https://example.com/` 时实际请求
`https://example.com/https://www.cnnic.cn/...`。

!!! note "列表下载失败时"

    连接失败、超时、下到一半断开，或状态码不是 200，都会在间隔 10 秒后重试，
    最多重试 5 次；每次重试换用来源站点域名解析到的下一个地址——某个节点
    拒绝服务时，另一个节点往往仍然可用。每次失败都在标准错误提示进度；
    全部失败则以退出码 1 结束。

!!! note "--cdn 与 PROXY 的区别"

    `--cdn`（或环境变量 `CDN`）不影响直连请求：直连的尝试全部失败后，才依次
    改经各 CDN 前缀下载，例如 `--cdn https://filetas.asfd.cn/` 会请求
    `https://filetas.asfd.cn/https://www.cnnic.cn/...`。`PROXY` 则是把前缀
    拼在所有列表请求之前；设置了 `PROXY` 时 `--cdn` 不生效。

## 示例

=== "查 .top，只用免密钥平台"

    ```bash
    predeldomain -s top -l 3 -m 1 -w rdap,westxyz,zzidc,whois -o
    ```

    四个平台各占一个线程并发查询；某个平台失败的域名由其它平台接手。

=== "查 .cn"

    ```bash
    predeldomain -s cn -l 3 -w qcloud,westxyz,zzidc,whois
    ```

    `.cn` 没有 RDAP 服务，`rdap` 会被跳过；`qcloud` 不支持 `.top` 但支持
    `.cn`。

=== "批量查 4 位纯字母的 .cn"

    ```bash
    predeldomain -s cn -l 4 -m 3 -w qcloud,westxyz,zzidc -d 1 -o
    ```

    `-l 4 -m 3` 筛出长度不超过 4 的纯字母域名。更短的组合极少出现在删除
    列表里，所以基本就是 4 位的；真有更短的也会一并包含。实测 1600 多个
    候选用这三个免密钥平台并发查询，约 10 分钟完成。

    - 不带 `whois`：一次查上千个域名时，它很容易被 CNNIC 限流。
    - `-d 1` 把每个平台的请求间隔从默认的 3 秒缩短到 1 秒。平台限流时
      程序会自动退避，域名不会丢。
    - `-o` 只影响标准输出：逐个打印结论与判定平台，想留档就把它重定向到
      文件。今日可注册的域名照常写进结果文件。

    CNNIC 的今日删除列表每天更新一次，首行注明生成时间。在它更新之前
    运行，查到的是前一天的列表。

=== "不查询，只看来源列表"

    ```bash
    predeldomain -s cn -l 4
    ```

    `-w` 留空：不发起任何查询，今日列表就是来源列表中符合筛选条件的全部
    域名。

=== "使用 Redis 缓存池"

    ```bash
    export REDIS_URL="redis://127.0.0.1:6379/0"
    predeldomain -s top -w rdap,whois

    # 或用命令行参数（优先于环境变量）
    predeldomain -s top -w rdap,whois --redis "redis://127.0.0.1:6379/0"
    ```

=== "接入云厂商官方 API"

    ```bash
    export TENCENT_SECRET_ID="AKID..."
    export TENCENT_SECRET_KEY="..."
    export ALIYUN_ACCESS_KEY_ID="LTAI..."
    export ALIYUN_ACCESS_KEY_SECRET="..."
    predeldomain -s top -w tencent,aliyun,rdap
    ```

    未配置凭据的平台自动跳过并提示，不影响其它平台。

=== "保存为 JSON"

    ```bash
    predeldomain -s top -w rdap -t json
    ```

    结果写入 `top_<日期>_json.log`，结构为四段数组：
    `[早期, 今日, 明日, 后期]`，各段内是去掉后缀的域名主体。

## 退出码

| 退出码 | 含义 |
|---|---|
| `0` | 正常结束。**有域名被判定为查询失败时也是 0**，失败情况只体现在统计里 |
| `1` | 运行错误：未登记的平台名、没有可用平台、Redis / Valkey 连不上、列表下载失败等 |
| `2` | 命令行参数不合法 |
| `130` | 用户中断（Ctrl-C） |

## 输出约定

- **标准输出**：只有 `-o` 开启时才有内容，每个域名一行
    `{域名} is available: {True/False} (via {平台})`。适合重定向后另作处理。
- **标准错误**：跳过的平台、被停用的平台、单个平台的查询失败、查询失败的
    域名清单，以及结束时的统计行。进度与诊断信息都在这里，不污染标准输出。
- **结果文件**：写在运行时所在目录，命名规则见
    [快速开始](02-getting-started.md)的「查看结果」一节。
