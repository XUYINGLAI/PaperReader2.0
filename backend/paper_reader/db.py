"""SQLite 持久化论文、任务与阅读位置。"""
import sqlite3
from datetime import datetime, timezone

from fastapi import Request
from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, URL, create_engine, event, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .config import DATA, prepare_storage


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Folder(Base):
    __tablename__ = "folders"
    __table_args__ = (
        UniqueConstraint("owner_id", "name"),
        CheckConstraint("length(name) BETWEEN 1 AND 60 AND name = trim(name)"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("reader_owner.id", ondelete="CASCADE"))
    name: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class Paper(Base):
    __tablename__ = "papers"

    id: Mapped[str] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("reader_owner.id", ondelete="CASCADE"))
    folder_id: Mapped[str | None] = mapped_column(ForeignKey("folders.id", ondelete="SET NULL"))
    title: Mapped[str]
    original_filename: Mapped[str]
    original_pdf_path: Mapped[str]
    translated_pdf_path: Mapped[str | None]
    dual_pdf_path: Mapped[str | None]
    glossary_path: Mapped[str | None]
    translation_status: Mapped[str] = mapped_column(default="uploaded")
    translation_progress: Mapped[float] = mapped_column(default=0)
    current_stage: Mapped[str] = mapped_column(default="等待翻译")
    page_count: Mapped[int]
    reading_page: Mapped[int] = mapped_column(default=1)
    last_read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)
    document_path: Mapped[str | None]
    content_sha256: Mapped[str | None]
    pdf_diagnostic: Mapped[bool] = mapped_column(default=False)


class TranslationTask(Base):
    __tablename__ = "translation_tasks"

    id: Mapped[str] = mapped_column(primary_key=True)
    paper_id: Mapped[str] = mapped_column(ForeignKey("papers.id", ondelete="CASCADE"), index=True)
    status: Mapped[str]
    progress: Mapped[float] = mapped_column(default=0)
    current_stage: Mapped[str]
    error_message: Mapped[str | None]
    peak_memory_mib: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    finished_at: Mapped[datetime | None]
    batch_id: Mapped[str | None]
    error_code: Mapped[int | None]
    request_id: Mapped[str | None]
    duration_json: Mapped[str | None]
    stage_history_json: Mapped[str | None]


class QueueControl(Base):
    __tablename__ = "queue_control"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[int]


class ReadingAnchor(Base):
    __tablename__ = "reading_anchors"
    paper_id: Mapped[str] = mapped_column(ForeignKey("papers.id", ondelete="CASCADE"), primary_key=True)
    block_id: Mapped[str | None]
    section_id: Mapped[str | None]
    percent: Mapped[float] = mapped_column(default=0)
    scroll_top: Mapped[float] = mapped_column(default=0)


DATABASE = DATA / "database" / "paper_reader.sqlite3"
engine = create_engine(URL.create("sqlite", database=str(DATABASE)))

OWNER_COLUMN = "INTEGER REFERENCES reader_owner(id) ON DELETE CASCADE"
MIGRATIONS = {
    "papers": {"document_path": "TEXT", "content_sha256": "TEXT", "pdf_diagnostic": "INTEGER NOT NULL DEFAULT 0",
               "folder_id": "TEXT REFERENCES folders(id) ON DELETE SET NULL"},
    "translation_tasks": {"batch_id": "TEXT", "error_code": "INTEGER", "request_id": "TEXT", "duration_json": "TEXT",
                          "stage_history_json": "TEXT"},
    "word_examples": {"block_id": "TEXT", "section_title": "TEXT"},
}
OWNED_TABLES = ("papers", "words", "review_records")
for table_name in OWNED_TABLES:
    MIGRATIONS.setdefault(table_name, {})["owner_id"] = OWNER_COLUMN


def attach_legacy_data(connection, owner_id):
    prefix = word_key_prefix(owner_id)
    if prefix:
        connection.execute(text("UPDATE words SET normalized_word = :prefix || normalized_word WHERE owner_id IS NULL"),
                           {"prefix": prefix})
    for table in OWNED_TABLES:
        connection.execute(text(f"UPDATE {table} SET owner_id = :owner WHERE owner_id IS NULL"),
                           {"owner": owner_id})


def word_key_prefix(owner_id):
    # Keep the legacy UNIQUE column usable without rebuilding words (and its references).
    # Normalization removes this separator from user input.
    return "" if owner_id == 1 else f"{owner_id}\x1f"


@event.listens_for(engine, "connect")
def configure_sqlite(connection, _record):
    cursor = connection.cursor()
    try:
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def init_db():
    prepare_storage()
    if DATABASE.is_file():
        schema = inspect(engine)
        changes = []
        for table, columns in MIGRATIONS.items():
            if schema.has_table(table):
                present = {column["name"] for column in schema.get_columns(table)}
                changes.extend((table, name, spec) for name, spec in columns.items() if name not in present)
        if changes:
            # SQLite backup API 同时读取 WAL 中已经提交的数据。
            backup = DATABASE.with_name(f"paper_reader-before-structured-{utc_now():%Y%m%d%H%M%S%f}.sqlite3")
            src, dst = sqlite3.connect(DATABASE), sqlite3.connect(backup)
            try:
                src.backup(dst)
            finally:
                src.close()
                dst.close()
            with engine.begin() as conn:
                for table, name, spec in changes:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {spec}"))
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        if conn.execute(text("SELECT id FROM reader_owner WHERE id = 1")).scalar() is not None:
            attach_legacy_data(conn, 1)
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_reader_owner_username ON reader_owner(username)"))
        conn.execute(text("DROP INDEX IF EXISTS ix_papers_hash"))
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_papers_owner_hash ON papers(owner_id, content_sha256)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_papers_folder ON papers(folder_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_words_owner ON words(owner_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_reviews_owner ON review_records(owner_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_tasks_status ON translation_tasks(status, created_at)"))


def session_scope():
    with Session(engine, expire_on_commit=False) as session:
        yield session


def account_session(request: Request):
    with Session(engine, expire_on_commit=False, info={"owner_id": request.state.owner_id}) as session:
        yield session


def account_id(db):
    return db.info["owner_id"]


def account_paper(db, paper_id):
    return db.scalar(select(Paper).where(Paper.id == paper_id, Paper.owner_id == account_id(db)))

