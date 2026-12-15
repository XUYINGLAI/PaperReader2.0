# 仓库维护与首次推送

[返回首页](../README.md) · [更新日志](../CHANGELOG.md) · [第三方组件与素材](THIRD_PARTY_NOTICES.md)

以下命令适用于 **Windows PowerShell**。工作目录是同时包含 `pyproject.toml`、`frontend`、`backend` 和 `vendor` 的 Paper Reader 根目录。只需要运行项目时，直接按首页启动，无需执行本页命令。

## 1. 首次从原始开发目录建仓

原始开发目录的 `vendor/PDFMathTranslate-next` 自带独立的 `.git`，并修改了 `pdf2zh_next/const.py`。主项目使用本地路径依赖，Docker 构建同样需要这些文件。只记录嵌套仓库的提交编号会漏掉工作区修改，也无法让普通克隆直接安装依赖。

根目录的 `.gitignore` 因此默认跳过整个嵌套目录。**首次建仓要先显式加入运行文件**。已从完整仓库克隆且引擎已受版本控制的开发者，跳到第 2 步。

```powershell
# 确保位置正确。只在尚未初始化的根目录新建 main 分支
if (-not (Test-Path -LiteralPath .\backend\paper_reader\main.py)) { throw '请切换到 Paper Reader 项目根目录' }
$pkg = 'vendor/PDFMathTranslate-next'
if (-not (Test-Path -LiteralPath "$pkg/.git")) { throw '这里没有嵌套的上游仓库，请先核对来源' }
if (-not (Test-Path -LiteralPath .git)) { git init -b main }
if (-not (Test-Path -LiteralPath .git)) { throw '主仓库初始化失败' }

# 从上游索引取文件名，再由主仓库读取磁盘上的实际内容，保留本地 const.py 修改
$files = git -C $pkg ls-files -- LICENSE README.md pyproject.toml setup.cfg pdf2zh_next |
    ForEach-Object { "$pkg/$_" }
if ($LASTEXITCODE -ne 0 -or $files.Count -ne 42) { throw '引擎文件清单与 2.10.2 基准不一致，请先核对' }
git update-index --add -- $files
if ($LASTEXITCODE -ne 0) { throw '引擎文件未成功加入，请先检查 Git 提示' }

# 预览其余文件，确认无私人数据后再按下节操作
git add --dry-run -- .
```

此步骤保留嵌套目录的历史和工作区，不需要移动或删除任何 `.git`。主仓库只记录此次选定的运行源码、资源、构建元数据、说明及许可，不包含上游测试 PDF 和网站文档。以后修改已跟踪的引擎文件可正常提交，若新增文件须单独审查并显式加入，升级上游时同步核对这份清单。

## 2. 核对提交范围

```powershell
# 查看工作区。先检查未跟踪文件，再将确认过的改动加入本地暂存区
git status --short
git add -- .
# 查看将提交的路径和引擎文件类型
git -c core.quotepath=false diff --cached --name-status
git ls-files --stage -- vendor/PDFMathTranslate-next/pyproject.toml vendor/PDFMathTranslate-next/pdf2zh_next/const.py vendor/babeldoc-stage-capture/LICENSE
git ls-files --stage | Select-String '^160000 '
# 检查已跟踪文件名，正常应无命中
git ls-files | Select-String '(^|/)(\.env(?!\.example$)|\.venv/|data/|\.acceptance/|node_modules/|dist/|pdf2zh_files/)|\.(pyd|pdf|sqlite3?|db|log|pem|key|tgz|zip)(-|$)'
```

- 三个关键文件均应显示 `100644`。`160000` 代表只记录了嵌套仓库引用，本项目正常应无此项。若缺文件或类型不对，先停止提交并检查第 1 步。
- 应有 `.env.example`、`uv.lock`、`frontend/package-lock.json`、两份上游许可证和 [Windows 扩展构建步骤](WINDOWS_NATIVE.md)。本机编译的 `.pyd` 会嵌入用户目录等信息，默认排除，勿强制添加。
- 逐项查看暂存的文本改动。不要提交真实凭据、会话、数据库、用户论文、译文、日志、验收记录或备份。`.gitignore` 对已跟踪文件不生效，自定义业务目录也要另加规则。若密钥曾被公开，应立即更换。
- 核对 [素材与依赖](THIRD_PARTY_NOTICES.md)。公开分发前确认项目许可、第三方源码和二进制的分发条件，以及六张界面图片的使用范围。尚未确认时建议先保留为私有仓库。

## 3. 提交与推送

下面只是操作示例。先运行 [首页的开发检查](../README.md)，检查 Git 提交作者、远端地址和仓库可见性。示例仅适用于新建的 **空远端** 和本地 `main` 分支。远端已有历史时先核对分支和差异，避免覆盖他人提交。

```powershell
# 保存本次已核对的本地快照，检查分支和已有远端
git commit -m "Paper Reader 2.0.1: bilingual reader, translation queue and vocabulary review"
git branch --show-current
git remote -v
```

```powershell
# 仅在没有 origin 时添加。粘贴自己的仓库地址，不要把令牌写进地址
$remote = Read-Host '输入空远端仓库的 HTTPS 或 SSH 地址'
git remote add origin $remote
git remote -v
```

确认 `origin` 的地址正确、当前分支为 `main` 后，执行 `git push -u origin main` 将本地提交上传并设置跟踪分支。推送后可在新目录克隆，确认引擎源码和 `.env.example` 都在、真实 `.env` 和业务数据均不在。
