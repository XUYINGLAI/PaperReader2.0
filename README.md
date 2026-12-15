# Paper Reader 2.0

**上传英文 PDF，逐段对照读中文，随手收藏生词。** Paper Reader 把论文翻译、阅读进度和单词复习放在一个可以自托管的网页里。网页译文生成后就能开始读，单语和双语 PDF 在后台继续生成。

[Docker 版](docs/DOCKER_SETUP.md) · [Windows 开发版](docs/LOCAL_SETUP.md) · [更新日志](CHANGELOG.md) · [性能实测](docs/PERFORMANCE.md) · [仓库维护](docs/REPOSITORY.md)

## 从一篇论文开始

| 步骤 | 在网页里可以做什么 |
| --- | --- |
| 上传 | 拖入 1–25 份 PDF。新论文自动排队，同一账号重复上传相同文件会复用已有记录。 |
| 跟踪 | 在「翻译任务」查看每篇论文的阶段、耗时和失败原因。重试保留在原批次，上传完成后可关闭网页，服务需保持运行。 |
| 精读 | 按目录跳转，切换原文、译文或中英对照，调节字号。下次从上次的阅读位置继续。 |
| 整理 | 用文件夹批量整理论文。删除文件夹后，论文回到论文库首页。 |
| 复习 | 在正文中选词收藏，回看来源和例句，在「每日复习」记录掌握程度。 |

适合带有可选中文字的英文论文。当前翻译方向为英文到简体中文。纯扫描件暂不支持 OCR，图片里的文字会随原图保留，重要公式和数字建议对照原文核实。

## 快速开始

在包含 `pyproject.toml` 和 `docker-compose.yml` 的项目根目录打开 **Windows PowerShell**。先配置一次，再选下方任一启动方式。

```powershell
# 仅首次复制配置模板，已有 .env 会保留
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
# 编辑本机配置，保存后关闭编辑器
notepad.exe .env
```

1. 设置 `PAPER_READER_REGISTRATION_CODE`，用于允许新用户注册。首次打开网页时选择注册，填写该口令，自设用户名和至少 10 个字符的登录密码。
2. 如果只想先看界面，`DEEPSEEK_API_KEY` 可以留空。需要翻译时再填写，保存后重启对应服务。

> **数据和费用**　网页和数据库在自己的机器上运行。配置密钥后，上传新论文会自动进入翻译队列，待翻译文本会发送到配置的模型服务。翻译、重试和词汇补全可能产生 API 费用。各账号独立管理论文和单词，共用同一服务端密钥。请先确认论文允许发送给该服务。

### 方式一 · Docker Desktop

使用 Linux 容器和 Docker Compose v2。首次构建需要联网下载依赖并编译 BabelDOC 扩展，可能需要较长时间。

```powershell
# 检查配置，不打印密钥
docker compose config --quiet
# 从当前源码构建，后台启动并等待健康检查
docker compose up -d --build --wait
```

打开 [本机 Docker 版](http://127.0.0.1:8088/)。已有本地镜像时可双击 `一键启动-Docker版.cmd` 或 `一键启动.cmd`。这两个脚本只启动已有镜像，代码更新后需要重新构建。

### 方式二 · Windows 原生开发

需要 Windows x64、Python 3.12、uv，以及 Node.js 22.12+（或 20.19+ 的 20.x）。**新克隆若要翻译论文，还需按 [Windows 扩展说明](docs/WINDOWS_NATIVE.md) 构建一次阶段捕获扩展**。只开发界面可以跳过这步。希望直接使用完整功能时，推荐上面的 Docker 方式。

```powershell
# 按锁文件创建 Python 虚拟环境和安装前端依赖
uv sync --locked --python 3.12
npm.cmd --prefix frontend ci
# 构建前端、检查后端并打开浏览器
.\一键启动-开发版.cmd
```

打开 [本机开发版](http://127.0.0.1:8018/)。修改后端代码或 `.env` 后，先在原 Python 窗口按 Ctrl+C 停止服务，再启动。前端热更新见 [开发指南](docs/LOCAL_SETUP.md)。

## 数据存在哪里

| 运行方式 | 默认入口 | 业务数据 | 翻译资源 |
| --- | --- | --- | --- |
| Windows 原生 | `127.0.0.1:8018` | 项目下的 `data/` | 本机缓存 |
| Docker | `127.0.0.1:8088` | `reader_data` 卷挂载到 `/data` | `reader_cache` 卷挂载到 `/root/.cache` |

SQLite 随后端进程读写 `database/paper_reader.sqlite3`，无需启动独立数据库容器。原文和译文文件分别保存在业务目录的 `uploads/` 和 `outputs/`。两种运行方式默认各有一套账号和论文库。切换入口发现论文库为空时，先核对端口和挂载。迁移前请看 [备份和恢复](docs/BACKUP_AND_RESTORE.md)。

## 常见问题

- **注册入口不可用**　检查注册口令是否已设置，并确认配置已被当前服务加载。旧配置还支持 `PAPER_READER_PASSWORD` 作为注册口令的后备值。
- **批量上传报 413**　默认每份限 50 MiB，Docker 的 Nginx 还限制整批请求为 51 MiB，包含上传表单开销。可分批上传。
- **阅读器已能打开，下载按钮还没出现**　等待后台生成两份 PDF，可在任务页查看进度。
- **生成阅读数据时报 `No module named 'ijson'`**　开发版重新执行上面的 `uv sync` 并重启，Docker 版从当前源码重建后端。已锁定该依赖。
- **小内存机器怎么用**　在 `.env` 设置 `PAPER_READER_LOW_MEMORY=1` 后重启或重建容器。26 页 LoRA 在本地 Linux 容器、2 核和 3072 MiB 后端限额下跑完，峰值约 1649 MiB。该次使用已有译文缓存，更多条件见 [实测记录](docs/PERFORMANCE.md)。

## 开发与维护

| 目录 | 内容 |
| --- | --- |
| [frontend](frontend/) | Vue 3、TypeScript、Pinia 和 Vite，包含阅读器、论文库、翻译任务和复习界面 |
| [backend/paper_reader](backend/paper_reader/) | FastAPI、SQLAlchemy 和 SQLite，负责账号、队列、翻译工作进程和阅读数据导出 |
| [vendor](vendor/) | PDFMathTranslate-next 源码、BabelDOC 许可及 Windows 扩展构建信息 |
| [deploy](deploy/) | Nginx 模板与 Linux 构建使用的 BabelDOC 调整脚本 |
| [tests](tests/) | 文件夹隔离、结构化阅读数据等回归测试 |

```powershell
# 安装开发依赖后，在根目录运行本地回归测试及前端类型检查
uv run --no-sync python -m unittest discover -s tests -v
.\frontend\node_modules\.bin\vue-tsc.cmd --noEmit -p .\frontend\tsconfig.json
```

[结构化阅读器](docs/STRUCTURED_READER.md) · [更新和回滚](docs/UPDATE_AND_ROLLBACK.md) · [第三方组件与素材](docs/THIRD_PARTY_NOTICES.md)

首次从包含独立上游 Git 目录的开发副本建仓时，请先看 [首次建仓](docs/REPOSITORY.md)。普通克隆应直接包含 `vendor/PDFMathTranslate-next/pyproject.toml` 和引擎源码。第三方许可随相应组件保留。
