# 构建上下文是本仓库根（含 src/、scripts/ 与 pyproject.toml）。
# 本文件全部使用官方源（apk/pip 均为国际默认），供 CI 与上线构建；
# 中国网络环境请用 docker/CN.Dockerfile（apk/pip 全量国内镜像源），二者除
# 镜像源配置外完全一致。
#
# 运行阶段需要两样运行时依赖：系统 whois 命令（whois 查询平台通过子进程
# 调用它）与 redis extra（缓存池连接 Redis / Valkey）。

# ---- builder：构建 wheel ----
FROM python:3.15-alpine AS builder

WORKDIR /build

# 先装构建工具：依赖层可缓存，源码变更时不重新下载
RUN pip install --upgrade pip build

COPY . .

RUN python -m build --wheel

# ---- 运行阶段 ----
FROM python:3.15-alpine
LABEL maintainer="Jetsung Chan<i@jetsung.com>"

WORKDIR /app

COPY --from=builder /build/dist /app

# whois 命令供 whois 查询平台使用；redis extra 供缓存池使用
RUN apk add --no-cache whois \
    && WHEEL="$(ls /app/*.whl)" \
    && pip install "${WHEEL}[redis]" \
    && rm -rf /var/cache/apk/*

ENTRYPOINT ["predeldomain"]

CMD ["--help"]
