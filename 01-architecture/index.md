# 架构设计

predeldomain 是单进程 Python 命令行工具，核心分层为 **列表来源（Provider）→ 缓存池（Pool）→ 调度器（Query）→ 查询平台（Platform）**，由 `app/entry.py` 编排。所有状态都在进程内或 Redis / Valkey 中，不依赖数据库与常驻服务。

## 数据流

```
flowchart LR
    SRC[CNNIC / nic.top<br>预删除列表] -->|下载 · 筛选| P[Provider<br>四类归档]
    P -->|今日候选| S[Scheduler<br>预查结果池]
    S -->|命中| R[(结果池)]
    S -->|未命中| Q[(待查池)]
    Q --> W1[Worker · qcloud]
    Q --> W2[Worker · westxyz]
    Q --> W3[Worker · rdap]
    W1 -->|结论| R
    W2 -->|结论| R
    W3 -->|结论| R
    W1 -->|失败回池| Q
    W2 -->|失败回池| Q
    W3 -->|失败回池| Q
    R -->|可注册| OUT[落盘 · 通知]
```

## 一次运行的步骤

1. **解析参数**：`-w` 按逗号拆成平台名列表。
2. **筛选平台**：未登记的名字直接报错退出；不支持所查后缀或缺少凭据的平台 跳过并在标准错误提示；一个可用平台都不剩则报错退出。这一步在下载列表之前 完成，配置问题尽早暴露。
3. **建立缓存池**：给出 Redis / Valkey 地址时在此连接，连不上即报错退出， 不悄悄退回内存。
4. **下载并筛选列表**：`Provider` 拉取预删除列表，按长度与字符模式筛选， 归档为四类。下载失败时隔 10 秒重试（最多 5 次）并换用解析到的其它地址， 见 [配置参考](<https://predeldomain.gcli.cn/03-configuration/index.md>)。
5. **调度查询**：先查结果池，命中直接采用；未命中的进入待查池，为每个可用 平台启动一个线程。
6. **收尾**：所有线程结束后，仍留在待查池的域名判定为查询失败，汇总统计。
7. **回填与输出**：今日列表只保留「可注册」的域名并保持排序，落盘并发送通知。

`-w` 留空时跳过第 2（除解析外）、3、5、6 步，今日列表就是来源列表中符合 筛选条件的全部域名。

## 模块划分（src/predeldomain/）

| 模块 | 职责 |
| --- | --- |
| `__init__.py` | 入口：命令行参数定义、`main()`、异常到退出码的转换 |
| `app/entry.py` | 编排；平台可用性筛选；日志与可注册结果文件写出 |
| `provider/provider.py` | 列表来源基类：下载、字符模式筛选、四类归档接口 |
| `provider/provider_cn.py` | `.cn`：CNNIC 三个 TXT 列表 |
| `provider/provider_top.py` | `.top`：nic.top 释放列表（CSV，GBK 编码），按释放时间分类 |
| `platform/base.py` | 平台契约：`Verdict`、`PlatformError` 及四个子类、`Platform` 抽象基类 |
| `platform/http.py` | HTTP 平台公共部分：每实例一个 `Session`、超时、状态码到失败分类的映射 |
| `platform/registry.py` | 平台名到类的登记表，`list_platforms()` 即命令行帮助里的名字 |
| `platform/*.py` | 各平台实现：「响应 → 结论」为不联网的纯函数，发请求的部分尽量薄 |
| `pool/base.py` | 池接口：`DomainQueue`（待查）、`ResultStore`（结果）、`ClaimState` |
| `pool/memory.py` | 进程内存实现；程序结束后不保留 |
| `pool/redis_pool.py` | Redis / Valkey 实现；客户端惰性导入 |
| `query/worker.py` | 平台线程：领取 → 等够间隔 → 查询 → 回报；退避与停用 |
| `query/scheduler.py` | 预查结果池、重建待查池、启动线程、收尾与统计 |
| `utils/enum.py` | 字符模式枚举 `Mode` |

## 查询结论：三态而非布尔

平台对一次查询只给出两种确定结论，查询本身失败则抛异常：

| 结果 | 表达方式 | 含义 |
| --- | --- | --- |
| 可注册 | `Verdict.AVAILABLE` | 平台确认域名当前未被注册 |
| 不可注册 | `Verdict.UNAVAILABLE` | 已注册、暂停注册、黑名单、预登记等 |
| 查询失败 | 抛 `PlatformError` 子类 | 平台没能取得注册状态 |

**「查询失败」绝不折叠成「不可注册」**。旧实现把任何异常都当作不可注册， 一次网络抖动就会让一个可注册的域名从今日列表里消失。

失败按原因分为四类，调度器据此区别对待：

| 异常 | 原因 | 调度器的处理 |
| --- | --- | --- |
| `TransientError` | 瞬时错误：超时、连接失败、HTTP 5xx、业务侧查询失败 | 回池，继续 |
| `RateLimitedError` | 被限流：HTTP 429、限流文案 | 回池并退避 |
| `ConfigError` | 凭据或配置错误：HTTP 401 / 403、密钥被拒、缺少系统命令 | 回池并停用该平台 |
| `ParseError` | 响应无法解析：不含任何已知的状态标志 | 回池，继续 |

## 调度机制（query/）

### 一线程一平台

调度器为每个可用平台启动一个 `Worker` 线程，线程数恒等于可用平台数。同一 平台的全部请求都在它自己的线程内串行发出，因此**同一平台永远不会被并发 请求**，平台之间则并发。每个 `Worker` 独享一个 `requests.Session`，无需加锁。

### 原子领取

`DomainQueue.claim(platform)` 在同一把锁内完成「读—改—写」，返回三种状态：

| 状态 | 含义 | Worker 的动作 |
| --- | --- | --- |
| `CLAIMED` | 领到一个该平台尚未尝试过的域名 | 查询它 |
| `BLOCKED` | 暂无可领的域名，但**仍有域名在途** | 等待池状态变化后重试 |
| `DONE` | 无可领的域名，且**没有域名在途** | 退出 |

「无可领取」与「在途数为零」必须在同一把锁内一起判断。若分两次读取，会出现 这样的竞态：线程 A 判定无可领取 → 线程 B 领走域名并立刻失败回池 → A 读到 在途数为零于是退出；此后这个域名只差 A 没试过，却再无线程会领取它，程序 一直等待。

### 失败回池

- 查询失败时 `release(domain, platform)`：记下「该平台已在此域名上失败」， 域名回到待查池。
- `claim` 会跳过已在当前平台上失败过的域名，因此**同一平台不会重复查询同一 域名**，回池的域名只会被其它平台接手。
- 得出结论时 `complete(domain, verdict, platform)`：写入结果池，域名从待查池 移除，不再出现。
- 域名已在**所有**参与的平台上失败后，没有任何线程能再领取它，收尾时判定 为「查询失败」并从待查池移除，不再重试。

### 限速

每个平台线程相邻两次请求的间隔不小于 `max(--delay, 平台声明的最小间隔)`。 首次请求不等待；之后只补足剩余间隔，查询本身耗费的时间计入间隔。

### 退避与停用

| 触发 | 处理 |
| --- | --- |
| 被限流 | 指数退避：首次 30 秒，逐次翻倍，上限 15 分钟；期间不领取新域名 |
| 连续 5 次被限流 | 停用该平台（本次运行内不再领取） |
| 凭据或配置错误 | 不退避，立即停用该平台 |

被停用的平台在标准错误给出提示，它因停用原因失败的域名回池，仍可被其它平台 领取；只要还有一个平台在跑，运行继续。

### 终止条件

每个 Worker 领取得到 `DONE` 即退出。等待不会死锁：在途的查询必然返回（所有 平台请求都有超时上限），返回时的 `complete` / `release` 会唤醒等待者。主线程 等待全部线程结束后，把待查池中残留的域名统一记为查询失败。

## 列表来源（provider/）

### .cn

CNNIC 公开的三份纯文本列表，每行形如 `[abc.cn]`：

| 文件 | 地址 | 归档为 |
| --- | --- | --- |
| `1todayDel.txt` | [https://www.cnnic.cn/NMediaFile/domain\_list/1todayDel.txt](<https://www.cnnic.cn/NMediaFile/domain_list/1todayDel.txt>) | 今日 |
| `future1todayDel.txt` | [https://www.cnnic.cn/NMediaFile/domain\_list/future1todayDel.txt](<https://www.cnnic.cn/NMediaFile/domain_list/future1todayDel.txt>) | 明日 |
| `future2todayDel.txt` | [https://www.cnnic.cn/NMediaFile/domain\_list/future2todayDel.txt](<https://www.cnnic.cn/NMediaFile/domain_list/future2todayDel.txt>) | 后期 |

「早期」恒为空。今日列表不做时间判断：文件里出现的都算今日。

**刷新时间**（均为北京时间）：每份文件首行内嵌 `==…DeleteList.txt Create at <时间戳>==`，这是**创建时间**；HTTP `Last-Modified` 响应头是**发布时间**。2027-01-01 实测：三份文件依次创建于 05:52:20、05:52:23、 05:52:26，`Last-Modified` 统一为 05:52:26——生成后立即发布、一次性上架。即每天 凌晨 05:52 左右创建并发布当日新批次，此后抓取即最新数据。这是单日样本，时段 稳定性尚未经多日观测验证。

### .top

nic.top 的释放列表 [https://www.nic.top/upload/top/dellist.csv](<https://www.nic.top/upload/top/dellist.csv>)（`dellist.csv`， GBK 编码，两列：域名、释放日期时间，**北京时间**）。释放批次固定在每天 02:00， 程序按释放时间与当前时间分类：

| 释放时间 | 归档为 |
| --- | --- |
| 早于今天 | 早期 |
| 今天，且时刻不晚于现在 | 今日 |
| 今天，但时刻晚于现在 | 跳过（尚未释放） |
| 明天 | 明日 |
| 晚于明天 | 后期 |

**刷新时间**：判断方式与 .cn 不同——文件内没有生成时间戳，且站点经阿里云 CDN 分发（`Last-Modified` 可能反映缓存版本），因此需要两步：

1. **源站文件时间**：加随机查询参数绕开 CDN 缓存（响应头 `x-cache: MISS` 即 回源成功），看回源后的 `Last-Modified`。2027-01-01 实测：源站文件仍是 2026-12-31 15:13（北京时间）的版本，与 CDN 缓存版本字节级一致——当天 （元旦）并未刷新。
2. **内容数据窗口**：统计「释放日期」列的日期分布，间接印证文件版本。实测 52.3 万条覆盖 2026-12-18 → 2027-01-17 共 31 天、连续无缺口，时刻全部为 UTC+8 的 2:00——那是注册局**批量释放域名**的时刻，不是列表文件的刷新时间。

单个样本推不出更新规律：昨日（12-31）的文件更新于 15:13，而今日截至 16:15 仍是旧版，说明没有固定的凌晨更新，节假日可能停更。要确认规律需多日采样 `Last-Modified` 与日期窗口。

> [!NOTE]
>
> **时区**
>
> 分类用的是运行环境的本地时间，而列表里的时间是北京时间。容器默认 UTC， 会让「今日」的判定与结果文件名偏差 8 小时；在容器里请设置 `TZ=Asia/Shanghai`，详见[快速开始](<https://predeldomain.gcli.cn/02-getting-started/index.md#docker>)。

## 结果池与待查池

两种池的语义、内存与 Redis 两种实现、键设计与续查行为见 [缓存池](<https://predeldomain.gcli.cn/05-cache/index.md>)。设计要点：命中判断放在入池之前，调度器只处理真正要查 的域名，Worker 里没有缓存分支；查询失败的结论不写入结果池。

## 新增一个查询平台

在 `platform/` 下新建模块，实现 `Platform` 的 `check()`，把「响应 → 结论」 写成不联网的纯函数，再到 `registry.py` 登记一行。平台通过类属性声明自己： `name`（命令行用的名字）、`supported_suffixes`（支持的后缀，`None` 表示不限）、 `required_env`（凭据环境变量，为空表示无需凭据）、`min_interval`（最小请求 间隔）。调度器、缓存池与命令行都不需要改动。详见 [本地开发](<https://predeldomain.gcli.cn/06-development/index.md>)的「新增查询平台」一节。
