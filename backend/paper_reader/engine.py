"""在独立进程中运行一次 BabelDOC，并从同一任务导出网页及 PDF。"""
import asyncio
import ctypes
import importlib.util
import json
import logging
import multiprocessing
import os
import re
from contextlib import aclosing
import shutil
import sys
import threading
from functools import wraps
from pathlib import Path
from time import perf_counter

from .config import API_KEY, BASE_URL, DEFAULT_MODEL, LOW_MEMORY, ROOT
from .performance import Performance
from .structured import export_document

log = logging.getLogger(__name__)
ERROR_TEXT = {
    401: "翻译服务认证失败，请检查 DeepSeek API Key。论文已经保存。",
    402: "翻译账户余额不足，请检查 DeepSeek 账户余额。论文已经保存，可稍后重试。",
    429: "翻译请求过多，请稍后重试。",
    500: "翻译服务内部错误，请稍后重试。",
    503: "翻译服务暂时不可用，请稍后重试。",
}


def send(kind, **fields):
    print(json.dumps({"kind": kind, **fields}, ensure_ascii=True), flush=True)


def redact(error):
    detail = str(error)
    if API_KEY:
        detail = detail.replace(API_KEY, "[已隐藏]")
    return re.sub(r"(?i)\b(?:bearer\s+\S+|sk-[\w*-]+)", "[已隐藏]", detail)


def settings_for(output):
    from pdf2zh_next.config.model import PDFSettings, SettingsModel, TranslationSettings
    from pdf2zh_next.config.translate_engine_model import DeepSeekSettings

    provider = DeepSeekSettings(deepseek_model=DEFAULT_MODEL, deepseek_api_key=API_KEY).transform()
    provider.openai_base_url = BASE_URL
    provider.openai_timeout = 60
    provider._openai_extra_body = {"thinking": {"type": "disabled"}}
    qps = int(os.getenv("PAPER_READER_TRANSLATION_QPS", "4"))
    workers = int(os.getenv("PAPER_READER_REQUEST_WORKERS", "4"))
    if LOW_MEMORY:
        qps = max(1, min(qps, 2))
        workers = max(1, min(workers, 2))
    return SettingsModel(
        report_interval=.5,
        translate_engine_settings=provider,
        translation=TranslationSettings(
            lang_in="en", lang_out="zh", output=str(output),
            qps=qps,
            pool_max_workers=workers,
            term_pool_max_workers=workers,
            no_auto_extract_glossary=False, save_auto_extracted_glossary=True,
        ),
        pdf=PDFSettings(pages=None, translate_table_text=False, use_alternating_pages_dual=True),
    )


class ProviderErrorCapture:
    """记录明确的账户错误，阻止 Rust 回退后把部分输出当作完成。"""

    def __init__(self, performance, replay):
        self.error = None
        self.lock = threading.Lock()
        self.performance = performance
        self.replay = replay
        self.requests_closed = False
        self.request = threading.local()

    def install(self, translator_class):
        constructor = translator_class.__init__

        @wraps(constructor)
        def init(translator, *args, **kwargs):
            constructor(translator, *args, **kwargs)
            self.watch(translator)

        translator_class.__init__ = init
        for name in ("do_translate", "do_llm_translate"):
            setattr(translator_class, name, self.track_attempts(getattr(translator_class, name)))

    def track_attempts(self, operation):
        @wraps(operation)
        def translate(*args, **kwargs):
            self.request.attempts = 0
            try:
                return operation(*args, **kwargs)
            finally:
                self.request.attempts = 0

        return translate

    def watch(self, translator):
        metrics = self.performance
        client = translator.client
        handle = client.chat.completions.create
        cache_get = translator.cache.get
        client.max_retries = 0

        def get_cached(*args, **kwargs):
            value = cache_get(*args, **kwargs)
            with metrics.lock:
                metrics.counts["cache_hits" if value is not None else "cache_misses"] += 1
            return value

        def checked(*args, **kwargs):
            if self.requests_closed:
                raise RuntimeError("全文译文已经固定，PDF 生成阶段禁止请求模型")
            if self.replay:
                raise RuntimeError("离线模式禁止请求翻译 API")
            if self.error is not None:
                raise self.error
            attempt = getattr(self.request, "attempts", 0)
            self.request.attempts = attempt + 1
            with metrics.lock:
                metrics.counts["requests"] += 1
                metrics.counts["retries"] += int(attempt > 0)
                metrics.request_model = kwargs.get("model")
                metrics.thinking = (kwargs.get("extra_body") or {}).get("thinking", {}).get("type")
            start = perf_counter()
            try:
                response = handle(*args, **kwargs)
                with metrics.lock:
                    metrics.response_model = getattr(response, "model", None)
                    metrics.record_usage(getattr(response, "usage", None))
                return response
            except Exception as error:
                with metrics.lock:
                    metrics.counts["failures"] += 1
                if getattr(error, "status_code", None) in {401, 402}:
                    with self.lock:
                        if self.error is None:
                            self.error = error
                            send("account_error", code=error.status_code, request_id=getattr(error, "request_id", None))
                raise
            finally:
                with metrics.lock:
                    metrics.request_seconds += perf_counter() - start

        translator.cache.get = get_cached
        client.chat.completions.create = checked


