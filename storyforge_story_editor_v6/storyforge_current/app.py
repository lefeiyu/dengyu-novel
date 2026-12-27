from publication import snapshot
import base64
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, BackgroundTasks
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE = Path(__file__).resolve().parent
try:
    from dotenv import load_dotenv
    load_dotenv(BASE / ".env")
except ImportError:
    pass
DB = Path(os.environ.get("STORYFORGE_DB", BASE / "storyforge.db"))
PAGE = BASE / "storyforge_creator_center.html"
UPLOAD_DIR = BASE / "uploads"
NOVEL_DIR = UPLOAD_DIR / "novels"
COVER_DIR = UPLOAD_DIR / "covers"
SCENE_DIR = UPLOAD_DIR / "scenes"
NOVEL_DIR.mkdir(parents=True, exist_ok=True)
COVER_DIR.mkdir(parents=True, exist_ok=True)
SCENE_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="StoryForge Creator API")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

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

ensure_schema()

class WorkUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[str] = Field(default=None, pattern="^(draft|published)$")
    read_count: Optional[int] = Field(default=None, ge=0)
    favorite_count: Optional[int] = Field(default=None, ge=0)
    tags: Optional[list[str]] = None

class StoryPayload(BaseModel):
    story: dict

class CoverPrompt(BaseModel):
    title: str
    description: str = ""
    prompt: str = ""

class AIGenerationOptions(BaseModel):
    scope: str = Field(default="first", pattern="^(first|all)$")
    adaptation: str = Field(default="faithful", pattern="^(faithful|light|deep)$")
    art_style: str = Field(default="日系二次元视觉小说插画，精致线稿，统一色彩体系", max_length=300)

def work_dict(row):
    item = dict(row)
    try:
        item["tags"] = json.loads(item.get("tags") or "[]")
    except (TypeError, json.JSONDecodeError):
        item["tags"] = []
    return item

def safe_filename(name: str) -> str:
    suffix = Path(name).suffix.lower()
    return f"{uuid.uuid4().hex}{suffix}"

async def save_upload(file: UploadFile, destination: Path, allowed: set[str], max_bytes: int):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed:
        raise HTTPException(400, f"不支持的文件类型：{suffix or '无扩展名'}")
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"文件过大，限制为 {max_bytes // (1024*1024)}MB")
    if not data:
        raise HTTPException(400, "上传文件为空")
    name = safe_filename(file.filename or suffix)
    path = destination / name
    path.write_bytes(data)
    return path, name

@app.get("/playback.js")
def playback():
    return FileResponse(BASE / "playback.js")

@app.get("/")
def index():
    return FileResponse(PAGE)

@app.get("/api/health")
def health():
    return {"ok": True}

@app.get("/api/works")
def get_works():
    with db() as conn:
        rows = conn.execute("SELECT * FROM works ORDER BY id DESC").fetchall()
    return [work_dict(row) for row in rows]

