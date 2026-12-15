# Windows x64 网页翻译扩展

[开发环境](LOCAL_SETUP.md) · [Docker 版](DOCKER_SETUP.md) · [原生扩展构建记录](../vendor/babeldoc-stage-capture/README.md)

网页阅读器需要 BabelDOC 的 `stage-capture` 功能，把排版过程中的原文和译文关联起来。普通安装的扩展可能没有启用它。Windows 工作进程优先加载 `vendor/babeldoc-stage-capture/_rust_il.pyd`。本机编译文件可能内嵌个人目录，Git 默认忽略它。

**已有可用扩展的机器直接做最后的功能检查。** 新机器如果使用 Docker，镜像会自行构建 Linux 版本，可跳过本页。只开发网页、运行单元测试也不需要编译此扩展。

## 1. 准备编译环境

在项目根目录完成 `uv sync --locked --python 3.12`。准备 Visual Studio 2022 Build Tools 的「使用 C++ 的桌面开发」和 Windows SDK，以及稳定版 Rust 的 `x86_64-pc-windows-msvc` 工具链。以下命令在 **Developer PowerShell for VS 2022** 的 x64 开发环境中依次执行。构建会联网下载源码与依赖，需要充足磁盘空间，不需要模型密钥。

```powershell
# 从项目根目录记录解释器和目标文件的位置
$project = (Get-Location).Path
$python = Join-Path $project '.venv\Scripts\python.exe'
$target = Join-Path $project 'vendor\babeldoc-stage-capture\_rust_il.pyd'
if (-not (Test-Path $python)) { throw '请先安装 Python 依赖' }
if (Test-Path $target) { throw '已有本地扩展，跳到最后的功能检查' }
Get-Command cl.exe,cargo,rustc,uvx,tar.exe -ErrorAction Stop
rustc -vV
```

确认输出的 `host` 是 `x86_64-pc-windows-msvc`。后续操作用新的临时目录，保留已有源文件和扩展。

## 2. 核对源码并构建

```powershell
# 下载与 uv.lock、Dockerfile 对应的源码包，在解压前核对摘要
$work = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ("paper-reader-" + [guid]::NewGuid()))
$archive = Join-Path $work.FullName 'babeldoc-0.7.1.tar.gz'
$url = 'https://files.pythonhosted.org/packages/9c/47/e8f94cbc6703b801f4c43d33322e2fff81ac11f00427f5169d8a6f136a49/babeldoc-0.7.1.tar.gz'
Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $archive -ErrorAction Stop
$expected = '05a27d19e0b02e6afb4ca2946fa6fe7b431658d534628de33afd10d93d888b34'
if ((Get-FileHash $archive -Algorithm SHA256).Hash -ne $expected) { throw '源码摘要不匹配' }
tar.exe -xzf $archive -C $work.FullName
if ($LASTEXITCODE -ne 0) { throw '源码解压失败' }

# 获取锁定的 Rust 依赖，给 FreeType 指定 zlib 头文件所在目录
$oldInclude = $env:INCLUDE
Push-Location -LiteralPath (Join-Path $work.FullName 'babeldoc-0.7.1') -ErrorAction Stop
try {
    cargo fetch --locked --manifest-path rust/p2_bridge/Cargo.toml
    if ($LASTEXITCODE -ne 0) { throw 'Rust 依赖下载失败' }
    $cargoHome = if ($env:CARGO_HOME) { $env:CARGO_HOME } else { Join-Path $HOME '.cargo' }
    $header = Get-ChildItem -Path "$cargoHome\registry\src\*\libz-sys-1.1.31\src\zlib\zlib.h" |
        Select-Object -First 1
    if (-not $header) { throw '未找到 zlib.h' }
    $env:INCLUDE = "$($header.DirectoryName);$oldInclude"
    # 编译带阶段捕获功能的 Windows wheel，输出到临时目录
    uvx --from maturin==1.15.0 maturin build --release --locked --features stage-capture --out ..\wheels
    if ($LASTEXITCODE -ne 0) { throw '扩展编译失败' }
} finally {
    $env:INCLUDE = $oldInclude
    Pop-Location
}
```

## 3. 仅取出扩展并验证

```powershell
# 仅从刚构建的 wheel 取出 .pyd，不替换虚拟环境中的 Python 包
$wheel = Join-Path $work.FullName 'wheels\babeldoc-0.7.1-cp310-abi3-win_amd64.whl'
$unpacked = Join-Path $work.FullName 'unpacked'
& $python -m zipfile -e $wheel $unpacked
if ($LASTEXITCODE -ne 0) { throw 'wheel 解压失败' }
$compiled = Join-Path $unpacked 'babeldoc\_rust_il.pyd'
# 最后的 false 禁止覆盖目标位置已有的文件
[System.IO.File]::Copy($compiled, $target, $false)
```

在项目根目录运行下面的检查。它只加载本机扩展，不提交论文。输出应为 `True`，随后重新启动开发版后端。

```powershell
.\.venv\Scripts\python.exe -c "from backend.paper_reader.engine import install_native_extension; install_native_extension(); from babeldoc import _rust_il; print(_rust_il.stage_capture_enabled())"
```

如果输出为 `False`，核对文件位置和编译参数中的 `--features stage-capture`。若出现加载失败，检查 x64 架构、Python 版本以及 Visual C++ 运行库。`cp310-abi3` 是该扩展的稳定 ABI 标记，项目仍使用 Python 3.12。
