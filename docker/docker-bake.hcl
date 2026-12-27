## https://docs.docker.com/build/bake/
## https://docs.docker.com/reference/cli/docker/buildx/bake/#set
## https://github.com/crazy-max/buildx#remote-with-local
## https://github.com/docker/metadata-action

## 用法（在本文件所在目录执行，或用 -f docker/docker-bake.hcl）：
##   docker buildx bake --print           # 查看全部目标
##   docker buildx bake default           # 官方源，构建 predeldomain:local
##   docker buildx bake local-cn          # 国内镜像源，构建 predeldomain:local

## Special target: https://github.com/docker/metadata-action#bake-definition
target "docker-metadata-action" {}

target "_image" {
    inherits = ["docker-metadata-action"]
}

target "_common" {
    labels = {
        "org.opencontainers.image.source" = "https://git.jetsung.com/jetsung/predeldomain"
        "org.opencontainers.image.documentation" = "https://git.jetsung.com/jetsung/predeldomain"
        "org.opencontainers.image.authors" = "Jetsung Chan<i@jetsung.com>"
    }
    context = "."
    dockerfile = "docker/Dockerfile"
    platforms = ["linux/amd64"]
}

target "default" {
    inherits = ["_common"]
    tags = [
      "predeldomain:local",
    ]
}

## 中国网络环境：与 default 除构建文件外完全一致
target "local-cn" {
    inherits = ["_common"]
    dockerfile = "docker/CN.Dockerfile"
    tags = [
      "predeldomain:local",
    ]
}

group "dev" {
  targets = ["dev-amd64", "dev-arm64"]
}

target "dev" {
    inherits = ["_common", "_image"]
}

target "dev-amd64" {
    inherits = ["_common", "_image"]
    platforms = ["linux/amd64"]
}

target "dev-arm64" {
    inherits = ["_common", "_image"]
    platforms = ["linux/arm64"]
}

group "release" {
  targets = ["release"]
}

target "release" {
    inherits = ["_common", "_image"]
    platforms = ["linux/amd64","linux/arm64"]
}
