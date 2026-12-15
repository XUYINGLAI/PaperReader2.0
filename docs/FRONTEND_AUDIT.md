# Paper Reader 2.0 前端版本排查与本机更新

> 本文保留一次历史构建排查。文中的构建标识、素材和 Linux 镜像限制均属于当时环境。当前 Dockerfile 已编译并检查阶段捕获扩展，后续验证见 [性能记录](PERFORMANCE.md)。

## 根因

8088 对应的 Nginx 容器中，更新前的 `index.html` 与 Project2 本机 `frontend/dist/index.html` 都引用 `index-D0tnVUng.js` 和 `index-CBKssZ6s.css`。容器没有用挂载覆盖 `/usr/share/nginx/html`。Dockerfile 已在正确的 `frontend` 目录执行 Vite 并复制 `/ui/dist`。实际入口是 Project2 的 `frontend/index.html → src/main.ts → App.vue → pages/Home.vue`。原源码的根路由只有一个，首页是之前的横幅和四项统计版。Project1 的工作台界面不在该入口链上，无缓存重建仍会生成原界面。前端没有 Service Worker 注册代码，新浏览器上下文也没有该站点的注册项。

## 与 Project1 的对应

| 检查项 | Project1 | Project2 当前实现 |
| --- | --- | --- |
| 目录、入口与路由 | `main.js`、`router.js`、`views`，使用 hash | 保留 Vue Router 与现有深链。兼容 Project1 的论文列表、阅读和词库旧链接 |
| 首页与应用外壳 | 新建阅读入口、三个统计卡、最近阅读、竖向导航 | 按该工作台结构调整；保留本地 PDF 批量上传及各页可爱表情 |
| 论文列表 | `PaperCard` 的状态、真实阅读进度、主操作和更多菜单 | 移植组件并对接 Project2 文件下载、论文状态和词库关联 |
| 连续阅读、目录和字号 | `ReaderLayout`、`OutlineSidebar`、`ReaderToolbar`、阅读锚点 | 复用现有移植组件。迁移滚动锚点的缓存节点与二分定位，目录跳转支持系统减少动态效果偏好 |
| 双语结构和 PDF | `BlockRenderer`、`BilingualBlock`；浏览器原生 PDF 预览 | 四种模式共用同一份结构化文本。保留图表、公式资源，原 PDF 由 `OriginalPdfPane` 打开 |
| 划词和复习 | `useWordSelection`、`WordPopover`、`ReviewCard` | 移植浮卡定位和关闭交互、复习翻卡及 1/2/3 键评分。适配 Project2 的词义、例句与复习 API |

Project2 保留 PDFMathTranslate-next、BabelDOC、固定 DeepSeek Flash、批量队列、逐篇状态、阅读优先、已有 PDF 产物和 SQLite 单词本。Project1 的 URL 导入依赖它自己的后端，Project2 保持本地 PDF 上传入口。本次未更改后端源码或用户数据卷。

## 改动范围

- 应用与页面：`frontend/src/App.vue`、`main.ts`、`pages/Home.vue`、`Library.vue`、`Reader.vue`、`Review.vue`、`Settings.vue`、`style.css`。
- 新接入组件：`components/common/ProgressBar.vue`、`components/papers/PaperCard.vue`、`components/reader/WordPopover.vue`、`components/review/ReviewCard.vue`。
- 构建和缓存：`frontend/vite.config.ts`、`package.json`、`package-lock.json`、`Dockerfile`、`deploy/default.conf.template`。保留 Compose 端口、挂载和健康检查。
- 从活跃前端移出 `PdfPage.vue`、`LocalNailong.vue`、`scripts/pdf-assets.mjs`、`public/pdfjs/`、`public/nailoong/`。原因分别是单页 PDF 组件无引用、页面已改用 PageSticker、对应构建步骤和静态资源随之废弃。可回查的备份在 `.acceptance/frontend-legacy/`，Docker 上下文排除了该目录。

## 以后更新前端

在 PaperReader2.0 根目录运行以下命令。只有依赖变更或需要核对完整构建时才需要再次运行 `npm ci`。

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
docker compose config --quiet
docker compose build frontend
docker compose up -d --force-recreate --no-deps frontend
docker compose ps
```

打开 8088 的设置页面核对“前端构建”，或在登录后打开 `/build-info.json`。也可以执行 `docker compose exec frontend cat /usr/share/nginx/html/build-info.json`。构建号是前端输入文件的散列，在 HTML 元标签、设置页和 JSON 文件一致。HTML 每次重新验证，带散列的 JS 和 CSS 使用长期私有缓存，构建元数据不缓存。

## Linux 后端的独立限制

当前已运行的 Linux 镜像执行 `_rust_il.stage_capture_enabled()` 返回 `False`。健康检查只读取 `/api/health`，这个结果不能证明新论文可在 Linux 生成网页 IR。单独修复事项是为同版本 BabelDOC 提供启用 `stage-capture` 的 Linux 原生扩展，并在离线缓存条件下重新验收完整流程。本次前端容器重建保留了原 Linux 后端容器和数据卷。

## 本机验收记录

- 最终构建标识 `4ec181a925d4`。本机构建产物、8088 HTML 元标签、Nginx 文件和设置页使用同一标识。
- `npm ci`、`npm run build`、`docker compose config --quiet`、无缓存前端镜像构建及 `nginx -t` 通过。前端单独重建后两个容器均为 Healthy，后端容器 ID 保持一致。
- 在 8088 的新浏览器上下文确认新版工作台、页面入口、表情资源、缓存响应头和后端健康接口。真实 Docker 应用库在验收时为空。阅读及写入验证接隔离的 Windows 后端和 SQLite 库，确认论文库菜单、原 PDF、连续滚动、目录定位、字号、四种阅读显示、带论文来源的单词收藏，以及键盘复习与保存评分。
- 隔离后端用 20 页样本完成批量上传、已有论文去重和独立翻译任务。任务启动后 41.72 秒阅读就绪、49.57 秒两份 PDF 就绪，缓存命中 244 次，DeepSeek 请求 0 次。这组结果不代表当前 Linux 后端镜像能完成新翻译。
