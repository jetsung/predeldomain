# 中国网络环境专用构建文件：apk 换清华镜像，pip 走阿里云 PyPI。配置只
# 写入 builder 层与构建命令，最终运行镜像不含任何镜像源或代理配置。国际/
# 上线构建请用 docker/Dockerfile（官方源），二者除镜像源配置外完全一致：
#
#   docker build -f docker/CN.Dockerfile -t predeldomain:dev .   # 中国网络环境
#   docker build -f docker/Dockerfile    -t predeldomain:dev .   # 国际/上线构建
#
# 运行阶段需要两样运行时依赖：系统 whois 命令（whois 查询平台通过子进程
# 调用它）与 redis extra（缓存池连接 Redis / Valkey）。

# ---- builder：构建 wheel ----
FROM python:3.15-alpine AS builder

WORKDIR /build

# pip 走阿里云 PyPI 安装构建工具；依赖层可缓存，源码变更时不重新下载
RUN pip install --upgrade pip build \
    -i https://mirrors.aliyun.com/pypi/simple/

COPY . .

RUN python -m build --wheel

# ---- 运行阶段 ----
FROM python:3.15-alpine
LABEL maintainer="Jetsung Chan<i@jetsung.com>"

WORKDIR /app

COPY --from=builder /build/dist /app

# whois 命令供 whois 查询平台使用；redis extra 供缓存池使用。
# apk 临时换清华镜像，装完即改回官方源：镜像源配置不留在运行镜像里。
RUN sed -i 's|dl-cdn.alpinelinux.org|mirrors.tuna.tsinghua.edu.cn|g' /etc/apk/repositories \
    && apk add --no-cache whois \
    && sed -i 's|mirrors.tuna.tsinghua.edu.cn|dl-cdn.alpinelinux.org|g' /etc/apk/repositories \
    && rm -rf /var/cache/apk/* \
    && WHEEL="$(ls /app/*.whl)" \
    && pip install "${WHEEL}[redis]" \
        -i https://mirrors.aliyun.com/pypi/simple/

ENTRYPOINT ["predeldomain"]

CMD ["--help"]
