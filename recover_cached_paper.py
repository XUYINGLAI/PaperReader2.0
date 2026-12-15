"""将已经核对的 BabelDOC 本地结果接入论文库，不启动翻译任务。"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from uuid import uuid4

import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.paper_reader.config import DATA, data_file
from backend.paper_reader.db import Paper, TranslationTask, engine, init_db, utc_now


def identify_pdf(directory, suffix, pages):
    files = list(directory.glob(f"*.{suffix}.pdf"))
    if len(files) != 1:
        raise ValueError(f"需要且仅需要一份 {suffix} PDF")
    with pymupdf.open(files[0]) as pdf:
        if len(pdf) not in pages:
            raise ValueError(f"{suffix} PDF 页数与原文不符")
    return files[0]


def attach(source, reading, pdfs, diagnostic):
    init_db()
    content = json.loads((reading / "document.json").read_text(encoding="utf-8"))
    with pymupdf.open(source) as doc:
        pages = len(doc)
    if content.get("page_count") != pages or not content.get("translated_blocks"):
        raise ValueError("阅读 JSON 未覆盖论文或没有译文")
    mono = identify_pdf(pdfs, "mono", {pages})
    dual = identify_pdf(pdfs, "dual", {pages, pages * 2})
    glossary = next(iter(pdfs.glob("*.glossary.csv")), None)
    digest = hashlib.file_digest
    with source.open("rb") as stream:
        identity = digest(stream, "sha256").hexdigest()
    with Session(engine) as db:
        paper = db.scalar(select(Paper).where(Paper.content_sha256 == identity))
        if paper and paper.document_path and data_file(paper.document_path).is_file() and not (paper.pdf_diagnostic and not diagnostic):
            return paper.id
        if not paper:
            previous = db.scalars(select(Paper).where(Paper.original_filename == source.name)
                                  .order_by(Paper.created_at.desc())).all()
            for candidate in previous:
                file = data_file(candidate.original_pdf_path)
                if file.is_file():
                    with file.open("rb") as stream:
                        if digest(stream, "sha256").hexdigest() == identity:
                            paper = candidate
                            break
        if not paper:
            identifier = uuid4().hex
            original = f"uploads/{identifier}.pdf"
            shutil.copyfile(source, data_file(original))
            paper = Paper(id=identifier, original_filename=source.name, original_pdf_path=original,
                          page_count=pages, title=source.stem)
            db.add(paper)
        task_id = uuid4().hex
        output = data_file(f"outputs/{paper.id}/{task_id}")
        output.mkdir(parents=True)
        for file in (mono, dual, glossary):
            if file:
                shutil.copyfile(file, output / file.name)
        shutil.copyfile(reading / "document.json", output / "document.json")
        if (reading / "assets").is_dir():
            shutil.copytree(reading / "assets", output / "assets")
        relative = output.relative_to(DATA).as_posix()
        paper.content_sha256 = identity
        if paper.title == source.stem:
            paper.title = (content.get("title") or {}).get("original_text") or paper.title
        paper.document_path = f"{relative}/document.json"
        paper.translated_pdf_path = f"{relative}/{mono.name}"
        paper.dual_pdf_path = f"{relative}/{dual.name}"
        paper.glossary_path = f"{relative}/{glossary.name}" if glossary else None
        paper.pdf_diagnostic = diagnostic
        paper.translation_status, paper.translation_progress = "completed", 100
        paper.current_stage = "已复用本地结果"
        db.flush()
        db.add(TranslationTask(id=task_id, paper_id=paper.id, status="completed", progress=100,
                               current_stage=paper.current_stage, finished_at=utc_now()))
        db.commit()
        return paper.id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("reading", type=Path)
    parser.add_argument("pdfs", type=Path)
    parser.add_argument("--diagnostic", action="store_true")
    args = parser.parse_args()
    print(attach(args.source, args.reading, args.pdfs, args.diagnostic))

