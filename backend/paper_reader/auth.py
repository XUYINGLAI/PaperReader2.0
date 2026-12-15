"""Accounts and durable cookie sessions for personal libraries."""
from collections import deque
from datetime import datetime, timedelta
from hashlib import scrypt, sha256
from hmac import compare_digest
from secrets import randbits, token_bytes, token_urlsafe
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import ForeignKey, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .config import REGISTRATION_CODE, SECURE_LOGIN_COOKIE
from .db import Base, Paper, TranslationTask, attach_legacy_data, engine, session_scope, utc_now
from .library import remove_paper_files

router = APIRouter(prefix="/api/auth")
COOKIE = "paper_reader_session"
SESSION_AGE = timedelta(days=7)
PUBLIC_API = {
    ("GET", "/api/health"), ("GET", "/api/auth/status"),
    ("POST", "/api/auth/register"), ("POST", "/api/auth/login"),
}
attempts = deque()
attempt_lock = Lock()


class Owner(Base):
    __tablename__ = "reader_owner"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str]
    salt: Mapped[bytes]
    password_hash: Mapped[bytes]


class LoginSession(Base):
    __tablename__ = "reader_login_sessions"
    token_hash: Mapped[str] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("reader_owner.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(index=True)


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: SecretStr = Field(min_length=1, max_length=256)


class Registration(Credentials):
    setup_password: SecretStr = Field(default=SecretStr(""), max_length=1024)


class AccountDeletion(BaseModel):
    password: SecretStr = Field(min_length=1, max_length=256)
    confirm: bool


def password_hash(password: str, salt: bytes):
    return scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64*1024**2)


def check_attempt():
    with attempt_lock:
        now = monotonic()
        while attempts and now - attempts[0] >= 60:
            attempts.popleft()
        if len(attempts) >= 8:
            raise HTTPException(429, "尝试次数过多，请一分钟后再试", headers={"Retry-After": "60"})
        attempts.append(now)


def session_key(request):
    token = request.cookies.get(COOKIE, "")
    return sha256(token.encode()).hexdigest() if len(token) == 43 else None


def active_owner(db, request):
    key = session_key(request)
    session = db.get(LoginSession, key) if key else None
    if session and session.expires_at > utc_now():
        return db.get(Owner, session.owner_id)
    return None


def authenticated_owner_id(request):
    if not session_key(request):
        return None
    with Session(engine) as db:
        owner = active_owner(db, request)
        return owner.id if owner else None


def start_session(db, response, request, owner):
    now = utc_now()
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    if key := session_key(request):
        db.execute(delete(LoginSession).where(LoginSession.token_hash == key))
    token = token_urlsafe(32)
    db.add(LoginSession(token_hash=sha256(token.encode()).hexdigest(),
                        owner_id=owner.id, expires_at=now + SESSION_AGE))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=int(SESSION_AGE.total_seconds()),
                        httponly=True, samesite="strict",
                        secure=SECURE_LOGIN_COOKIE or request.url.scheme == "https")
    return {"username": owner.username}


@router.get("/status")
def auth_status(request: Request, db: Session = Depends(session_scope)):
    owner = active_owner(db, request)
    registered = db.scalar(select(Owner.id).limit(1)) is not None
    return {"username": owner.username if owner else None, "registered": registered,
            "registration_enabled": bool(REGISTRATION_CODE)}


@router.post("/register", status_code=201)
def register(body: Registration, request: Request, response: Response, db: Session = Depends(session_scope)):
    if not REGISTRATION_CODE:
        raise HTTPException(403, "请先在当前设备的 .env 配置注册口令")
    check_attempt()
    if not compare_digest(body.setup_password.get_secret_value().encode(), REGISTRATION_CODE.encode()):
        raise HTTPException(403, "注册口令不正确")
    username = body.username.strip()
    password = body.password.get_secret_value()
    if not username or any(not ch.isprintable() for ch in username) or len(password) < 10:
        raise HTTPException(422, "请输入有效的用户名和至少 10 个字符的密码")
    salt = token_bytes(16)
    owner = Owner(id=randbits(62) + 2, username=username, salt=salt, password_hash=password_hash(password, salt))
    try:
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        first_account = db.scalar(select(Owner.id).limit(1)) is None
        db.add(owner)
        db.flush()
        if first_account:
            attach_legacy_data(db, owner.id)
        return start_session(db, response, request, owner)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "用户名已被使用") from exc


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(session_scope)):
    check_attempt()
    owner = db.scalar(select(Owner).where(Owner.username == body.username.strip()))
    digest = password_hash(body.password.get_secret_value(), owner.salt if owner else bytes(16))
    if not owner or not compare_digest(digest, owner.password_hash):
        raise HTTPException(401, "用户名或密码不正确")
    return start_session(db, response, request, owner)


@router.post("/logout", status_code=204)
def logout(request: Request, db: Session = Depends(session_scope)):
    if key := session_key(request):
        db.execute(delete(LoginSession).where(LoginSession.token_hash == key))
        db.commit()
    return clear_session_cookie(request)


def clear_session_cookie(request):
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, httponly=True, samesite="strict",
                           secure=SECURE_LOGIN_COOKIE or request.url.scheme == "https")
    return response


@router.delete("/account", status_code=204)
def delete_account(body: AccountDeletion, request: Request, db: Session = Depends(session_scope)):
    if not body.confirm:
        raise HTTPException(422, "请确认注销账号")
    owner = active_owner(db, request)
    if owner is None:
        raise HTTPException(401, "请先登录")
    check_attempt()
    if not compare_digest(password_hash(body.password.get_secret_value(), owner.salt), owner.password_hash):
        raise HTTPException(403, "当前密码不正确")
    db.rollback()
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    owner = active_owner(db, request)
    if owner is None:
        raise HTTPException(401, "请先登录")
    tasks = db.execute(select(TranslationTask.id, TranslationTask.paper_id, TranslationTask.status)
                       .join(Paper).where(Paper.owner_id == owner.id)).all()
    if any(task.status in {"queued", "running"} for task in tasks):
        raise HTTPException(409, "请先取消当前账号等待中或处理中的翻译任务")
    papers = db.execute(select(Paper.id, Paper.original_pdf_path).where(Paper.owner_id == owner.id)).all()
    logs = {}
    for task in tasks:
        logs.setdefault(task.paper_id, []).append(task.id)
    db.delete(owner)
    db.commit()
    for paper in papers:
        remove_paper_files(paper.id, paper.original_pdf_path, logs.get(paper.id, ()))
    return clear_session_cookie(request)