def install_native_extension():
    """Windows 项目内加载同版本的阶段捕获扩展。"""
    path = ROOT / "vendor" / "babeldoc-stage-capture" / "_rust_il.pyd"
    if os.name != "nt" or not path.is_file():
        return
    import babeldoc

    name = "babeldoc._rust_il"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载 BabelDOC 原生扩展")
    native = importlib.util.module_from_spec(spec)
    sys.modules[name] = native
    spec.loader.exec_module(native)
    babeldoc._rust_il = native


def select_captures(config):
    lookup = config.get_stage_capture_file_path
    config.capture_stages = True
    config.get_stage_capture_file_path = lambda stage: (
        lookup(stage) if stage in {"styles", "translation"} else None
    )


def cached_only():
    """在独立恢复进程中复用原任务的缓存，禁止请求翻译 API。"""
    from pdf2zh_next.translator.translator_impl.openai import OpenAITranslator

    def cached(translator, text, ignore_cache=False, rate_limit_params=None):
        if text is None or (ignore_cache and text == "Hello"):
            return ""
        value = translator.cache.get(text)
        if value is None:
            raise RuntimeError("本地翻译缓存缺少该段落")
        return value

    OpenAITranslator.translate = cached
    OpenAITranslator.llm_translate = cached


def release_layout_after_use(high_level, onnx_model):
    from babeldoc.docvision.doclayout import DocLayoutModel

    trim = getattr(ctypes.CDLL(None), "malloc_trim", None)

    class ReleasingLayoutService(high_level.LayoutService):
        def __init__(self, config, pdf, font_mapper=None):
            if config.doc_layout_model is None:
                config.doc_layout_model = DocLayoutModel.load_available()
            super().__init__(config, pdf, font_mapper)

        def close_process_pool(self):
            super().close_process_pool()
            if (self.generator is None and self.config.split_strategy is None
                    and isinstance(self.model, onnx_model)):
                self.model = None
                self.config.doc_layout_model = None
                if trim is not None:
                    trim(0)

    high_level.LayoutService = ReleasingLayoutService


def measure_babeldoc(performance):
    import onnxruntime
    from babeldoc.docvision.doclayout import OnnxModel
    from babeldoc.format.pdf import high_level
    from babeldoc.rust_writer_service import WriterFileService

    performance.wrap(high_level, "create_document_run_context", "babeldoc_fonts_and_context")
    for method in ("subset_mono", "save_mono"):
        performance.wrap(WriterFileService, method, "mono_pdf_operations")
    for method in ("make_alternating", "make_side_by_side", "save_dual"):
        performance.wrap(WriterFileService, method, "dual_pdf_operations")
    performance.wrap(OnnxModel, "__init__", "babeldoc_layout_model_load")
    threads = int(os.getenv("PAPER_READER_LAYOUT_THREADS", "4"))
    if LOW_MEMORY:
        import cv2

        cv2.setNumThreads(1)
        threads = max(1, min(threads, 2))
        if sys.platform == "linux":
            from babeldoc.format.pdf.document_il.backend import pdf_creater

            # Use the start method selected by BabelDOC's own Linux CLI.
            pdf_creater.Process = multiprocessing.get_context("forkserver").Process
            release_layout_after_use(high_level, OnnxModel)
    if (not LOW_MEMORY and os.name != "nt") or threads <= 0:
        return
    load = OnnxModel.__init__
    session = onnxruntime.InferenceSession

    @wraps(load)
    def load_with_threads(model, path):
        def create(*args, providers=None, **kwargs):
            if providers == ["CPUExecutionProvider"]:
                options = onnxruntime.SessionOptions()
                options.intra_op_num_threads = threads
                if LOW_MEMORY:
                    options.inter_op_num_threads = 1
                    # Linux 下布局模型逐页使用相同大小的输入。复用推理缓冲区，
                    # 避免每页重复分配大块内存；布局结束后仍会释放整个模型。
                    options.enable_cpu_mem_arena = sys.platform == "linux"
                    options.enable_mem_pattern = False
                return session(*args, providers=providers, sess_options=options, **kwargs)
            return session(*args, providers=providers, **kwargs)

        # This constructor runs once, before any layout or request pool starts.
        onnxruntime.InferenceSession = create
        try:
            load(model, path)
        finally:
            onnxruntime.InferenceSession = session

    OnnxModel.__init__ = load_with_threads


