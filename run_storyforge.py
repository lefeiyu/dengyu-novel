"""Start the unified site with an isolated copy of main's paired data."""
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from contextlib import closing

import uvicorn

ROOT = Path(__file__).resolve().parent


def prepare(source, target):
    if target.exists():
        if not (target / "storyforge.db").is_file() or not (target / "uploads").is_dir():
            raise SystemExit(f"数据目录不完整，请检查 {target}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "data"
        shutil.copytree(source / "uploads", stage / "uploads")
        if (source / "private").is_dir():
            shutil.copytree(source / "private", stage / "private")
        uri = (source / "storyforge.db").as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as src, closing(
            sqlite3.connect(stage / "storyforge.db")
        ) as dest:
            src.backup(dest)
        stage.rename(target)


if __name__ == "__main__":
    data = ROOT / "private" / "storyforge"
    prepare(ROOT / "storyforge_current", data)
    os.environ["STORYFORGE_DATA"] = str(data)
    os.environ["STORYFORGE_DB"] = str(data / "storyforge.db")
    uvicorn.run("backend.main:app", host="127.0.0.1", port=int(os.getenv("PORT", "8000")))
