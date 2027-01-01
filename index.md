# predeldomain

predeldomain 是预删除域名查询工具：每日获取 `.cn`、`.top` 即将释放的域名 列表，按长度与字符模式筛选后，通过多个查询平台并发确认哪些域名**现在可以 注册**，结果保存到本地并推送通知。单进程命令行工具，不依赖数据库或常驻服务。

## 能力一览

- **预删除列表获取**：`.cn` 取自 CNNIC 公开的每日删除列表，`.top` 取自注册局 nic.top 的释放列表；按「早期 / 今日 / 明日 / 后期」四类归档。
- **筛选**：按域名主体长度（1–10）与字符模式（数字 + 字母 / 纯数字 / 纯字母） 过滤，只保留你关心的短域名。
- **多平台并发查询**：内置 10 个查询平台，覆盖注册商网页接口、WHOIS / RDAP 标准协议与云厂商官方 API；每个平台独占一个线程串行请求，平台之间并发。
- **失败回池**：某平台查询失败的域名放回待查池，由其它尚未尝试过的平台接手； 同一平台不重复查询同一域名；全部平台失败才判定为查询失败。
- **限流保护**：平台各自声明最小请求间隔；被限流时指数退避，凭据失效时直接 停用该平台，其余平台照常工作。
- **缓存池**：待查池与结果池。未配置时使用进程内存；配置 Redis / Valkey 后 中断可续查，有效期内的结论直接复用。
- **结果输出**：text / json 两种格式落盘；可注册结果另存为独立结果文件，供外部脚本读取推送。
- **容器化**：官方镜像内置系统 `whois` 命令与 Redis 客户端，多架构 （amd64 / arm64），提供国内镜像源构建文件。

## 阅读路径

| 我想…… | 看这里 |
| --- | --- |
| 尽快跑起来 | [快速开始](<https://predeldomain.gcli.cn/02-getting-started/index.md>) |
| 查命令行参数与环境变量 | [配置参考](<https://predeldomain.gcli.cn/03-configuration/index.md>) |
| 了解各查询平台的能力与限制 | [查询平台](<https://predeldomain.gcli.cn/04-platforms/index.md>) |
| 用 Redis 缓存、中断后续查 | [缓存池](<https://predeldomain.gcli.cn/05-cache/index.md>) |
| 本地开发、构建、写文档 | [本地开发](<https://predeldomain.gcli.cn/06-development/index.md>) |
| 了解代码结构与调度机制 | [架构设计](<https://predeldomain.gcli.cn/01-architecture/index.md>) |
