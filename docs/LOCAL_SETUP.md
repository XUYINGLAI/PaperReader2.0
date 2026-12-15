# Windows 开发版

[返回首页](../README.md) · [Docker 版](DOCKER_SETUP.md) · [数据备份](BACKUP_AND_RESTORE.md)

需要 Windows x64、Python 3.12、uv、Node.js 22.12+ 或 20.19+ 的 20.x，以及自带的 npm。以下命令在项目根目录的 Windows PowerShell 中执行。首次安装需要网络，Python 依赖源见 [pyproject.toml](../pyproject.toml)。

## 第一次启动

```powershell
# 引擎源码必须存在。新克隆的第二行通常为 False，表示本机还没有编译原生扩展
Test-Path .\vendor\PDFMathTranslate-next\pyproject.toml
Test-Path .\vendor\babeldoc-stage-capture\_rust_il.pyd

# 使用锁文件安装依赖
uv sync --locked --python 3.12
npm.cmd --prefix frontend ci

# 保留已有配置，仅在缺失时生成本机配置
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
notepad.exe .env
```

编辑 `.env` 并保存。模板中的密钥和口令均为空。首次使用原生版翻译论文之前，若 `_rust_il.pyd` 缺失，请按 [Windows 扩展说明](WINDOWS_NATIVE.md) 编译并核验。仅运行界面和现有单元测试可以跳过。

| 配置项 | 如何使用 |
| --- | --- |
| `PAPER_READER_REGISTRATION_CODE` | 新安装先设一个私有的注册口令。首次打开会进入注册表单，已有账号时选择「有注册口令，创建账号」。输入口令并另设至少 10 个字符的个人密码。 |
| `PAPER_READER_PASSWORD` | 兼容旧配置。注册口令为空时以此值作为口令。两项都留空可关闭新注册，已有账号仍可登录。 |
| `DEEPSEEK_API_KEY` | 需要全文翻译或「用 DeepSeek 补全」时填写。未配置时上传的论文会保留，配置并重启后可在任务页重试。 |
| `DEEPSEEK_BASE_URL` | 默认 `https://api.deepseek.com/v1`。仅使用可信服务，地址里不要包含凭据。 |
| `PAPER_READER_DATA_DIR` | 默认 `./data`，相对路径从项目根目录算起。修改后服务会访问新位置，旧文件不会自动搬迁。 |

```powershell
# 每次重新构建前端，启动或复用本机服务，检查构建标识后打开浏览器
.\一键启动-开发版.cmd
```

访问 [开发版](http://127.0.0.1:8018/)。保留 Python 窗口。脚本会复用已运行的后端，所以更新 Python 代码或 `.env` 后要先在旧窗口按 Ctrl+C。首次翻译可能还要下载字体和布局模型。

## 手动启动与前端热更新

```powershell
# 终端一，生成静态页面并启动 FastAPI
npm.cmd --prefix frontend run build
uv run --no-sync python start_web.py
```

```powershell
# 终端二，仍从项目根目录启动 Vite 开发服务器
npm.cmd --prefix frontend run dev
```

打开 [Vite 开发入口](http://127.0.0.1:5178/)，`/api` 请求代理到 8018。只改前端时可直接看热更新。8018 使用 `frontend/dist` 中的已构建页面，需重新构建才能同步。`start_gradio.py` 是单独的上游调试入口，日常使用请运行 `start_web.py`。

## 资源控制与核验

网页翻译采用 `deepseek-flash`、非思考模式。默认同时处理 1 篇，`PAPER_READER_TASK_WORKERS` 可取 1 或 2。`PAPER_READER_REQUEST_WORKERS` 控制单篇请求工作线程，`PAPER_READER_TRANSLATION_QPS` 控制每秒请求量。低内存模式固定 1 篇，后两者和布局线程均限制在 1 至 2。

```powershell
# 检查服务是否响应、静态页面的构建标识和原生扩展的文件摘要
Invoke-RestMethod http://127.0.0.1:8018/api/health
Invoke-RestMethod http://127.0.0.1:8018/build-info.json
Get-FileHash .\vendor\babeldoc-stage-capture\_rust_il.pyd -Algorithm SHA256
```

在「设置」核对前端构建标识和服务凭据状态。最后一条命令仅适用于已编译扩展的机器，文件摘要用于识别本次构建。同一源码在不同路径或工具链下编译的摘要可能不同。健康检查只说明服务有响应，完整翻译还需要扩展、模型、字体、有效凭据和可用额度。
