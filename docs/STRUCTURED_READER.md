# 结构化阅读器重构与本地验收

> 本文记录早期 Windows 样本的重构与验收。示例数据保存在测试环境中，首次安装不会自带这些论文。当前启动与配置见 [项目首页](../README.md)。

## 修改范围

只在 `PaperReader2.0` 修改代码。Project1 和 PDFMathTranslate-next 原始目录仅用于读取。Dockerfile 和已有部署文件保留，本轮只运行 Windows 本地服务。

| 位置 | 变更 |
| --- | --- |
| `start_web.py` | 用一个本地服务提供构建后的 Vue 网页与 API |
| `backend/paper_reader/engine.py`、`structured.py` | 固定 DeepSeek Flash，调用原版配置和 BabelDOC，捕获结构化快照并导出阅读数据 |
| `backend/paper_reader/main.py`、`translation.py` | 批量上传、自动排队、去重、暂停、取消、重试、论文文件及阅读数据接口 |
| `backend/paper_reader/db.py`、`library.py`、`vocabulary.py` | SQLite 增量迁移、阅读位置、关联单词、来源上下文及复习 |
| `frontend/src/pages/Reader.vue`、`components/reader/`、`composables/useWordSelection.js` | 复用 Project1 的 ReaderLayout、ReaderToolbar、OutlineSidebar、BlockRenderer、BilingualBlock、图片及各块组件、划词逻辑 |
| `frontend/src/pages/{Upload,Tasks,Library,Settings,Words,WordDetail}.vue`、`App.vue` | 适配上传和任务流程、论文管理、单词来源筛选和左侧导航 |
| `frontend/src/components/upload/DropZone.vue`、`frontend/src/styles/` | 复用 Project1 拖拽组件及阅读样式、颜色令牌，改为多 PDF 上传 |
| `vendor/babeldoc-stage-capture/` | BabelDOC 0.7.1 同版 Windows 阶段捕获扩展 |
| `recover_cached_paper.py` | 将已核对的本地 PDF、JSON、术语及资源挂接到已有论文记录 |

## 解析与翻译

PDFMathTranslate-next 负责初始化原版翻译配置与 OpenAI 兼容的 DeepSeek 适配器，BabelDOC 执行 PDF 解析、版面识别、段落和公式分析、术语提取、翻译及 PDF 排版。应用使用 DeepSeek 官方模型标识 `deepseek-flash`，并在 SDK 请求体关闭思考模式。用户请求不能覆盖服务、模型、语言或页码。

BabelDOC 的 styles 和 translation 阶段快照按原始页号及同一次运行的段落 ID 关联，中英内容来自同一次引擎执行。网页块另有稳定 ID、坐标、页码和章节字段。利用原版版面分类截取图片、复杂公式及图表区域，保留原文中无法可靠恢复的公式表达。章节从原文标签、编号和可用 PDF 书签推导。双栏使用区域及列间间隔判断。对于未获得可用对应译文的块，网页保留原文并显示状态。

每个完成任务保存 `document.json`、`assets/`、`*.mono.pdf`、`*.dual.pdf`、`*.glossary.csv`。阅读进度、词库和任务信息进入 SQLite。上传以文件 SHA-256 去重，打开阅读页只读存量，PDF 输出和网页数据共用翻译结果。

恢复已中断的验收使用了同一模型的本地缓存。恢复进程没有调用 DeepSeek 翻译 API。阶段捕获使用同版本原生扩展，PDF 写入使用生产模式。此次单语译文 20 页，交替原文与译文的双语版 40 页。

## 已验证

- 实例 `symmetry-11-00694.pdf` 已在现有论文库接回。结构化输出覆盖全部 20 页，含 246 个块，其中 166 个块含中文。单语结果的 15 个原图位图实例均可按像素摘要与原文匹配。已查看首页文字及包含反应示意图的第 2 页，原版式 PDF 没有调试标记。
- 两份真实 PDF 在隔离库中一次上传，分配独立任务并共享批次。核对了自动入队、等待状态、同内容重传去重、任务取消、失败重试、保存原件，以及拒绝模型和页码覆盖参数。缺少 Key 的失败为实测，402 暂停通过隔离库状态验证。
- Windows 本机前端验证了连续正文、目录定位、三种模式、字号、阅读位置刷新恢复、目录折叠和页面本地素材。切换阅读模式和滚动没有提交翻译。
- 用真实论文例句验证收藏、大小写去重、来源论文筛选、复习调度及重启后的词库与例句。前端 TypeScript 检查和生产构建通过。
- 队列的付费请求没有为此次验收重跑。完整 PDF 与结构化数据来自上一轮 DeepSeek Flash 结果及本地缓存恢复。新任务可由正常上传入口自动提交。

## 边界

- 未逐条人工对照全文译文。PDF 参考文献、短片段和本次没有可靠配对的段落可能保留英文。跨页标题有时会被上游拆开。分栏、章节和视觉区域的识别仍应结合陌生版式确认。
- 网页图表优先展示原始截图。位图内嵌英文随原图保存。当前没有额外 OCR。
- 此轮未再为字典释义调用付费 API。收藏时保存实际英文例句与对应中文段落，界面注明上下文粒度。已有词条与 glossary 释义可以直接复用。
- 封装与验收范围为 Windows x64 本地。批次并发上限可调为 2，实际验收使用默认值 1。