@app.post("/api/works", status_code=201)
async def add_work(
    title: str = Form(...),
    description: str = Form(""),
    tags: str = Form("[]"),
    status: str = Form("draft"),
    import_type: str = Form("create"),
    novel_file: Optional[UploadFile] = File(None),
    cover_file: Optional[UploadFile] = File(None),
):
    title = title.strip()
    if not title:
        raise HTTPException(400, "作品名称不能为空")
    if len(title) > 200 or len(description) > 2000:
        raise HTTPException(400, "作品名称或简介长度超出限制")
    if status != "draft":
        raise HTTPException(400, "作品状态不合法")
    if import_type not in {"create", "import"}:
        raise HTTPException(400, "创建方式不合法")
    if import_type == "import" and novel_file is None:
        raise HTTPException(400, "导入小说时必须选择小说文件")
    try:
        tag_list = json.loads(tags)
        if not isinstance(tag_list, list):
            raise ValueError()
        tag_list = list(dict.fromkeys(str(x).strip() for x in tag_list if str(x).strip()))[:20]
    except (json.JSONDecodeError, ValueError):
        raise HTTPException(400, "标签格式不正确")

    source_filename = ""
    source_path = ""
    cover_url = ""
    if novel_file is not None:
        saved_path, _ = await save_upload(
            novel_file, NOVEL_DIR, {".txt", ".md", ".docx", ".pdf"}, 25 * 1024 * 1024
        )
        source_filename = Path(novel_file.filename or "").name
        source_path = str(saved_path.relative_to(BASE)).replace("\\", "/")
    if cover_file is not None:
        saved_cover, _ = await save_upload(
            cover_file, COVER_DIR, {".png", ".jpg", ".jpeg", ".webp"}, 8 * 1024 * 1024
        )
        cover_url = "/uploads/covers/" + saved_cover.name

    created_at = datetime.now(timezone.utc).isoformat()
    with db() as conn:
        cur = conn.execute("""INSERT INTO works
          (title,description,status,created_at,tags,cover_url,source_filename,source_path,import_type)
          VALUES(?,?,?,?,?,?,?,?,?)""",
          (title, description.strip(), status, created_at, json.dumps(tag_list, ensure_ascii=False),
           cover_url, source_filename, source_path, import_type))
        row = conn.execute("SELECT * FROM works WHERE id=?", (cur.lastrowid,)).fetchone()
    return work_dict(row)

@app.patch("/api/works/{work_id}")
def edit_work(work_id: int, data: WorkUpdate):
    fields = data.model_dump(exclude_unset=True)
    if "tags" in fields and fields["tags"] is not None:
        fields["tags"] = json.dumps(fields["tags"], ensure_ascii=False)
    if not fields:
        raise HTTPException(400, "没有需要更新的字段")
    assignments = ", ".join(f"{key}=?" for key in fields)
    with db() as conn:
        cur = conn.execute(f"UPDATE works SET {assignments} WHERE id=?",
                           list(fields.values()) + [work_id])
        if cur.rowcount == 0:
            raise HTTPException(404, "作品不存在")
        row = conn.execute("SELECT * FROM works WHERE id=?", (work_id,)).fetchone()
        if fields.get("status") == "published":
            snapshot(conn, work_dict(row))
        elif fields.get("status") == "draft":
            conn.execute("DELETE FROM publications WHERE id=?", (work_id,))
    return work_dict(row)

