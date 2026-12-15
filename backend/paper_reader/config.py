"""读取后端配置并管理业务目录。"""
import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
configured_data = Path(os.getenv("PAPER_READER_DATA_DIR", "data"))
DATA = (ROOT / configured_data).resolve()
MAX_UPLOAD_MB = int(os.getenv("PAPER_READER_MAX_UPLOAD_MB", "50"))
API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
DEFAULT_MODEL = "deepseek-flash"
BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1").strip()
PASSWORD = os.getenv("PAPER_READER_PASSWORD", "")
REGISTRATION_CODE = os.getenv("PAPER_READER_REGISTRATION_CODE", "").strip() or PASSWORD
SECURE_LOGIN_COOKIE = os.getenv("PAPER_READER_SECURE_LOGIN_COOKIE", "") == "1"
LOW_MEMORY = os.getenv("PAPER_READER_LOW_MEMORY", "") == "1"
url = urlsplit(BASE_URL)
if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.query or url.fragment:
    raise ValueError("DEEPSEEK_BASE_URL 必须是无凭据的 HTTP 或 HTTPS API 地址")


def prepare_storage():
    for name in ("database", "uploads", "outputs", "config", "cache", "logs"):
        (DATA / name).mkdir(parents=True, exist_ok=True)


def data_file(relative: str) -> Path:
    # 路径来自业务数据库。解析后再确认它仍留在数据根目录内。
    path = (DATA / relative).resolve()
    if not path.is_relative_to(DATA):
        raise ValueError("文件路径超出数据目录")
    return path

