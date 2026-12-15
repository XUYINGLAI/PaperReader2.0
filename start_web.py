"""启动 Windows 本地网页应用。构建产物由同一服务提供。"""
from pathlib import Path

import uvicorn


def main():
    # 对所有进程使用明确的项目目录，支持从其他 Windows 目录运行此脚本。
    project = Path(__file__).resolve().parent
    if not (project / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("请先在 frontend 运行 npm ci 和 npm run build。")
    uvicorn.run("backend.paper_reader.main:app", host="127.0.0.1", port=8018, workers=1)


if __name__ == "__main__":
    main()

