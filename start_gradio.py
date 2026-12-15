"""用 Windows 本地地址启动上游 Gradio 界面。"""
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT = Path(__file__).resolve().parent
CONFIG = PROJECT / "data" / "upstream_config"


def main() -> None:
    # 上游使用相对路径保存译文。始终以项目根目录作为工作目录。
    os.chdir(PROJECT)
    load_dotenv(PROJECT / ".env")
    sys.path.insert(0, str(PROJECT / "vendor" / "PDFMathTranslate-next"))
    os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
    os.environ["PAPER_READER_GRADIO_CONFIG_DIR"] = str(CONFIG)

    from pdf2zh_next.const import DEFAULT_CONFIG_FILE

    # 首次启动复用现有 DeepSeek 配置。后续由原版 Gradio 负责服务选择和设置保存。
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
    if not DEFAULT_CONFIG_FILE.is_file() and api_key and base_url == "https://api.deepseek.com/v1":
        os.environ.setdefault("PDF2ZH_DEEPSEEK", "true")
        os.environ.setdefault("PDF2ZH_DEEPSEEK_API_KEY", api_key)
        model = os.getenv("DEEPSEEK_MODEL", "").strip()
        if model:
            os.environ.setdefault("PDF2ZH_DEEPSEEK_MODEL", model)

    from babeldoc.assets.assets import warmup
    from pdf2zh_next.gui import demo, pdf_preview_allowed_paths

    warmup()
    # 原版 setup_gui 首选监听所有接口，并在失败时可能开启共享链接。本地入口直接启动同一个 demo。
    demo.launch(
        server_name="127.0.0.1",
        server_port=7860,
        share=False,
        inbrowser=False,
        debug=True,
        allowed_paths=[str(path) for path in pdf_preview_allowed_paths],
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    for name in ("httpx", "httpcore", "openai"):
        logging.getLogger(name).setLevel(logging.WARNING)
    main()
