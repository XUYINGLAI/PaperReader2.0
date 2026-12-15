# 第三方组件与素材

[返回首页](../README.md) · [仓库维护](REPOSITORY.md)

## 翻译引擎与原生扩展

| 组件 | 来源和版本 | 本项目使用方式 |
| --- | --- | --- |
| PDFMathTranslate-next | [基准提交 07022b4](https://github.com/PDFMathTranslate-next/PDFMathTranslate-next/tree/07022b4d8585330c6b8413dd2cea9d203d1efb36) · 2.10.2 · [AGPL-3.0 许可文本](../vendor/PDFMathTranslate-next/LICENSE) | 以本地路径安装。`pdf2zh_next/const.py` 支持通过 `PAPER_READER_GRADIO_CONFIG_DIR` 指定配置目录。 |
| BabelDOC | [0.7.1 源码发行包](https://pypi.org/project/BabelDOC/0.7.1/#files) · [AGPL-3.0 许可文本](../vendor/babeldoc-stage-capture/LICENSE) | 用于版面识别、翻译和排版，启用 `stage-capture` 导出网页阅读所需的数据。 |

- Windows x64 使用 [本机编译](WINDOWS_NATIVE.md) 的 `_rust_il.pyd`。仓库不包含该二进制。[构建记录](../vendor/babeldoc-stage-capture/README.md) 保留了源码包与一次历史构建的 SHA-256、编译器和参数。
- Linux 容器从源码构建同版本扩展。[Dockerfile](../Dockerfile) 中包含源码下载地址、摘要校验和编译步骤，构建时应用 [流式导出调整](../deploy/babeldoc_stream_capture.py)。
- Python 依赖包括 FastAPI、SQLAlchemy、Gradio、PyMuPDF 和 ijson，版本以 [uv.lock](../uv.lock) 为准。前端使用 Vue、Vue Router、Pinia、TypeScript 和 Vite，版本以 [package-lock.json](../frontend/package-lock.json) 为准。各组件的许可和声明见其发行包。

## 界面图片与测试材料

当前页面使用 [frontend/public/stickers](../frontend/public/stickers/) 下的 `lulu-snow-1.jpg` 至 `lulu-snow-6.jpg`。这些图片供项目界面使用，仓库中没有附带可供公众再次分发的授权文件。对外发布前请核实授权范围，或替换为有明确分发许可的素材。构建过程会读取该目录生成前端标识，更换素材时同步检查网页图标和页面引用。

性能记录中的论文只用于说明样本和测试条件。用户上传的 PDF、翻译产物、模型、字体缓存、数据库和本地验收目录不随项目源码提交。

## 分发前核对

本清单记录组件来源和现有许可文件。当前根目录尚未单独指定 Paper Reader 自有代码的许可。公开发布源码、二进制或提供网络服务前，请核对第三方组件的许可条款、对应源码、修改说明和素材授权，保留原作者署名及许可文本。
