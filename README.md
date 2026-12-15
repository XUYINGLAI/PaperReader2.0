# Paper Reader 2.0

**自托管的英文论文双语阅读器，支持全文翻译、逐段对照和单词复习。**

上传英文 PDF，先在网页里对照原文和简体中文译文，遇到公式或图表时打开原 PDF 核对。读到生词，可以把它连同论文里的例句一起收藏。下次打开时，从上次的阅读位置继续。

[快速开始](#快速开始) · [功能一览](#功能一览) · [工作原理](#工作原理) · [内存实测](#内存实测) · [更新日志](CHANGELOG.md) · [开源致谢与许可](#开源致谢与许可)

## 项目来源

Paper Reader 基于 [PDFMathTranslate-next](https://github.com/PDFMathTranslate-next/PDFMathTranslate-next) 和 [BabelDOC](https://github.com/funstory-ai/BabelDOC) 两个开源项目进行二次开发，使用 DeepSeek Flash 翻译英文论文。

| 项目 | 在 Paper Reader 中的职责 |
| --- | --- |
| **PDFMathTranslate-next** · 2.10.2 | 提供翻译配置、模型服务适配和 BabelDOC 调用接口。 |
| **BabelDOC** · 0.7.1 | 解析 PDF，识别版面、段落和公式，组织术语及正文翻译，完成 PDF 排版与输出。 |
| **Paper Reader** · 2.0.1 | 将同一次翻译中的原文和译文配对，生成可连续阅读的网页。提供账号、论文库、后台任务、阅读进度、单词本和每日复习，并针对小内存环境优化处理流程。 |

**网页译文就绪后即可开始阅读。** 你可以从「翻译任务」进入正文，后台会继续生成单语译文 PDF 和双语 PDF。两份文件生成后都可以在阅读器里下载。

## 功能一览

| 场景 | 你可以做什么 |
| --- | --- |
| 批量上传 | 一次选择或拖入 1–25 份 PDF。新论文自动排队，同一账号重复上传相同文件时复用已有记录。 |
| 跟踪任务 | 按批次查看每篇论文的处理阶段、耗时和失败原因。可以取消任务，也可以在原批次重试并查看历史记录。 |
| 双语精读 | 切换原文、译文和双语模式。双语支持上下对照和左右对照，窄屏自动改为上下排布。支持目录跳转、调整字号和恢复阅读位置。 |
| 整理论文 | 新建或重命名文件夹，批量移动论文。删除文件夹时，其中的论文回到论文库首页。 |
| 积累词汇 | 在正文中选词，保留来源论文和例句。可编辑释义、搜索中英文，也可主动调用 DeepSeek 补全词条。 |
| 每日复习 | 按空格或回车查看释义，再按 `1`、`2`、`3` 分别标记「不认识」「模糊」「认识」，系统据此安排下次复习。 |
| 多人使用 | 通过注册口令创建个人账号。每个账号独立管理论文、阅读进度、单词和复习记录。 |

**适用范围**　优先使用能选中、复制英文正文的 PDF。当前翻译方向为英文到简体中文，暂不支持纯扫描件 OCR。图片中的文字会随原图保留，复杂公式、表格和多栏排版建议对照原 PDF 核实。

## 快速开始

首次安装推荐使用 **Docker**，镜像会编译网页阅读所需的 Linux 扩展。需要直接调试 Python 或 Vue 代码时，可以选择 Windows 原生开发版。

| 运行方式 | 准备工作 | 默认访问地址 |
| --- | --- | --- |
| Docker | Git、Docker Compose v2，以及 Docker Desktop（Linux 容器）或 Docker Engine | [127.0.0.1:8088](http://127.0.0.1:8088/) |
| Windows 原生 | Git、Windows x64、Python 3.12、uv、Node.js 22.12+ 或 20.19+ 的 20.x | [127.0.0.1:8018](http://127.0.0.1:8018/) |

### 1. 获取项目

在 Git Bash、PowerShell 或 Linux 终端中执行。已有源码时，直接进入包含 `docker-compose.yml` 的项目根目录。

```bash
# 克隆仓库并进入项目目录
git clone https://github.com/XUYINGLAI/PaperReader2.0.git
cd PaperReader2.0
```

### 2. 配置注册口令和模型服务

按当前终端选择一种方式创建 `.env`。已有配置会保留。

**Git Bash / Linux**

```bash
# 仅首次复制配置模板，随后用文本编辑器打开 .env
[ -f .env ] || cp .env.example .env
```

**Windows PowerShell**

```powershell
# 仅首次复制配置模板，然后用记事本打开
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
notepad.exe .env
```

首次使用请设置注册口令。是否填写模型密钥，取决于你是否要立即翻译。

| 配置项 | 填写说明 |
| --- | --- |
| `PAPER_READER_REGISTRATION_CODE` | 自行设置一个私有注册口令，提供给允许注册的人。每位用户注册时还要设置自己的登录密码。 |
| `DEEPSEEK_API_KEY` | 只想先看界面时可以留空。需要翻译论文或补全词条时，再填写服务端密钥。 |

> [!IMPORTANT]
> 论文和数据库保存在部署机器上。启用翻译后，服务会把待翻译的文本发送到配置的模型接口。所有账号共用服务端密钥，上传新论文会自动排队翻译，重试和词汇补全也可能产生费用。上传前请确认材料允许发送给该服务。请勿把真实 `.env` 提交到仓库。

### 3. 启动服务

#### 方式 A · Docker

在项目根目录执行，Git Bash、PowerShell 和 Linux 终端均可使用。

```bash
# 校验 Compose 配置，避免在终端打印展开后的密钥
docker compose config --quiet

# 首次从源码构建前后端，后台启动并等待健康检查通过
docker compose up -d --build --wait

# 查看服务状态和实际映射端口
docker compose ps
```

打开 [Docker 版阅读器](http://127.0.0.1:8088/)。首次构建需要联网下载依赖并编译 BabelDOC，首次翻译还可能下载字体和版面模型。

Windows 上已有本地镜像时，可双击 `一键启动-Docker版.cmd` 或 `一键启动.cmd`。两个脚本都只启动已有镜像。拉取新代码后，请重新执行上面的构建命令。详见 [Docker 运行指南](docs/DOCKER_SETUP.md)。

#### 方式 B · Windows 原生开发

以下命令使用 **Windows PowerShell**。

```powershell
# 使用锁文件安装 Python 和前端依赖
uv sync --locked --python 3.12
npm.cmd --prefix frontend ci

# 构建前端、启动或复用本地后端，并打开浏览器
.\一键启动-开发版.cmd
```

打开 [Windows 开发版](http://127.0.0.1:8018/)。修改后端或 `.env` 后，先在原 Python 窗口按 Ctrl+C，再重新启动。需要前端热更新时，见 [Windows 开发指南](docs/LOCAL_SETUP.md)。

> [!NOTE]
> 新克隆的 Windows 原生版需要额外准备启用 `stage-capture` 的 BabelDOC 扩展，才能生成网页阅读数据。请在首次翻译前完成 [Windows 扩展构建与验证](docs/WINDOWS_NATIVE.md)。只开发界面或运行单元测试时可以跳过，Docker 版会在构建镜像时完成这一步。

### 4. 第一次使用

1. **注册并登录。** 填写注册口令，自设用户名和至少 10 个字符的个人密码。打开「设置」，核对翻译服务凭据状态、版本和前端构建标识。
2. **上传一份短论文。** 确认已配置密钥后，在「上传论文」选择一份带文字层的英文 PDF。上传完成后可以关闭网页，后端需保持运行。
3. **从任务页开始读。** 打开「翻译任务」，在网页阅读数据就绪后进入阅读器。用「双语」对照正文，在宽屏下可以切换到左右排布。
4. **收藏并复习。** 在英文正文中选中一个术语，收藏后到「单词本」查看来源和例句。「每日复习」会列出当天到期的词条。

## 工作原理

以 Docker 版为例，浏览器只连接 Nginx。FastAPI 负责账号和论文管理，翻译任务由后台工作进程执行。

```mermaid
flowchart TD
    UI["浏览器 · Vue 3"] -->|Nginx| API["FastAPI · 账号与论文库"]
    API <--> DB[("SQLite · 任务、阅读进度、词汇")]
    API --> Q["翻译队列"]
    Q --> W["工作进程 · PDFMathTranslate-next + BabelDOC"]
    W <-->|"术语与正文翻译"| M["DeepSeek Flash"]
    W --> S["原文与译文阶段快照"]
    S --> R["网页阅读数据与图片"]
    W --> P["单语 PDF、双语 PDF 与术语表"]
```

- **同一份译文，两种阅读方式。** [翻译工作进程](backend/paper_reader/engine.py) 保存排版前的阶段快照。[阅读数据导出器](backend/paper_reader/structured.py) 用页码和段落标识关联原文与译文，生成 `document.json` 和图片资源。切换阅读模式无需重新翻译。
- **先阅读，后下载。** 网页数据写完后，工作进程通知[任务管理器](backend/paper_reader/translation.py)更新阅读状态，随后继续生成 PDF。任务页分别记录网页和 PDF 的就绪状态。
- **按页处理。** 阅读数据导出时，`ijson` 逐页读取压缩快照。Linux 低内存模式还会让 ONNX Runtime 在版面分析时复用 CPU 推理缓冲区，减少连续处理多页时的内存增长。

## 内存实测

在 `.env` 中设置 `PAPER_READER_LOW_MEMORY=1` 可启用低内存模式。该模式同时处理一篇论文，限制布局线程与翻译请求并发。容器的 CPU 和内存硬限额需要另行设置。

在本地 Docker Desktop 的 Linux 容器中，用 26 页的 **LoRA** 论文测试版面分析和全文处理。后端分配 2 个 CPU、3072 MiB 内存，无额外交换空间。由于优化前的任务中途退出，另做了一次放宽内存上限的完整对照。

| 双线程测试 | 后端内存上限 | 容器峰值 | 结果 |
| --- | ---: | ---: | --- |
| 优化前 | 3072 MiB | 3072 MiB | 第 17 页附近内存耗尽 |
| 优化前，放宽上限 | 5504 MiB | 3424.76 MiB | 完成 |
| 优化后 | 3072 MiB | **1648.92 MiB** | 完成 |

比较两次跑完全篇的任务，容器内存峰值下降约 **51.85%**。优化前后的网页阅读数据和 34 个图片文件逐字节一致。单语 26 页、双语 52 页的 PDF 在 144 DPI 下逐页渲染，像素摘要一致。

每种配置各测一轮，完整任务均命中 317 次译文缓存，模型请求为 0。结果用于比较相同译文输入下的内存和输出，不代表在线翻译用时、模型准确率或云主机表现。更多细节见 [性能测试记录](docs/PERFORMANCE.md)。

## 配置与数据

常用选项见下表，完整模板见 [`.env.example`](.env.example)。

| 配置项 | 默认值 | 用途 |
| --- | --- | --- |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com/v1` | 模型接口地址。网页翻译使用 `deepseek-flash`，关闭思考模式。 |
| `PAPER_READER_BIND` / `PAPER_READER_HTTP_PORT` | `127.0.0.1` / `8088` | Docker 对外监听地址与端口，默认仅本机访问。 |
| `PAPER_READER_DATA_DIR` | `./data` | 原生版业务目录。Docker 在容器内固定使用 `/data`。 |
| `PAPER_READER_MAX_UPLOAD_MB` | `50` | 单个 PDF 的大小上限，单位为 MiB。 |
| `PAPER_READER_MAX_REQUEST_MB` | `51` | Docker 中 Nginx 对整批请求的上限，包含所有文件和表单开销。 |
| `PAPER_READER_TASK_WORKERS` | `1` | 同时处理的论文数，常规模式可设为 1 或 2。 |
| `PAPER_READER_LOW_MEMORY` | `0` | 设为 `1` 开启低内存模式。 |

### 数据在哪里

SQLite 由后端直接读写，无需单独启动数据库容器。业务目录下的 `database/paper_reader.sqlite3` 保存账号、论文索引、任务、阅读进度和单词记录。原始 PDF 在 `uploads/`，译文和网页资源在 `outputs/`。

| 运行环境 | 业务数据 | 字体、模型与翻译缓存 |
| --- | --- | --- |
| Windows 原生版 | 默认在项目根目录的 `data/` | Windows 本机缓存 |
| Docker 版 | `reader_data` 卷挂载到 `/data` | `reader_cache` 卷挂载到 `/root/.cache` |

两个环境默认各有独立的账号和论文库。切换入口后看不到论文时，先核对端口、账号和挂载。迁移或更新前请先[备份数据库和论文文件](docs/BACKUP_AND_RESTORE.md)。`docker compose down -v` 会删除命名卷，请勿用它排查登录或数据问题。

### 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 登录页没有注册入口 | 设置 `PAPER_READER_REGISTRATION_CODE` 并让服务重新加载配置。旧配置会回退到 `PAPER_READER_PASSWORD`，两者都为空时关闭注册。 |
| 改了 `.env` 仍未生效 | 原生版停止旧后端再启动。Docker 版等任务结束后运行 `docker compose up -d --no-build --force-recreate --wait`，用现有镜像重新创建容器。 |
| 多个小文件一起上传报 413 | Docker 版还会限制整批请求大小。先分批上传，确有需要时再调整请求上限。 |
| 任务报 `No module named 'ijson'` | Windows 开发版重新执行 `uv sync --locked --python 3.12` 并重启。Docker 版从当前源码重新构建镜像。 |
| 提示未启用 `stage-capture` | 原生版按 [扩展说明](docs/WINDOWS_NATIVE.md) 验证功能标志。Docker 版确认使用了当前仓库的 [Dockerfile](Dockerfile)。 |
| 开了低内存模式却运行了旧版本 | [docker-compose.4gb.yml](docker-compose.4gb.yml) 固定使用历史 `2.0.0` 镜像并关闭源码构建。运行当前源码请使用默认 Compose 文件。 |

## 开发与测试

| 目录 | 主要内容 |
| --- | --- |
| [frontend/src](frontend/src/) | Vue 3、TypeScript、Pinia、Vue Router 和 Vite，包含阅读器、论文库、任务及复习界面。 |
| [backend/paper_reader](backend/paper_reader/) | FastAPI、SQLAlchemy、账号与数据隔离、后台队列、翻译工作进程和结构化导出。 |
| [vendor](vendor/) | PDFMathTranslate-next 运行源码、第三方许可和 Windows 扩展构建记录。 |
| [deploy](deploy/) | Nginx 代理模板和构建 Linux 版 BabelDOC 时应用的流式导出调整。 |
| [tests](tests/) | 文件夹操作、跨账号隔离及结构化阅读数据回归测试。 |

调试前端时，先启动 8018 端口的原生后端，再在项目根目录打开第二个 PowerShell 窗口，运行 `npm.cmd --prefix frontend run dev`。访问 [Vite 开发入口](http://127.0.0.1:5178/)，`/api` 请求会转发到 8018。

安装开发依赖后，在项目根目录的 **Windows PowerShell** 中运行以下检查，无需配置 DeepSeek 密钥。

```powershell
# 使用现有虚拟环境运行后端回归测试
uv run --no-sync python -m unittest discover -s tests -v

# 检查 Vue 和 TypeScript 类型，不生成前端构建产物
.\frontend\node_modules\.bin\vue-tsc.cmd --noEmit -p .\frontend\tsconfig.json
```

更多文档见 [结构化阅读器](docs/STRUCTURED_READER.md) · [更新与回滚](docs/UPDATE_AND_ROLLBACK.md) · [仓库维护](docs/REPOSITORY.md) · [版本记录](CHANGELOG.md)。

## 开源致谢与许可

感谢 PDFMathTranslate-next、BabelDOC 及其贡献者提供的开源翻译与排版工具。以下是本项目使用的版本、改动和随仓库保留的许可文本。

- **[PDFMathTranslate-next 2.10.2](https://github.com/PDFMathTranslate-next/PDFMathTranslate-next/tree/07022b4d8585330c6b8413dd2cea9d203d1efb36)** · [AGPL-3.0](vendor/PDFMathTranslate-next/LICENSE)。本仓库包含运行所需的源码，并在 [`const.py`](vendor/PDFMathTranslate-next/pdf2zh_next/const.py) 中加入项目级 Gradio 配置目录支持。
- **[BabelDOC 0.7.1](https://pypi.org/project/BabelDOC/0.7.1/)** · [AGPL-3.0](vendor/babeldoc-stage-capture/LICENSE)。项目启用阶段捕获功能，Linux 构建时应用[流式导出调整](deploy/babeldoc_stream_capture.py)。参见 [BabelDOC 上游仓库](https://github.com/funstory-ai/BabelDOC)。

Paper Reader 自有代码目前尚未单独指定许可证。其他依赖和界面图片的来源及授权说明见 [第三方组件与素材](docs/THIRD_PARTY_NOTICES.md)。
