# Docker Desktop 本地运行

[返回首页](../README.md) · [Windows 原生版](LOCAL_SETUP.md) · [数据备份](BACKUP_AND_RESTORE.md)

使用 Docker Desktop 的 Linux 容器和 Compose v2。以下示例在项目根目录的 Windows PowerShell 运行。Dockerfile 在镜像内安装 Python、Node 和 Rust 构建依赖，本机无需另装这三套工具链。

## 首次运行

```powershell
# 确认 Docker 和 Compose 可用
docker info --format '{{.OSType}}'
docker compose version

# 只在配置不存在时创建，再用记事本填写注册口令和可选的翻译密钥
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
notepad.exe .env
```

设置 `PAPER_READER_REGISTRATION_CODE` 后才能使用新注册流程。`DEEPSEEK_API_KEY` 留空时可先注册和查看界面。配置密钥后，上传新论文将自动开始翻译，可能产生费用。

```powershell
# 仅检查 Compose 文件，避免在终端打印展开后的凭据
docker compose config --quiet
# 构建前后端并等待健康检查
docker compose up -d --build --wait
# 查看容器状态和本机端口
docker compose ps
```

打开 [本机阅读器](http://127.0.0.1:8088/)。前端 Nginx 提供网页并转发 `/api`，后端只在容器网络监听 8018。首次构建会下载 Rust 和 BabelDOC 源码并编译启用 `stage-capture` 的 Linux 扩展。Windows 的 `.pyd` 文件仅供原生版使用。

## 日常操作

| 目的 | PowerShell 命令或操作 |
| --- | --- |
| 启动已有镜像 | 双击 `一键启动-Docker版.cmd` 或 `一键启动.cmd`，两者都不会自动构建或拉取镜像 |
| 让新的 `.env` 生效 | 等待翻译结束，再运行 `docker compose up -d --no-build --force-recreate --wait` |
| 修改源码后更新 | `docker compose up -d --build --wait` |
| 查看后端最近 80 行日志 | `docker compose logs --tail=80 backend`，分享前清除账号、论文名称和凭据 |
| 查看当前资源占用 | `docker stats --no-stream` |
| 停止服务并保留容器及数据卷 | `docker compose stop` |

使用命名卷 `reader_data` 保存 `/data` 中的数据库、原文、译文和配置，`reader_cache` 保存 `/root/.cache` 中的字体、模型和翻译缓存。项目名默认是 `paper-reader`。同一 Docker 环境中，两个使用相同项目名的源码副本可能共用容器和卷。测试副本应换项目名和主机端口。不要用 `docker compose down -v` 排查登录或数据问题，它会删除命名卷。

## 上传上限与低内存模式

- `PAPER_READER_MAX_UPLOAD_MB` 默认 50，按单个文件检查。`PAPER_READER_MAX_REQUEST_MB` 默认 51，按整个 HTTP 请求检查。多篇论文同批提交时要加上每份 PDF 和表单的总大小。遇到 413，优先分批上传。
- 在 `.env` 设置 `PAPER_READER_LOW_MEMORY=1` 并重新创建服务即可启用低内存策略。它限制任务并行度和线程，Linux 版面识别还会复用推理缓冲区。容器的 CPU 和内存硬限额需另行配置。
- [docker-compose.4gb.yml](../docker-compose.4gb.yml) 继承默认源码构建配置，后端限制为 2 CPU、3072 MiB，无额外交换空间，启用低内存模式。前端限 64 MiB。见 [LoRA 测试](PERFORMANCE.md)。在项目根目录运行本节末尾的命令构建并启动。后续启动仍需指定两个文件，默认双击脚本不会加载这些限额。

首次翻译需要字体和模型，可选用 `docker compose exec backend /app/.venv/bin/babeldoc --warmup` 提前下载资源。该命令会访问网络并填充缓存。镜像构建成功和健康检查通过都不能单独证明全文翻译成功。

~~~bash
docker compose -f docker-compose.yml -f docker-compose.4gb.yml up -d --build --wait
~~~
