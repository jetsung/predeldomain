# 查询平台

predeldomain 内置 12 个查询平台，分三类：**注册商 / 注册局网页接口**（免密钥，
零配置）、**标准协议**（WHOIS / RDAP）、**云厂商官方 API**（需密钥，最稳定）。
用 `-w` 指定一个或多个，逗号分隔；每个平台独占一个线程，平台之间并发。

## 平台总览

| 平台 | 类型 | 支持后缀 | 凭据 | 判定依据 |
|---|---|---|---|---|
| `qcloud` | 腾讯云网页接口 | 仅 `.cn` | 无 | 响应中的 `code` 与提示文案 |
| `westxyz` | 西部数码网页接口 | 不限 | 无 | 响应中的 `code` 与注册日期 |
| `zzidc` | 景安网络网页接口 | 不限 | 无 | 响应中的 `val` 字段 |
| `nic` | nic.top 注册局接口 | 仅 `.top` | 无 | 响应文案 |
| `whois` | WHOIS 标准协议 | 不限 | 无 | 系统 `whois` 命令的输出 |
| `rdap` | RDAP 标准协议 | 有 RDAP 服务的后缀 | 无 | HTTP 状态码 |
| `tencent` | 腾讯云官方 API `CheckDomain` | 不限 | `TENCENT_SECRET_ID` / `TENCENT_SECRET_KEY` | 响应中的 `Available` |
| `aliyun` | 阿里云官方 API `CheckDomain` | 不限 | `ALIYUN_ACCESS_KEY_ID` / `ALIYUN_ACCESS_KEY_SECRET` | 响应中的 `Avail` |
| `guokeyun` | 国科云 `checkDomain` 接口 | 仅 `.cn` | 无 | 响应中的 `data.result` 布尔值 |
| `guokeyun_whois` | 国科云 whois 接口（备用渠道） | 仅 `.cn` | 无 | whois 信息是否为 `No matching record` |
| `apm` | APM 网页接口（`whois.apm.cn`） | `.cn` / `.top` | 无 | 响应中的 `record.available` 布尔值 |
| `4cn` | 四麦/数麦 whois 接口（`whois.4.cn`） | `.cn` / `.top` | 无 | 响应中的 `data.flag`（`meta_data` 兜底） |

所有平台请求都带超时（`--timeout`，默认 15 秒）。平台只给出**确定的结论**
（可注册 / 不可注册）；没拿到注册状态就是「查询失败」，域名回池由其它平台
接手，详见[架构设计](01-architecture.md)。

## 各平台说明

=== "qcloud"

    腾讯云 whois 页面背后的接口（`dnspod.cloud.tencent.com`），免密钥。

    - **仅支持 `.cn`**：实测该接口对 `.top` 一律返回
      `FailedOperation.GetWhoisInfoFailed`，对已注册域名也是如此，因此平台只
      声明 `.cn`；查 `.top` 时自动跳过并提示。
    - 未注册时响应 `code` 为 `FailedOperation.DomainNotRegisterFailed` 且提示
      「域名未注册」；已注册时 `code` 为 `0` 并附带 whois 信息。

=== "westxyz"

    西部数码（`west.xyz`）的 whois 查询接口，免密钥。

    - 响应 `code` 为 `100` 且注册日期为空：可注册；`code` 为 `200` 且有注册
      日期：不可注册。
    - 其它 `code`（如 `500`「请重试」）无法与真正的错误区分，归为查询失败。

=== "zzidc"

    景安网络（`zzidc.com`）的域名查询接口，免密钥。

    - 响应中 `val` 为 `1`：可注册；`2`：不可注册；其它取值归为查询失败。

=== "nic"

    `.top` 注册局 nic.top 的查询接口，免密钥，**仅支持 `.top`**。

    !!! warning "每 IP 每小时 5 次"

        该接口限制每个 IP 每小时最多查询 5 次，超出后返回「查询过于频繁」。
        平台为此声明了 **12 分钟**的最小请求间隔，被限流时会退避。这意味着
        只要用 `nic` 查 3 个以上域名，整次运行至少持续 12 分钟——**不建议
        单独使用**，批量查询请与 `rdap` 等平台组合，由它们承担主要查询量。

    - 接口要求提交**不带后缀的域名主体**（查 `abc.top` 时提交 `abc`）。
    - 「查询过于频繁」归为被限流，而不是不可注册。

=== "whois"

    标准 WHOIS 协议，依赖 Python 的 `whois` 库，而该库通过子进程调用
    **系统 `whois` 命令**。

    - 系统中没有该命令时归为配置错误并提示安装，不会把域名误判为不可注册。
      官方镜像已内置；Debian / Ubuntu 用 `apt install whois`。
    - 注册局 whois 服务器普遍限制查询频率（如 CNNIC 返回
      `Queried interval is too short`）。被限流时归为「被限流」并退避，同样
      **不会**误判为可注册。批量查 `.cn` 时容易触发，建议与其它平台组合。

