"""每个账号独立的单层论文文件夹。移动论文只更新归属，不改动文件和任务。"""
from itertools import batched
from sqlite3 import SQLITE_CONSTRAINT_UNIQUE
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import Folder, Paper, account_id, account_session

router = APIRouter(prefix="/api/folders")


class FolderName(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=60, pattern=r"^[^\x00-\x1f\x7f]+$")


class NewFolder(FolderName):
    paper_ids: set[str] = Field(default_factory=set)


class MovePapers(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_ids: set[str] = Field(min_length=1)
    folder_id: str | None


def folder_view(folder):
    return {"id": folder.id, "name": folder.name}


def folder_for_update(db, folder_id):
    # 在检查归属前取得 SQLite 写锁，避免修改或移动过程中目标被另一台设备删除。
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    folder = db.scalar(select(Folder).where(Folder.id == folder_id, Folder.owner_id == account_id(db)))
    if folder is None:
        raise HTTPException(404, "找不到这个文件夹")
    return folder


def save_folder(db, folder, paper_ids=()):
    try:
        if paper_ids:
            db.flush()
            assign_papers(db, paper_ids, folder.id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if exc.orig.sqlite_errorcode == SQLITE_CONSTRAINT_UNIQUE:
            raise HTTPException(409, "已有同名文件夹，请换个名称") from exc
        raise
    return folder_view(folder)


@router.get("")
def list_folders(db: Session = Depends(account_session)):
    folders = db.scalars(select(Folder).where(Folder.owner_id == account_id(db)).order_by(Folder.created_at))
    return [folder_view(folder) for folder in folders]


@router.post("", status_code=201)
def create_folder(body: NewFolder, db: Session = Depends(account_session)):
    folder = Folder(id=uuid4().hex, owner_id=account_id(db), name=body.name)
    db.add(folder)
    return save_folder(db, folder, body.paper_ids)


@router.patch("/{folder_id}")
def rename_folder(folder_id: str, body: FolderName, db: Session = Depends(account_session)):
    folder = folder_for_update(db, folder_id)
    folder.name = body.name
    return save_folder(db, folder)


@router.delete("/{folder_id}", status_code=204)
def delete_folder(folder_id: str, db: Session = Depends(account_session)):
    # 外键 ON DELETE SET NULL 会让其中的论文回到论文库首页。
    db.delete(folder_for_update(db, folder_id))
    db.commit()
    return Response(status_code=204)


def assign_papers(db, paper_ids, folder_id):
    # 分组限制 SQLite 参数数量，所有更新在同一事务中，只要有一篇找不到就全部回滚。
    for ids in batched(paper_ids, 500):
        result = db.execute(update(Paper).where(Paper.owner_id == account_id(db), Paper.id.in_(ids))
                            .values(folder_id=folder_id))
        if result.rowcount != len(ids):
            db.rollback()
            raise HTTPException(404, "找不到所选论文，请刷新后重试")


@router.post("/move", status_code=204)
def move_papers(body: MovePapers, db: Session = Depends(account_session)):
    if body.folder_id is not None:
        folder_for_update(db, body.folder_id)
    assign_papers(db, body.paper_ids, body.folder_id)
    db.commit()
    return Response(status_code=204)
