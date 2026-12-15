"""SQLite 持久队列和受限翻译子进程。"""
import asyncio
import csv
import json
import logging
import os
import signal
import sys
import time
from contextlib import suppress
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import API_KEY, LOW_MEMORY, ROOT, data_file
from .db import Paper, QueueControl, TranslationTask, engine, utc_now
from .performance import ProcessTreeMemory, cgroup_oom_kills

logger = logging.getLogger(__name__)
TERMINAL = {"completed", "failed", "cancelled"}
IN_FLIGHT = {"queued", "running"}
TASK_WORKERS = 1 if LOW_MEMORY else max(1, min(2, int(os.getenv("PAPER_READER_TASK_WORKERS", "1"))))
STAGES = {
    "Parse PDF and Create Intermediate Representation": "解析 PDF",
    "DetectScannedFile": "检查扫描页",
    "Parse Page Layout": "分析页面布局",
    "Parse Table": "分析表格",
    "Parse Paragraphs": "识别段落",
    "Parse Formulas and Styles": "识别公式和样式",
    "Automatic Term Extraction": "提取术语",
    "Add Fonts": "嵌入字体",
    "Generate drawing instructions": "生成页面绘制信息",
    "Subset font": "优化嵌入字体",
    "Translate Paragraphs": "翻译正文",
    "Save PDF": "保存 PDF",
    "Typesetting": "生成译文排版",
    "生成阅读数据": "生成阅读数据",
}


