"""Paper Reader 的本地应用接口。"""
import asyncio
import hashlib
import json
import unicodedata
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit
from uuid import uuid4

import pymupdf
from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from . import auth, folders, library, vocabulary
from .config import API_KEY, DEFAULT_MODEL, MAX_UPLOAD_MB, data_file
from .db import Paper, QueueControl, ReadingAnchor, TranslationTask, account_id, account_paper, account_session, engine, init_db, utc_now
from .translation import TERMINAL, TranslationManager, glossary_entries, task_view

manager = TranslationManager()


@asynccontextmanager
async def lifespan(_app):
    init_db()
    await manager.start()
    try:
        yield
    finally:
        await manager.close()
        engine.dispose()


class UploadTimingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"] != "/api/papers":
            await self.app(scope, receive, send)
            return
        started = perf_counter()
        upload_timing = {"started": started, "body_receive_seconds": None}

        async def receive_body():
            message = await receive()
            if message["type"] == "http.request" and not message.get("more_body", False):
                upload_timing["body_receive_seconds"] = perf_counter() - started
            return message

        scope.setdefault("state", {})["upload_timing"] = upload_timing
        await self.app(scope, receive_body, send)


app = FastAPI(title="Paper Reader 2.0", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(folders.router)
app.include_router(library.router)
app.include_router(vocabulary.router)
app.add_middleware(UploadTimingMiddleware)

@app.exception_handler(RequestValidationError)
async def redact_auth_validation(request: Request, error: RequestValidationError):
    if request.url.path.startswith("/api/auth/"):
        return JSONResponse({"detail": "请检查账号和密码格式"}, status_code=422)
    return await request_validation_exception_handler(request, error)



@app.middleware("http")
async def local_access(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and request.method not in {"GET", "HEAD", "OPTIONS"}:
        try:
            accepted = urlsplit(origin).netloc.lower() == request.headers.get("host", "").lower()
        except ValueError:
            accepted = False
        if not accepted:
            return JSONResponse({"detail": "请求来源不匹配"}, 403)
    path = request.url.path
    if path.startswith("/api/") and (request.method, path) not in auth.PUBLIC_API:
        request.state.owner_id = await run_in_threadpool(auth.authenticated_owner_id, request)
        if request.state.owner_id is None:
            return JSONResponse({"detail": "请先登录"}, 401, headers={"Cache-Control": "no-store"})
    response = await call_next(request)
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def get_paper(db, paper_id):
    record = account_paper(db, paper_id)
    if record is None:
        raise HTTPException(404, "找不到这篇论文")
    return record


def paper_view(record, db=None):
    fields = ("id", "folder_id", "title", "original_filename", "translation_status", "translation_progress",
              "current_stage", "page_count", "reading_page", "last_read_at", "created_at", "updated_at")
    view = {field: getattr(record, field) for field in fields}
    for field in ("last_read_at", "created_at", "updated_at"):
        if view[field]:
            view[field] = view[field].isoformat() + "Z"
    view.update(has_translation=bool(record.translated_pdf_path), has_dual=bool(record.dual_pdf_path),
                has_glossary=bool(record.glossary_path), has_document=bool(record.document_path),
                pdf_diagnostic=record.pdf_diagnostic)
    if db is not None:
        view["word_count"] = db.scalar(select(func.count(func.distinct(vocabulary.WordExample.word_id)))
                                       .where(vocabulary.WordExample.paper_id == record.id))
        anchor = db.get(ReadingAnchor, record.id)
        view["reading_percent"] = anchor.percent if anchor else 0
    return view


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/access", include_in_schema=False)
def browser_access():
    from fastapi import Response
    return Response(status_code=204)


@app.get("/api/settings")
def settings():
    return {"model": DEFAULT_MODEL, "provider": "DeepSeek", "configured": bool(API_KEY), "target": "zh-CN",
            "source": "en", "max_upload_mb": MAX_UPLOAD_MB, "version": "2.0.1"}


def stage_upload(upload: UploadFile):
    name = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if not unicodedata.category(c).startswith("C")).strip()
    if not name.lower().endswith(".pdf") or not name[:-4].strip():
        raise HTTPException(415, "请选择 PDF 文件")
    name = name[:-4][:230] + ".pdf"
    limit = MAX_UPLOAD_MB * 1024 * 1024
    if upload.size is not None and upload.size > limit:
        raise HTTPException(413, f"{name} 超过 {MAX_UPLOAD_MB} MB")
    first = upload.file.read(1024)
    if b"%PDF-" not in first:
        raise HTTPException(415, f"{name} 不是有效的 PDF")
    paper_id = uuid4().hex
    relative = f"uploads/{paper_id}.pdf"
    path = data_file(relative)
    digest = hashlib.sha256()
    try:
        with path.open("xb") as target:
            size, block = 0, first
            while block:
                size += len(block)
                if size > limit:
                    raise HTTPException(413, f"{name} 超过 {MAX_UPLOAD_MB} MB")
                digest.update(block)
                target.write(block)
                block = upload.file.read(1024 * 1024)
        try:
            with pymupdf.open(path) as pdf:
                if not pdf.is_pdf or pdf.needs_pass or not len(pdf):
                    raise ValueError()
                pages = len(pdf)
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(422, f"{name} 损坏、没有页面或需要密码") from exc
        return dict(id=paper_id, original_filename=name, title=name[:-4], original_pdf_path=relative,
                    content_sha256=digest.hexdigest(), page_count=pages)
    except Exception:
        path.unlink(missing_ok=True)
        raise


@app.post("/api/papers", status_code=201)
async def upload(request: Request, response: Response, file: UploadFile | None = File(None),
                 files: list[UploadFile] | None = File(None), db: Session = Depends(account_session)):
    if request.query_params:
        raise HTTPException(422, "上传不接受引擎参数")
    form = await request.form()
    timing = request.state.upload_timing
    parsed_seconds = perf_counter() - timing["started"]
    if set(form) - {"file", "files"}:
        raise HTTPException(422, "上传只接受 PDF 文件")
    # 由 FastAPI 管理已解析的 multipart 对象。同步文件读写在线程完成。
    uploads = files or ([file] if file else [])
    if not 1 <= len(uploads) <= 25:
        raise HTTPException(422, "每批请选择 1 到 25 份论文")
    batch = None
    staged = []
    tasks = []
    live_paths = set()
    items = []
    errors = []
    committed = False
    try:
        for uploaded in uploads:
            try:
                started_staging = perf_counter()
                fields = await run_in_threadpool(stage_upload, uploaded)
                staged.append((fields, perf_counter() - started_staging))
            except HTTPException as exc:
                if file and not files:
                    raise
                errors.append({"filename": uploaded.filename, "message": exc.detail})
        started_db = perf_counter()
        for fields, staging_seconds in staged:
            existing = db.scalar(select(Paper).where(
                Paper.owner_id == account_id(db), Paper.content_sha256 == fields["content_sha256"]))
            if existing:
                items.append({"paper": paper_view(existing), "reused": True, "task": latest_task(db, existing.id)})
                continue
            paper = Paper(owner_id=account_id(db), **fields)
            db.add(paper)
            db.flush()
            if batch is None:
                batch = uuid4().hex
            task = manager.enqueue(db, paper, batch)
            tasks.append((task.id, staging_seconds))
            live_paths.add(fields["original_pdf_path"])
            items.append({"paper": paper_view(paper), "reused": False, "task": task_view(task, paper)})
        if not items:
            raise HTTPException(422, errors[0]["message"] if errors else "没有可处理的 PDF")
        db.commit()
        upload_db_seconds = perf_counter() - started_db
        committed = True
        total_seconds = perf_counter() - timing["started"]
        manager.record_upload(tasks, {
            "batch_body_receive_seconds": timing["body_receive_seconds"],
            "batch_multipart_seconds": parsed_seconds,
            "batch_db_seconds": upload_db_seconds,
            "batch_upload_seconds": total_seconds,
        })
        response.headers["Server-Timing"] = f"upload;dur={total_seconds * 1000:.1f}"
        manager.signal()
        if file and not files:
            return {**items[0]["paper"], "task": items[0]["task"], "reused": items[0]["reused"]}
        return {"batch_id": batch, "items": items, "errors": errors}
    finally:
        for fields, _ in staged:
            relative = fields["original_pdf_path"]
            if not committed or relative not in live_paths:
                data_file(relative).unlink(missing_ok=True)


@app.get("/api/papers")
def papers(db: Session = Depends(account_session)):
    records = db.scalars(select(Paper).where(Paper.owner_id == account_id(db)).order_by(Paper.created_at.desc()))
    return [paper_view(paper, db) for paper in records]


@app.get("/api/papers/{paper_id}")
def paper_detail(paper_id: str, db: Session = Depends(account_session)):
    result = paper_view(get_paper(db, paper_id), db)
    result["task"] = latest_task(db, paper_id)
    return result


def latest_task(db, paper_id):
    record = db.scalar(select(TranslationTask).where(TranslationTask.paper_id == paper_id)
                       .order_by(TranslationTask.created_at.desc()).limit(1))
    return task_view(record, db.get(Paper, paper_id)) if record else None


class Rename(BaseModel):
    title: str = Field(min_length=1, max_length=250)


@app.patch("/api/papers/{paper_id}")
def rename(paper_id: str, body: Rename, db: Session = Depends(account_session)):
    paper = get_paper(db, paper_id)
    title = body.title.strip()
    if not title:
        raise HTTPException(422, "论文标题不能为空")
    paper.title = title
    db.commit()
    return paper_view(paper)


@app.get("/api/papers/{paper_id}/files/{kind}")
def pdf_file(paper_id: str, kind: str, download: bool = False, db: Session = Depends(account_session)):
    paper = get_paper(db, paper_id)
    suffix = "（含引擎调试标记）" if paper.pdf_diagnostic else ""
    candidate = {
        "original": (paper.original_pdf_path, paper.original_filename),
        "mono": (paper.translated_pdf_path, f"{paper.title} - 译文{suffix}.pdf"),
        "dual": (paper.dual_pdf_path, f"{paper.title} - 双语{suffix}.pdf"),
    }.get(kind)
    if not candidate or not candidate[0] or not data_file(candidate[0]).is_file():
        raise HTTPException(404, "PDF 尚未生成")
    return FileResponse(data_file(candidate[0]), filename=candidate[1], media_type="application/pdf",
                        content_disposition_type="attachment" if download else "inline")


def document_path(paper):
    if not paper.document_path or not data_file(paper.document_path).is_file():
        raise HTTPException(404, "结构化阅读数据尚未生成")
    return data_file(paper.document_path)


@app.get("/api/papers/{paper_id}/document")
def document(paper_id: str, db: Session = Depends(account_session)):
    return FileResponse(document_path(get_paper(db, paper_id)), media_type="application/json")


@app.get("/api/papers/{paper_id}/assets/{asset}")
def page_asset(paper_id: str, asset: str, db: Session = Depends(account_session)):
    root = document_path(get_paper(db, paper_id)).parent / "assets"
    path = (root / asset).resolve()
    if path.parent != root or path.suffix.lower() != ".png" or not path.is_file():
        raise HTTPException(404, "找不到该资源")
    return FileResponse(path, media_type="image/png")


@app.get("/api/papers/{paper_id}/glossary")
def glossary(paper_id: str, response: Response, db: Session = Depends(account_session)):
    paper = get_paper(db, paper_id)
    if not paper.glossary_path:
        return []
    path = data_file(paper.glossary_path)
    if not path.is_file():
        return []
    started = perf_counter()
    stop = {"the", "and", "for", "from", "this", "that", "they", "into", "with", "does"}
    unique = {}
    for term, meaning in glossary_entries(path):
        key = " ".join(term.casefold().split())
        if len(key) >= 3 and any(c.isascii() and c.isalpha() for c in key) and key not in stop:
            unique.setdefault(key, {"term": term, "meaning": meaning})
    response.headers["Server-Timing"] = f"vocabulary;dur={(perf_counter() - started) * 1000:.2f}"
    return list(unique.values())


class Position(BaseModel):
    page: int = Field(ge=1)
    block_id: str | None = Field(default=None, max_length=80)
    section_id: str | None = Field(default=None, max_length=80)
    percent: float = Field(ge=0, le=100)
    scroll_top: float = Field(default=0, ge=0)


@app.get("/api/papers/{paper_id}/progress")
def get_progress(paper_id: str, db: Session = Depends(account_session)):
    paper = get_paper(db, paper_id)
    anchor = db.get(ReadingAnchor, paper_id)
    return {"page": paper.reading_page, "block_id": anchor.block_id if anchor else None,
            "section_id": anchor.section_id if anchor else None, "percent": anchor.percent if anchor else 0,
            "scroll_top": anchor.scroll_top if anchor else 0}


@app.put("/api/papers/{paper_id}/progress")
def progress(paper_id: str, body: Position, db: Session = Depends(account_session)):
    paper = get_paper(db, paper_id)
    if body.page > paper.page_count:
        raise HTTPException(422, "页码超出论文范围")
    data = body.model_dump(exclude={"page"})
    db.merge(ReadingAnchor(paper_id=paper_id, **data))
    paper.reading_page, paper.last_read_at = body.page, utc_now()
    db.commit()
    return body


class RetryBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


@app.post("/api/papers/{paper_id}/translate", status_code=202)
async def translate(paper_id: str, request: Request, body: RetryBody | None = None,
                    db: Session = Depends(account_session)):
    if request.query_params:
        raise HTTPException(422, "重试不接受引擎参数")
    paper = get_paper(db, paper_id)
    task = manager.enqueue(db, paper, retry=True)
    result = task_view(task, paper)
    db.commit()
    manager.signal()
    return result


@app.get("/api/tasks")
def tasks(db: Session = Depends(account_session)):
    pause = db.get(QueueControl, 1)
    rows = db.execute(select(TranslationTask, Paper).join(Paper).where(Paper.owner_id == account_id(db))
                      .order_by(TranslationTask.created_at.desc())).all()
    original_batches = {}
    for task, _ in reversed(rows):
        if task.batch_id:
            original_batches.setdefault(task.paper_id, task.batch_id)
    batch_ids = list(dict.fromkeys(original_batches.values()))
    known_batches = set(batch_ids)
    # Older builds assigned separate batch IDs to retries. Resolve bookmarked links
    # without rewriting any historical task records.
    aliases = {task.batch_id: original_batches[task.paper_id] for task, _ in rows
               if task.batch_id and task.batch_id not in known_batches}
    items = [{**task_view(task, paper), "title": paper.title, "batch_id": original_batches.get(task.paper_id)}
             for task, paper in rows]
    return {"items": items, "batch_ids": batch_ids, "batch_aliases": aliases,
            "paused_code": pause.code if pause else None}


def account_task(db, task_id):
    row = db.execute(select(TranslationTask, Paper).join(Paper).where(
        TranslationTask.id == task_id, Paper.owner_id == account_id(db))).one_or_none()
    if row is None:
        raise HTTPException(404, "找不到翻译任务")
    return row


@app.get("/api/tasks/{task_id}")
def task_detail(task_id: str, db: Session = Depends(account_session)):
    task, paper = account_task(db, task_id)
    return {**task_view(task, paper), "durations": json.loads(task.duration_json or "{}")}


@app.post("/api/tasks/{task_id}/cancel")
async def cancel(task_id: str, db: Session = Depends(account_session)):
    account_task(db, task_id)
    db.rollback()
    await manager.cancel(task_id)
    return {"status": "cancelled"}


@app.get("/api/tasks/{task_id}/events")
async def events(task_id: str, db: Session = Depends(account_session)):
    account_task(db, task_id)
    db.rollback()

    async def stream():
        subscriber = asyncio.Queue(maxsize=32)
        listeners = manager.events.setdefault(task_id, set())
        listeners.add(subscriber)
        try:
            with Session(engine) as db:
                task = db.get(TranslationTask, task_id)
                if task is None:
                    return
                view = task_view(task, db.get(Paper, task.paper_id))
            while True:
                yield f"event: task\ndata: {json.dumps(view, ensure_ascii=False)}\n\n"
                if view["status"] in TERMINAL:
                    return
                while True:
                    try:
                        view = await asyncio.wait_for(subscriber.get(), 15)
                        break
                    except TimeoutError:
                        yield ": keepalive\n\n"
        finally:
            listeners.discard(subscriber)
            if not listeners:
                manager.events.pop(task_id, None)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})



@app.get("/{page_path:path}", include_in_schema=False)
def frontend(page_path: str):
    # Vue Router 的阅读链接支持直接打开及刷新。
    from .config import ROOT

    if page_path == "api" or page_path.startswith("api/"):
        raise HTTPException(404, "接口不存在")
    dist = ROOT / "frontend" / "dist"
    path = (dist / page_path).resolve()
    if not path.is_relative_to(dist):
        raise HTTPException(404, "页面不存在")
    if path.is_file():
        return FileResponse(path)
    index = dist / "index.html"
    if Path(page_path).suffix or not index.is_file():
        raise HTTPException(404, "文件不存在")
    return FileResponse(index)