async def translate(source: Path, output: Path, performance):
    send("worker_started")
    with performance.measure("worker_imports_and_native_load"):
        install_native_extension()
        from babeldoc import _rust_il
        from babeldoc.format.pdf import high_level
        from pdf2zh_next.high_level import create_babeldoc_config
        from pdf2zh_next.translator.translator_impl.openai import OpenAITranslator

    if not _rust_il.stage_capture_enabled():
        raise RuntimeError("当前 BabelDOC 原生扩展未启用 stage-capture，无法生成网页阅读快照")
    measure_babeldoc(performance)

    if not API_KEY:
        raise RuntimeError("请在项目 .env 中配置 DEEPSEEK_API_KEY，保存后重启服务")
    replay = "--cache-only" in sys.argv
    if replay:
        cached_only()
    account = ProviderErrorCapture(performance, replay)
    account.install(OpenAITranslator)
    with performance.measure("worker_translator_and_config"):
        settings = settings_for(output)
        config = create_babeldoc_config(settings, source)
    workdir = output / "ir"
    workdir.mkdir(exist_ok=True)
    config.working_dir = workdir
    # 由本进程在导出完成后清理，防止 BabelDOC 先移除 IR。
    config._is_temp_dir = False
    config.save_auto_extracted_glossary = True
    select_captures(config)
    # The native stage bridge waits for stage_start before it enters Typesetting.
    # At this point both whole-document captures are closed and no writer has run.
    reading = None

    def publish_reading():
        nonlocal reading
        if reading is not None:
            return
        if account.error:
            raise account.error
        account.requests_closed = True
        send("progress", stage="生成阅读数据")
        with performance.measure("structured_json_export"):
            document = export_document(source, output, workdir)
        reading = {
            "title": (document.get("title") or {}).get("original_text"),
            "translated_blocks": document["translated_blocks"],
        }
        send("reading_ready", **reading)

    class ReadingFirstMonitor(high_level.ProgressMonitor):
        def stage_start(self, stage_name, total):
            if stage_name == "Typesetting" and config.split_strategy is None:
                publish_reading()
            return super().stage_start(stage_name, total)

    high_level.ProgressMonitor = ReadingFirstMonitor
    result = None
    stage_starts = {}
    stage_end = {}
    async with aclosing(high_level.async_translate(config)) as events:
        async for event in events:
            kind = event["type"]
            if kind.startswith("progress_"):
                stage = event.get("stage")
                key = (event.get("part_index"), stage)
                now = perf_counter()
                if kind == "progress_start":
                    prior = stage_end.pop(key[0], None)
                    if prior:
                        previous, ended_at = prior
                        gap = now - ended_at
                        if stage == "Typesetting":
                            gap -= performance.operations["structured_json_export"]
                        performance.stage_gaps[f"{previous} -> {stage}"] += max(0, gap)
                    stage_starts[key] = now
                elif kind == "progress_end" and key in stage_starts:
                    performance.stages[stage] += now - stage_starts.pop(key)
                    stage_end[key[0]] = (stage, now)
                send("progress", stage=event.get("stage"), progress=event.get("overall_progress", 0))
            elif kind == "error":
                raise account.error or RuntimeError(str(event.get("error")))
            elif kind == "finish":
                result = event["translate_result"]
                break
    if account.error:
        raise account.error
    if result is None:
        raise RuntimeError("BabelDOC 未返回翻译结果")
    publish_reading()
    if not result.mono_pdf_path or not result.dual_pdf_path:
        raise RuntimeError("BabelDOC 未生成单语及双语 PDF")
    send("finished",
         files={"mono": Path(result.mono_pdf_path).name, "dual": Path(result.dual_pdf_path).name,
                "glossary": Path(result.auto_extracted_glossary_path).name if result.auto_extracted_glossary_path else None},
         **reading, pdf_diagnostic=False, metrics=performance.report())


def main():
    source, output = map(lambda value: Path(value).resolve(), sys.argv[1:3])
    performance = Performance()
    try:
        asyncio.run(translate(source, output, performance))
    except Exception as error:
        code = getattr(error, "status_code", None)
        detail = redact(error)
        request_id = getattr(error, "request_id", None)
        send("failed", code=code, request_id=request_id,
             detail=detail, message=ERROR_TEXT.get(code, detail[:400]), metrics=performance.report())
        return 1
    finally:
        if "--keep-ir" not in sys.argv:
            shutil.rmtree(output / "ir", ignore_errors=True)
    return 0


if __name__ == "__main__":
    # 上游的完整异常由异常事件记录。屏蔽 SDK 低层请求日志以免泄露认证信息。
    logging.disable(logging.CRITICAL)
    sys.exit(main())

