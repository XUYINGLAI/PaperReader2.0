"""论文库的阅读进度和删除。"""
import logging
import shutil

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import data_file
from .db import TranslationTask, account_paper, account_session, utc_now

router = APIRouter(prefix="/api/papers")
logger = logging.getLogger(__name__)


class ReadingPosition(BaseModel):
    page: int = Field(ge=1)


@router.put("/{paper_id}/position")
def save_position(paper_id: str, body: ReadingPosition, db: Session = Depends(account_session)):
    paper = account_paper(db, paper_id)
    if paper is None:
        raise HTTPException(404, "找不到这篇论文")
    if body.page > paper.page_count:
        raise HTTPException(422, "页码超出论文范围")
    paper.reading_page = body.page
    paper.last_read_at = utc_now()
    db.commit()
    return {"page": body.page}


@router.delete("/{paper_id}", status_code=204)
async def remove_paper(paper_id: str, db: Session = Depends(account_session)):
    paper = account_paper(db, paper_id)
    if paper is None:
        raise HTTPException(404, "找不到这篇论文")
    active = db.scalar(select(TranslationTask.id).where(
        TranslationTask.paper_id == paper_id, TranslationTask.status.in_({"queued", "running"}),
    ))
    if active:
        raise HTTPException(409, "请先取消翻译任务")
    original = paper.original_pdf_path
    db.delete(paper)
    db.commit()
    remove_paper_files(paper_id, original)
    return Response(status_code=204)


def remove_paper_files(paper_id, original, task_ids=()):
    for relative in (original, f"outputs/{paper_id}", *(f"logs/{task_id}.log" for task_id in task_ids)):
        try:
            path = data_file(relative)
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Some files for deleted paper %s could not be removed", paper_id)