@app.delete("/api/works/{work_id}", status_code=204)
def remove_work(work_id: int):
    with db() as conn:
        row = conn.execute("SELECT source_path,cover_url FROM works WHERE id=?", (work_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "作品不存在")
        conn.execute("DELETE FROM publications WHERE id=?", (work_id,))
        conn.execute("DELETE FROM work_stories WHERE work_id=?", (work_id,))
        conn.execute("DELETE FROM work_characters WHERE work_id=?", (work_id,))
        conn.execute("DELETE FROM scenes WHERE work_id=?", (work_id,))
        conn.execute("DELETE FROM ai_jobs WHERE work_id=?", (work_id,))
        conn.execute("DELETE FROM works WHERE id=?", (work_id,))
    # Keep uploaded files on disk for now; later add safe asset cleanup/versioning.
    return None

@app.get("/api/works/{work_id}/story")
def get_work_story(work_id: int):
    with db() as conn:
        work = conn.execute("SELECT id FROM works WHERE id=?", (work_id,)).fetchone()
        if work is None:
            raise HTTPException(404, "作品不存在")
        row = conn.execute("SELECT story_json,updated_at FROM work_stories WHERE work_id=?", (work_id,)).fetchone()
    if row is None:
        return {"story": None, "updated_at": None}
    try:
        story = json.loads(row["story_json"])
    except json.JSONDecodeError:
        story = None
    return {"story": story, "updated_at": row["updated_at"]}

@app.put("/api/works/{work_id}/story")
def save_work_story(work_id: int, payload: StoryPayload):
    story = payload.story
    chapters = story.get("chapters")
    if not isinstance(chapters, list) or len(chapters) > 300:
        raise HTTPException(400, "章节数据格式不正确")
    node_total = 0
    for chapter in chapters:
        if not isinstance(chapter, dict) or not isinstance(chapter.get("nodes", []), list):
            raise HTTPException(400, "章节或剧情节点格式不正确")
        node_total += len(chapter.get("nodes", []))
    if node_total > 5000:
        raise HTTPException(413, "单部作品最多保存 5000 个剧情节点")
    encoded = json.dumps(story, ensure_ascii=False)
    if len(encoded.encode("utf-8")) > 5 * 1024 * 1024:
        raise HTTPException(413, "故事结构数据不能超过 5MB")
    updated_at = datetime.now(timezone.utc).isoformat()
    with db() as conn:
        work = conn.execute("SELECT id FROM works WHERE id=?", (work_id,)).fetchone()
        if work is None:
            raise HTTPException(404, "作品不存在")
        conn.execute("""INSERT INTO work_stories(work_id,story_json,updated_at) VALUES(?,?,?)
          ON CONFLICT(work_id) DO UPDATE SET story_json=excluded.story_json,updated_at=excluded.updated_at""",
          (work_id, encoded, updated_at))
    return {"ok": True, "updated_at": updated_at}

@app.post("/api/works/{work_id}/ai-generate", status_code=202)
def start_ai_generation(work_id: int, background_tasks: BackgroundTasks, options: AIGenerationOptions):
    with db() as conn:
        work = conn.execute("SELECT id,source_path FROM works WHERE id=?", (work_id,)).fetchone()
        if work is None:
            raise HTTPException(404, "作品不存在")
        if not work["source_path"]:
            raise HTTPException(400, "请先为作品导入小说文件")
        active = conn.execute("SELECT id FROM ai_jobs WHERE work_id=? AND status IN ('queued','running')", (work_id,)).fetchone()
        if active:
            raise HTTPException(409, "这部作品已有 AI 制作任务正在运行")
        job_id = uuid.uuid4().hex
        stamp = datetime.now(timezone.utc).isoformat()
        conn.execute("INSERT INTO ai_jobs(id,work_id,status,stage,progress,message,options_json,result_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
          (job_id, work_id, "queued", "queued", 0, "等待 AI 工作流启动", json.dumps(options.model_dump(), ensure_ascii=False), "{}", stamp, stamp))
    from ai_pipeline import run_pipeline
    background_tasks.add_task(run_pipeline, DB, job_id, work_id, options.model_dump())
    return {"job_id": job_id, "status": "queued"}

@app.get("/api/ai/jobs/{job_id}")
def get_ai_job(job_id: str):
    with db() as conn:
        row = conn.execute("SELECT * FROM ai_jobs WHERE id=?", (job_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "AI 制作任务不存在")
    item = dict(row)
    for key in ("options_json", "result_json"):
        try: item[key.replace("_json", "")] = json.loads(item.pop(key) or "{}")
        except json.JSONDecodeError: item[key.replace("_json", "")] = {}
    return item

@app.get("/api/works/{work_id}/characters")
def get_work_characters(work_id: int):
    with db() as conn:
        if conn.execute("SELECT id FROM works WHERE id=?", (work_id,)).fetchone() is None:
            raise HTTPException(404, "作品不存在")
        rows = conn.execute("SELECT id,name,character_json,portrait_url,updated_at FROM work_characters WHERE work_id=? ORDER BY name", (work_id,)).fetchall()
    result=[]
    for row in rows:
        item=dict(row)
        try: item["character"] = json.loads(item.pop("character_json"))
        except json.JSONDecodeError: item["character"] = {}
        result.append(item)
    return result

@app.get("/api/scenes")
def get_scenes(work_id: Optional[int] = None):
    with db() as conn:
        if work_id is None:
            rows = conn.execute("SELECT id,work_id,name,category,description,file_name,preview_url,size,mime_type,created_at FROM scenes ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute("SELECT id,work_id,name,category,description,file_name,preview_url,size,mime_type,created_at FROM scenes WHERE work_id=? OR work_id IS NULL ORDER BY id DESC", (work_id,)).fetchall()
    return [dict(row) for row in rows]

@app.post("/api/scenes", status_code=201)
async def add_scene(
    name: str = Form(""),
    category: str = Form("背景场景"),
    description: str = Form(""),
    scene_file: UploadFile = File(...),
):
    allowed = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".ase", ".aseprite"}
    saved_path, _ = await save_upload(scene_file, SCENE_DIR, allowed, 20 * 1024 * 1024)
    original_name = Path(scene_file.filename or "scene").name
    display_name = (name or Path(original_name).stem).strip()[:120] or "未命名场景"
    created_at = datetime.now(timezone.utc).isoformat()
    preview_url = "/uploads/scenes/" + saved_path.name if saved_path.suffix.lower() not in {".ase", ".aseprite"} else ""
    with db() as conn:
        cur = conn.execute("""INSERT INTO scenes(name,category,description,file_name,file_path,preview_url,size,mime_type,created_at)
          VALUES(?,?,?,?,?,?,?,?,?)""", (display_name, category[:40], description[:500], original_name,
          str(saved_path.relative_to(BASE)).replace("\\", "/"), preview_url, saved_path.stat().st_size,
          scene_file.content_type or "", created_at))
        row = conn.execute("SELECT id,name,category,description,file_name,preview_url,size,mime_type,created_at FROM scenes WHERE id=?", (cur.lastrowid,)).fetchone()
    return dict(row)

@app.delete("/api/scenes/{scene_id}", status_code=204)
def remove_scene(scene_id: int):
    with db() as conn:
        row = conn.execute("SELECT file_path FROM scenes WHERE id=?", (scene_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "场景不存在")
        conn.execute("DELETE FROM scenes WHERE id=?", (scene_id,))
    try:
        path = (BASE / row["file_path"]).resolve()
        if path.is_relative_to(SCENE_DIR.resolve()) and path.exists():
            path.unlink()
    except Exception:
        pass
    return None

@app.get("/api/dashboard/stats")
def stats():
    with db() as conn:
        row = conn.execute("""SELECT COUNT(*) work_count,
          COALESCE(SUM(read_count),0) read_count,
          COALESCE(SUM(favorite_count),0) favorite_count FROM works""").fetchone()
    return {"work_count": row["work_count"], "read_count": row["read_count"],
            "favorite_count": row["favorite_count"], "revenue": 0}

@app.post("/api/covers/generate")
def generate_cover(data: CoverPrompt):
    # Cover art shares the optional ARK/Seedream image key with character and scene art.
    # DeepSeek remains the only text-model key; it is not an image-generation API.
    api_key = os.getenv("ARK_API_KEY")
    if not api_key:
        raise HTTPException(503, "尚未配置 ARK_API_KEY；DeepSeek 文字生成不受影响，封面图片生成需要单独的图像服务 Key")
    try:
        from openai import OpenAI
        import urllib.request
        client = OpenAI(
            api_key=api_key,
            base_url=os.getenv("ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"),
            timeout=300,
            max_retries=1,
        )
        prompt = (
            "高质量竖版 2:3 视觉小说封面插画，无文字、无字母、无水印。"
            "主体构图鲜明，具有专业独立游戏封面质感。"
            f"标题概念：{data.title}。故事简介：{data.description}。"
            f"美术方向：{data.prompt or '电影感、氛围感、精致插画'}。"
        )
        result = client.images.generate(
            model=os.getenv("SEEDREAM_MODEL", "doubao-seedream-5-5-261028"),
            prompt=prompt,
            size="2K",
            output_format="png",
            response_format="url",
            extra_body={"watermark": False},
        )
        image_url = result.data[0].url
        request = urllib.request.Request(image_url, headers={"User-Agent": "StoryForge/1.0"})
        image_bytes = urllib.request.urlopen(request, timeout=90).read()
        filename = f"ai_{uuid.uuid4().hex}.png"
        (COVER_DIR / filename).write_bytes(image_bytes)
        return {"cover_url": f"/uploads/covers/{filename}"}
    except ImportError:
        raise HTTPException(503, "请先安装 openai：pip install openai")
    except Exception as exc:
        raise HTTPException(502, f"AI 封面生成失败：{str(exc)[:240]}")