=== "rdap"

    [RDAP](https://about.rdap.org/) 标准协议，用 HTTP 状态码判定，无需密钥。

    - 注册局 RDAP 返回 `200`：不可注册；`404`：可注册；`429`：被限流；
      其它状态归为瞬时错误。
    - **只支持在 IANA 登记了 RDAP 服务的后缀**。目前 `.top` 有
      （`rdap.zdnsgtld.com`），`.cn` 没有，查 `.cn` 时自动跳过。
    - 后缀到 RDAP 服务的映射来自 IANA 引导文件，启动时按三级回退取得：
      下载 `data.iana.org/rdap/dns.json` → 本地缓存
      `~/.cache/predeldomain/rdap-dns.json` → 内置的最低限度映射（仅 `.top`）。
      走到后两级时在标准错误告警。

=== "tencent"

    腾讯云官方 API [`CheckDomain`](https://cloud.tencent.com/document/product/242/38894)
    （TC3-HMAC-SHA256 签名，不依赖云厂商 SDK）。

    ```bash
    export TENCENT_SECRET_ID="AKID..."
    export TENCENT_SECRET_KEY="..."
    ```

    - 密钥在「访问管理 → API 密钥管理」创建；建议使用子账号并只授予域名
      查询权限。
    - 响应 `Available` 为 `true`：可注册；`false`：不可注册。
    - 接口频率限制 10 次 / 秒，远高于 `--delay` 的默认间隔。
    - **溢价词域名**：程序未传 `Period` 参数，按官方文档此时无法查询溢价词
      域名，会以业务错误回池，由其它平台接手。

=== "guokeyun"

    国科云（`www.guokeyun.com`）的域名查询接口，免密钥。

    - **仅支持 `.cn`**：实测样本只有 `.cn`，其它后缀未验证，平台只声明 `.cn`；
      查其它后缀时自动跳过并提示。
    - 响应 `status` 为 `200` 且 `data.result` 为 `true`：可注册；`false`：
      不可注册（`data.reason` 为「Domain Exist」等）。
    - `status` 不为 `200` 归为瞬时错误回池；响应缺少已知标志归为解析失败。

=== "guokeyun_whois"

    国科云（`www.guokeyun.com`）的 whois 查询接口，免密钥，与 `guokeyun`
    同站点，作为**备用渠道**保留。

    - **仅支持 `.cn`**：实测样本只有 `.cn`，其它后缀未验证，平台只声明 `.cn`。
    - whois 信息含 `No matching record`：可注册；含 `Domain Name:`：
      不可注册。
    - 日常查询用 `guokeyun`（`checkDomain`）即可；该接口在其被限流或改版时
      登记启用，互为兜底。

=== "apm"

    APM（`whois.apm.cn`）的域名查询接口，免密钥。

    - **支持 `.cn` 与 `.top`**：实测（2027-01-01）两种后缀的已注册与未注册
      样本均验证可用（`.top` 数据源为 `whois.nic.top`），响应结构一致；其它
      后缀未验证，平台只声明 `.cn` / `.top`，查其它后缀时自动跳过并提示。
    - 响应 `ok` 为 `true` 且 `record.available` 为 `true`：可注册；`false`：
      不可注册。`ok` 不为 `true` 归为瞬时错误回池；响应缺少已知标志归为
      解析失败。
    - **数据源降级不影响判定**：接口内部先查 CNNIC whois，返回不完整时自动
      降级到备用数据源（如 `4.cn`）并在 `record.errors` 记录降级原因——只要
      `record.available` 是布尔值就以其为准，不视为查询失败。
    - 响应还附带注册信息（注册商、到期时间等）与 `quota` 用量字段，程序只
      取 `available` 结论，其余不参与判定。

    !!! warning "配额每天 20 次"

        实测响应带 `quota` 字段（`used` / `limit`），**匿名额度每天 20 次、
        次日重置**，登录或授权后可提升。耗尽时返回 HTTP 429 与
        `code: "quota"`（「今日查询额度已用完」），程序归为「被限流」，
        域名回池由其它平台接手，不会误判结论。

        批量查询会在用满 20 次后很快触发「连续 5 次被限流 → 平台停用」，
        之后该批域名全部由其它平台接手。平台定位为**补充渠道**：请与免配额
        平台组合使用，勿单独承担批量查询。

=== "4cn"

    四麦/数麦（`whois.4.cn`）的 whois 查询接口，免密钥、**免 cookie**
    （实测匿名 POST 成功，浏览器会话 cookie 非必需）。

    - **支持 `.cn` 与 `.top`**：实测（2027-01-01）两种后缀的已注册与未注册
      样本均验证可用，响应结构一致；其它后缀未验证，平台只声明 `.cn` /
      `.top`，查其它后缀时自动跳过并提示。
    - 判定以 `data.flag` 为主：`"0"` 可注册、`"1"` 不可注册。`flag` 异常时
      回退 `data.meta_data` 文案兜底（`No matching record` / `does not exist`
      → 可注册，`Domain Name:` → 不可注册），避免把确定结论误判为解析失败。
    - `retcode` 不为 `0`（实测参数错误为 `801`）归为瞬时错误回池；响应缺少
      已知标志归为解析失败。`data` 中的注册信息（持有人、注册商、到期时间）
      不参与判定。
    - **与 `apm` 降级数据源同源**：`apm` 降级到 `4.cn` 时 `parser` 同为
      `Duomai_Domain_Whois_Parser_Default`，是同一运营方（数麦/Duomai）的
      whois 服务；若其整体故障，两渠道同时失效，仍有其它渠道兜底。
    - 未观察到配额或限流字段，请求间隔由 `--delay` 控制。

=== "aliyun"

    阿里云官方 API [`CheckDomain`](https://help.aliyun.com/zh/dws/developer-reference/api-domain-2018-01-29-checkdomain)
    （RPC 风格 HMAC-SHA1 签名，不依赖云厂商 SDK）。

    ```bash
    export ALIYUN_ACCESS_KEY_ID="LTAI..."
    export ALIYUN_ACCESS_KEY_SECRET="..."
    ```

    - 建议为 RAM 用户创建 AccessKey，并授予 `domain:QueryDomain` 权限。
    - 接口频率限制：同一账号 10 QPS。
    - `Avail` 字段有多个取值，程序按是否「能直接注册」归类：

      | `Avail` | 含义 | 程序归类 |
      |---|---|---|
      | `1` | 可注册 | 可注册 |
      | `0` | 不可注册 | 不可注册 |
      | `3` | 预登记 | 不可注册 |
      | `4` | 可删除预订 | 不可注册 |
      | `-2` | 暂停注册 | 不可注册 |
      | `-3` | 黑名单 | 不可注册 |
      | `-1` | 异常 | 查询失败（回池） |

      预登记与可删除预订的域名其实可以通过特定途径获得，但不是「直接注册」，
      因此不出现在今日列表。

## 平台被跳过或停用时

以下情况平台不参与查询，并在标准错误给出提示；只要还有一个平台可用，运行
继续；一个都不剩则报错退出（退出码 1）。

| 情况 | 例子 |
|---|---|
| 平台名未登记 | `-w isp` |
| 不支持所查后缀 | `-s cn -w nic`、`-s top -w qcloud` |
| 缺少凭据 | 设置了 `-w tencent` 但没有 `TENCENT_SECRET_ID` |
| 运行中凭据被拒 | 密钥失效：平台立即停用，其域名回池 |
| 连续 5 次被限流 | 平台停用，其域名回池 |

## 组合建议

```bash
# .cn：八个免密钥平台，覆盖全部候选
predeldomain -s cn -w qcloud,westxyz,zzidc,guokeyun,guokeyun_whois,apm,4cn,whois

# .top：rdap 是注册局官方数据，配合网页接口兜底
predeldomain -s top -w rdap,westxyz,zzidc,apm,4cn,whois

# 有云厂商密钥时加上官方 API，稳定性最好
predeldomain -s top -w tencent,aliyun,rdap,whois
```

- **至少给两个平台**：单个平台一旦超时或限流，域名就会被判为查询失败而排除。
- **不要把 `nic` 当主力**：每 IP 每小时 5 次的限制使它只能做补充。
- **`apm` 同理**：每天 20 次配额（匿名）使它只适合小批量或兜底。
- **批量查 `.cn` 时 `whois` 容易被 CNNIC 限流**，有其它平台兜底时无妨。

## 排查平台问题

`scripts/probe_platform.py` 对指定平台发起一次真实查询，打印结论或失败原因，
用于接入新站点后的验证与平台失效时的排查：

```bash
python scripts/probe_platform.py qcloud baiducn.cn
# 结论: 不可注册
# 平台: qcloud
# 域名: baiducn.cn

python scripts/probe_platform.py nosuch x.cn      # 未登记的名字：列出全部可用平台
python scripts/probe_platform.py tencent x.top    # 缺少凭据：提示需要的环境变量
```

## 新增平台

在 `platform/` 下新增一个模块并在登记表注册一行即可，调度器、缓存池与
命令行都不需要改动，步骤见[本地开发](06-development.md)的「新增查询平台」一节。
