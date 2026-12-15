# 上游源码审查

- 上游基线为 [PDFMathTranslate-next](https://github.com/PDFMathTranslate-next/PDFMathTranslate-next) 的 `main` 分支快照。
- PDFMathTranslate-next 2.10.2，提交 `07022b4d8585330c6b8413dd2cea9d203d1efb36`。隔离副本在 `vendor/PDFMathTranslate-next`，保留上游 AGPL-3.0 许可。主仓库选取构建及运行所需的源码，详见 [仓库维护](REPOSITORY.md)。
- 上游支持 Python 3.10–3.13、BabelDOC 0.7.1 至 0.8.0 之前。本项目使用本机 Python 3.12.10，锁定 BabelDOC 0.7.1。
- `pdf2zh_next/main.py` 是 CLI 入口，处理预热、参数和 GUI 分流。`gui.py` 是独立 Gradio 页面，接收上传、构造设置，并用异步翻译任务更新进度和下载链接。副本仍可独立运行 `uv run pdf2zh --gui`。
- `config/model.py` 定义 `SettingsModel`、`TranslationSettings` 和 `PDFSettings`。`config/translate_engine_model.py` 的 `DeepSeekSettings` 默认模型是 `deepseek-chat`，转成上游 OpenAI 设置，默认地址是 `https://api.deepseek.com/v1`。
- `high_level.py` 的 `do_translate_async_stream(settings, path)` 默认使用子进程调用 BabelDOC。事件包括 `stage_summary`、`progress_start`、`progress_update`、`progress_end`、`finish`、`error`。返回的 `translate_result` 是对象，包含 mono、dual、术语 CSV 路径及生成统计。
- 单语输出用于同步阅读。双语输出明确配置为原文页和译文页交替，成品提供单独下载。术语 CSV 由原引擎生成。取消时向上游消费协程传播取消。
- 复用公式与插图保护、段落分析及最小文本长度。PDF 内可识别文字由原引擎处理，嵌在位图里的文字随原图保留。表格文字识别为上游实验选项，扫描件支持受文本层限制。
- 上游 Dockerfile 使用 Debian slim、图形运行库，带 Gradio 启动及 BabelDOC 预热。新容器入口使用 FastAPI，业务数据与上游缓存分别管理。