async def stop_worker(process):
    if process is None or process.returncode is not None:
        return
    if os.name == "nt":
        killer = await asyncio.create_subprocess_exec(
            "taskkill.exe", "/PID", str(process.pid), "/T", "/F",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        await killer.wait()
        with suppress(ProcessLookupError):
            process.kill()
    else:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    await process.wait()


def task_view(record, paper):
    fields = ("id", "paper_id", "batch_id", "status", "progress", "current_stage", "error_message",
              "error_code", "request_id", "created_at", "finished_at", "peak_memory_mib")
    result = {field: getattr(record, field) for field in fields}
    for field in ("created_at", "finished_at"):
        if result[field]:
            result[field] = result[field].isoformat() + "Z"
    result["stage_history"] = json.loads(record.stage_history_json or "[]")
    result["reading_ready"] = bool(paper.document_path)
    result["pdf_ready"] = bool(paper.translated_pdf_path and paper.dual_pdf_path)
    return result


def glossary_entries(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            word, definition = (row.get("source") or "").strip(), (row.get("target") or "").strip()
            if word and definition:
                yield word, definition


class TranslationManager:
    def __init__(self):
        self.active = {}
        self.events = {}
        self.scheduler = None
        self.wakeup = None
        self.closing = False

    def publish(self, task_id, data):
        for subscriber in tuple(self.events.get(task_id, ())):
            if subscriber.full():
                subscriber.get_nowait()
            subscriber.put_nowait(data)

    def update(self, task_id, *, artifacts=None, final_timings=None, **changes):
        started = time.perf_counter()
        with Session(engine) as db:
            task = db.get(TranslationTask, task_id)
            if task is None:
                return
            paper = db.get(Paper, task.paper_id)
            stage = changes.get("current_stage")
            if stage and changes.get("status", task.status) == "running":
                history = json.loads(task.stage_history_json or "[]")
                if not history or history[-1]["name"] != stage:
                    history.append({"name": stage, "started_at": utc_now().isoformat() + "Z"})
                    task.stage_history_json = json.dumps(history, ensure_ascii=False)
            for key, value in (artifacts or {}).items():
                setattr(paper, key, value)
            for key, value in changes.items():
                setattr(task, key, value)
            paper.translation_status = task.status
            paper.translation_progress = task.progress
            paper.current_stage = task.current_stage
            if task.status in TERMINAL:
                task.finished_at = utc_now()
            view = task_view(task, paper)
            if final_timings is not None:
                db.flush()
                final_timings["output_db_seconds"] = time.perf_counter() - started
                task.duration_json = json.dumps(final_timings, ensure_ascii=False)
            db.commit()
        self.publish(task_id, view)

    def record_upload(self, tasks, batch_timings):
        if not tasks:
            return
        try:
            with Session(engine) as db:
                for task_id, staging_seconds in tasks:
                    task = db.get(TranslationTask, task_id)
                    if task:
                        task.duration_json = json.dumps({"upload": {
                            **batch_timings, "file_staging_seconds": staging_seconds,
                        }})
                db.commit()
        except Exception:
            logger.exception("无法记录上传耗时")

    async def start(self):
        self.closing = False
        self.wakeup = asyncio.Event()
        with Session(engine) as db:
            interrupted = db.execute(
                select(TranslationTask.id, Paper.document_path).join(Paper)
                .where(TranslationTask.status == "running")
            ).all()
        for task_id, document_path in interrupted:
            self.update(task_id, status="failed",
                        current_stage="PDF 生成中断" if document_path else "运行中断",
                        error_message="服务已重启，已保存的阅读数据仍可使用" if document_path
                        else "服务已重启，论文已经保存，可重试")
        self.scheduler = asyncio.create_task(self.schedule())
        self.wakeup.set()

    def enqueue(self, db, paper, batch_id=None, *, retry=False):
        attempts = select(TranslationTask).where(TranslationTask.paper_id == paper.id)
        existing = db.scalar(attempts.order_by(TranslationTask.created_at.desc()).limit(1))
        if existing and existing.status in IN_FLIGHT:
            return existing
        if paper.document_path and not retry:
            return existing
        if retry:
            if paper.document_path:
                raise HTTPException(409, "全文已可阅读，不能重新提交全文翻译")
            batch_id = db.scalar(attempts.with_only_columns(TranslationTask.batch_id)
                                 .where(TranslationTask.batch_id.is_not(None))
                                 .order_by(TranslationTask.created_at).limit(1))
            gate = db.get(QueueControl, 1)
            if gate:
                db.delete(gate)
        task = TranslationTask(
            id=uuid4().hex, paper_id=paper.id, batch_id=batch_id, status="queued", current_stage="等待处理",
        )
        paper.translation_status = "queued"
        paper.translation_progress = 0
        paper.current_stage = "等待处理"
        db.add(task)
        db.flush()
        return task

    def signal(self):
        if self.wakeup is not None:
            self.wakeup.set()

    async def schedule(self):
        while not self.closing:
            await self.wakeup.wait()
            self.wakeup.clear()
            available = TASK_WORKERS - len(self.active)
            if available <= 0:
                continue
            with Session(engine) as db:
                if db.get(QueueControl, 1):
                    continue
                tasks = db.scalars(select(TranslationTask).where(TranslationTask.status == "queued")
                                  .order_by(TranslationTask.created_at).limit(available)).all()
                scheduled = [(task.id, task.paper_id, db.get(Paper, task.paper_id).original_pdf_path)
                             for task in tasks]
            for task_id, paper_id, original in scheduled:
                self.update(task_id, status="running", current_stage="准备翻译")
                self.active[task_id] = asyncio.create_task(self.run(task_id, paper_id, original))

    def pause(self, code):
        with Session(engine) as db:
            db.merge(QueueControl(id=1, code=code))
            db.commit()

    async def run(self, task_id, paper_id, original):
        output = data_file(f"outputs/{paper_id}/{task_id}")
        process = None
        started = time.perf_counter()
        with Session(engine) as db:
            task = db.get(TranslationTask, task_id)
            timings = json.loads(task.duration_json or "{}")
            timings["queue_seconds"] = max(0, (utc_now() - task.created_at).total_seconds())
        previous = None
        result = failure = None
        reading_ready = False
        try:
            if not API_KEY:
                self.update(task_id, status="failed", current_stage="缺少翻译配置",
                            error_message="请在项目 .env 配置 DEEPSEEK_API_KEY 并重启。论文已保存。",
                            duration_json=json.dumps(timings, ensure_ascii=False))
                return
            output.mkdir(parents=True)
            logs = data_file(f"logs/{task_id}.log")
            oom_before = cgroup_oom_kills()
            env = os.environ.copy()
            if LOW_MEMORY:
                env.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                           RAYON_NUM_THREADS="2", MALLOC_ARENA_MAX="2")
            with logs.open("wb") as stderr:
                process = await asyncio.create_subprocess_exec(
                    sys.executable, "-m", "backend.paper_reader.engine", str(data_file(original)), str(output),
                    cwd=ROOT, stdout=asyncio.subprocess.PIPE, stderr=stderr, limit=1024 * 1024,
                    env=env, start_new_session=os.name != "nt",
                )
                with ProcessTreeMemory(process.pid) as memory:
                    async for raw in process.stdout:
                        try:
                            event = json.loads(raw)
                            kind = event["kind"]
                        except (ValueError, KeyError, TypeError):
                            continue
                        if kind == "worker_started":
                            timings["worker_launch_seconds"] = time.perf_counter() - started
                        elif kind == "progress":
                            stage = STAGES.get(event["stage"], "处理论文")
                            percent = min(99, max(0, int(event.get("progress") or 0)))
                            if previous:
                                percent = max(previous[1], percent)
                            if (stage, percent) != previous:
                                self.update(task_id, progress=percent, current_stage=stage)
                                previous = (stage, percent)
                        elif kind == "reading_ready":
                            document = output / "document.json"
                            if not document.is_file():
                                raise RuntimeError("翻译进程未写入阅读数据")
                            artifacts = {"document_path": document.relative_to(data_file(".")).as_posix()}
                            with Session(engine) as db:
                                paper = db.get(Paper, paper_id)
                                if event.get("title") and paper.title == paper.original_filename[:-4]:
                                    artifacts["title"] = event["title"][:250]
                            timings["reading_ready_seconds"] = time.perf_counter() - started
                            self.update(task_id, artifacts=artifacts, current_stage="可阅读，正在生成 PDF",
                                        duration_json=json.dumps(timings, ensure_ascii=False))
                            reading_ready = True
                        elif kind == "finished":
                            result = event
                        elif kind == "failed":
                            failure = event
                        elif kind == "account_error":
                            self.pause(event["code"])
                    await process.wait()
            performance = (failure or result or {}).get("metrics", {})
            timings.update(performance)
            peak = memory.peak_mib
            timings["worker_peak_rss_mib"] = peak
            timings["worker_exit_code"] = process.returncode
            oom_after = cgroup_oom_kills()
            if oom_before is not None and oom_after is not None:
                timings["container_oom_kills"] = max(0, oom_after - oom_before)
            timings["processing_seconds"] = time.perf_counter() - started
            if failure:
                logger.warning("任务 %s DeepSeek/BabelDOC 失败，request_id=%s: %s",
                               task_id, failure.get("request_id"), failure.get("detail", ""))
                if failure.get("code") in {401,402}:
                    self.pause(failure["code"])
                self.update(task_id, status="failed",
                            current_stage="PDF 生成失败" if reading_ready else "处理失败",
                            error_message=failure.get("message"),
                            error_code=failure.get("code"), request_id=failure.get("request_id"), peak_memory_mib=peak,
                            duration_json=json.dumps(timings, ensure_ascii=False))
                return
            if not result or process.returncode or not reading_ready:
                logger.warning("任务 %s 工作进程提前退出，退出码 %s，容器 OOM 计数增量 %s",
                               task_id, process.returncode, timings.get("container_oom_kills"))
                reason = ("容器内存达到上限，翻译进程被系统终止"
                          if process.returncode == -9 and timings.get("container_oom_kills")
                          else f"翻译进程提前退出（退出码 {process.returncode}）")
                self.update(task_id, status="failed",
                            current_stage="PDF 生成失败" if reading_ready else "处理失败",
                            error_message=reason + ("，已保存的阅读数据仍可使用" if reading_ready
                                                    else "，论文已保存，可重试"),
                            peak_memory_mib=peak, final_timings=timings)
                return
            files = result["files"]
            artifacts = {"pdf_diagnostic": bool(result.get("pdf_diagnostic"))}
            for col, filename in (("translated_pdf_path", files.get("mono")), ("dual_pdf_path", files.get("dual")),
                                  ("glossary_path", files.get("glossary"))):
                if filename:
                    path = output / filename
                    if not path.is_file():
                        raise RuntimeError(f"缺少翻译产物 {filename}")
                    artifacts[col] = path.relative_to(data_file(".")).as_posix()
            timings["pdf_ready_seconds"] = time.perf_counter() - started
            timings["processing_seconds"] = timings["pdf_ready_seconds"]
            self.update(task_id, artifacts=artifacts, status="completed", progress=100, current_stage="已完成",
                        peak_memory_mib=peak, final_timings=timings)
        except asyncio.CancelledError:
            await stop_worker(process)
            if self.closing:
                self.update(task_id, status="failed",
                            current_stage="PDF 生成中断" if reading_ready else "运行中断",
                            error_message="服务已停止，已保存的阅读数据仍可使用" if reading_ready
                            else "服务已停止，论文已保存，可重试",
                            final_timings=timings)
            else:
                self.update(task_id, status="cancelled",
                            current_stage="PDF 生成已取消" if reading_ready else "已取消",
                            final_timings=timings)
            raise
        except Exception:
            logger.exception("任务 %s 本地处理失败", task_id)
            await stop_worker(process)
            self.update(task_id, status="failed",
                        current_stage="PDF 生成失败" if reading_ready else "处理失败",
                        error_message="PDF 生成失败，已保存的阅读数据仍可使用" if reading_ready
                        else "本地处理失败，论文已经保存，可查看日志后重试",
                        duration_json=json.dumps(timings, ensure_ascii=False))
        finally:
            self.active.pop(task_id, None)
            self.signal()

    async def cancel(self, task_id):
        task = self.active.get(task_id)
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            self.active.pop(task_id, None)
        with Session(engine) as db:
            stored = db.get(TranslationTask, task_id)
            if not stored:
                raise HTTPException(404, "找不到翻译任务")
            if stored.status in IN_FLIGHT:
                self.update(task_id, status="cancelled", current_stage="已取消")
        self.signal()

    async def close(self):
        self.closing = True
        if self.scheduler:
            self.scheduler.cancel()
            with suppress(asyncio.CancelledError):
                await self.scheduler
        for task_id in tuple(self.active):
            await self.cancel(task_id)

