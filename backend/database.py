import os
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
try:
    from dotenv import load_dotenv
    load_dotenv(BASE / ".env")
except ImportError:
    pass
BASE = Path(os.environ.get("STORYFORGE_DATA", BASE)).resolve()
DB = Path(os.environ.get("STORYFORGE_DB", BASE / "storyforge.db"))


def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def ensure_schema():
    with db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS works(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          title TEXT NOT NULL,
          description TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL DEFAULT 'draft',
          read_count INTEGER NOT NULL DEFAULT 0,
          favorite_count INTEGER NOT NULL DEFAULT 0,
          created_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS publications(
          id INTEGER PRIMARY KEY, summary TEXT NOT NULL, story TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS work_stories(
          work_id INTEGER PRIMARY KEY,
          story_json TEXT NOT NULL DEFAULT '{}',
          updated_at TEXT NOT NULL,
          FOREIGN KEY(work_id) REFERENCES works(id) ON DELETE CASCADE
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS scenes(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          work_id INTEGER,
          name TEXT NOT NULL,
          category TEXT NOT NULL DEFAULT '背景场景',
          description TEXT NOT NULL DEFAULT '',
          file_name TEXT NOT NULL,
          file_path TEXT NOT NULL,
          preview_url TEXT NOT NULL DEFAULT '',
          size INTEGER NOT NULL DEFAULT 0,
          mime_type TEXT NOT NULL DEFAULT '',
          created_at TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS work_characters(
          id TEXT PRIMARY KEY, work_id INTEGER NOT NULL, name TEXT NOT NULL,
          character_json TEXT NOT NULL, portrait_url TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL,
          FOREIGN KEY(work_id) REFERENCES works(id) ON DELETE CASCADE
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS ai_jobs(
          id TEXT PRIMARY KEY, work_id INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
          stage TEXT NOT NULL DEFAULT 'queued', progress INTEGER NOT NULL DEFAULT 0,
          message TEXT NOT NULL DEFAULT '', options_json TEXT NOT NULL DEFAULT '{}',
          result_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL, finished_at TEXT
        )""")
        scene_columns = {row["name"] for row in conn.execute("PRAGMA table_info(scenes)")}
        if "work_id" not in scene_columns:
            conn.execute("ALTER TABLE scenes ADD COLUMN work_id INTEGER")
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(works)")}
        migrations = {
            "tags": "TEXT NOT NULL DEFAULT '[]'",
            "cover_url": "TEXT NOT NULL DEFAULT ''",
            "source_filename": "TEXT NOT NULL DEFAULT ''",
            "source_path": "TEXT NOT NULL DEFAULT ''",
            "import_type": "TEXT NOT NULL DEFAULT 'create'",
        }
        for name, definition in migrations.items():
            if name not in columns:
                conn.execute(f"ALTER TABLE works ADD COLUMN {name} {definition}")
        job_columns = {row["name"] for row in conn.execute("PRAGMA table_info(ai_jobs)")}
        job_migrations = {
            "art_pending_json": "TEXT NOT NULL DEFAULT ''",
            "art_decision_json": "TEXT NOT NULL DEFAULT ''",
            "art_note": "TEXT NOT NULL DEFAULT ''",
        }
        for name, definition in job_migrations.items():
            if name not in job_columns:
                conn.execute(f"ALTER TABLE ai_jobs ADD COLUMN {name} {definition}")


ensure_schema()
