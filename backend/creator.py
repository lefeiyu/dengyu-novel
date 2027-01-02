from .lanes import repair_lanes
from .scene_nodes import validate_graph
from .story_integrity import normalize_story, audit_story
from . import image_engine, studio_media
from .publication import snapshot
from .database import BASE, DB, db
from .frontend import serve
import json
import re
import sqlite3
import uuid
import threading
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, FastAPI, HTTPException, UploadFile, File, Form, BackgroundTasks, Body
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

UPLOAD_DIR = BASE / "uploads"
NOVEL_DIR = UPLOAD_DIR / "novels"
COVER_DIR = UPLOAD_DIR / "covers"
SCENE_DIR = UPLOAD_DIR / "scenes"
AUDIO_DIR = UPLOAD_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
NOVEL_DIR.mkdir(parents=True, exist_ok=True)
COVER_DIR.mkdir(parents=True, exist_ok=True)
SCENE_DIR.mkdir(parents=True, exist_ok=True)

api = APIRouter()
app = FastAPI(title="StoryForge Creator API")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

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
    final_prompt: str = ""

class ImageTestRequest(BaseModel):
    prompt: str = Field(default="", max_length=8000)
    kind: str = Field(default="character", pattern="^(character|scene|cover|cg)$")
    transparent: bool = False
    template_id: str = Field(default="T1", pattern="^(T1|T2|T3)$")

class AIGenerationOptions(BaseModel):
    scope: str = Field(default="first", pattern="^(first|all)$")
    adaptation: str = Field(default="faithful", pattern="^(faithful|light|deep)$")
    template_id: str = Field(default="auto", pattern="^(auto|T1|T2|T3)$")
    art_style: str = Field(default="", max_length=300)
    dialogue_preset: str = Field(default="auto", pattern="^(auto|P1|P2|P3|P3-A|P4|P5|P6|P6-S)$")
    voice_family: str = Field(default="auto", pattern="^(auto|D1|D2|D3|D3-R|D3-F|D4|D5|D6|D6-S|D6-M)$")
    dialogue_engine: str = Field(default="auto", pattern="^(auto|L1|L2|L3|L4|L5)$")
    story_mode: str = Field(default="auto", pattern="^(auto|S1|S2|S3|S4|S5)$")


@api.get("/api/dialogue-templates")
def list_dialogue_templates():
    """返回台词/剧情模板包目录（D1–D6、L1–L5、S1–S5、P 预设及分阶段思考策略）。"""
    from . import dialogue_templates as dt
    return dt.public_catalog()


@api.get("/api/visual-templates")
def list_visual_templates():
    """返回锁定的 T1/T2/T3 视觉模板目录与舞台共用参数，供创建页预览。"""
    from . import visual_templates as vt
    pack = vt.get_pack()
    return {"version": vt.template_version(), "templates": vt.public_catalog(), "stage": (pack.get("shared") or {}).get("stage") or {}}

_ACTIVE_JOBS: set[str] = set()
_ACTIVE_LOCK = threading.Lock()


def _execute_ai_job(job_id: str, work_id: int, options: dict):
    from .ai_pipeline import run_pipeline
    try:
        run_pipeline(DB, job_id, work_id, options)
    finally:
        with _ACTIVE_LOCK:
            _ACTIVE_JOBS.discard(job_id)


def _schedule_ai_job(background_tasks: BackgroundTasks, job_id: str, work_id: int, options: dict):
    with _ACTIVE_LOCK:
        _ACTIVE_JOBS.add(job_id)
    try:
        background_tasks.add_task(_execute_ai_job, job_id, work_id, options)
    except Exception:
        with _ACTIVE_LOCK:
            _ACTIVE_JOBS.discard(job_id)
        raise


def _parse_iso(ts: str):
    try:
        return datetime.fromisoformat(str(ts or '').replace('Z', '+00:00'))
    except Exception:
        return None


def _sweep_orphan_jobs(conn=None):
    """将超过 10 分钟无心跳且不属于本进程活跃集合的 queued/running 任务标为可重试失败。"""
    close_conn = False
    if conn is None:
        conn = sqlite3.connect(DB)
        close_conn = True
    try:
        from datetime import timedelta, timezone as tz
        cutoff = datetime.now(tz.utc) - timedelta(minutes=10)
        try:
            rows = conn.execute("SELECT id, updated_at FROM ai_jobs WHERE status IN ('queued','running')").fetchall()
        except sqlite3.OperationalError:
            return
        with _ACTIVE_LOCK:
            active_ids = set(_ACTIVE_JOBS)
        stamp = datetime.now(timezone.utc).isoformat()
        changed = False
        for r in rows:
            jid = r[0] if not isinstance(r, dict) and not hasattr(r, 'keys') else r['id']
            upd = r[1] if not hasattr(r, 'keys') else r['updated_at']
            if jid in active_ids:
                continue
            dt = _parse_iso(upd)
            if dt is None or dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc) if dt else None
            if dt is None or dt < cutoff:
                conn.execute("UPDATE ai_jobs SET status='failed', message=?, finished_at=?, updated_at=? WHERE id=? AND status IN ('queued','running')",
                             ('任务因服务重启或进程中断而停止，可点击「重试」从上次进度继续（已完成章节和图片自动复用）', stamp, stamp, jid))
                changed = True
        if changed:
            conn.commit()
    finally:
        if close_conn:
            conn.close()


def _clean_ai_options(raw: dict) -> dict:
    return {k: v for k, v in (raw or {}).items() if not str(k).startswith(('_resume', '_retry'))}


def _job_brief(row, conn=None) -> dict:
    if not row:
        return {}
    d = dict(row)
    try:
        res = json.loads(d.get('result_json') or '{}')
    except Exception:
        res = {}
    status = (d.get('status') or '').lower()
    img_status = res.get('image_status')
    can_retry = status in ('failed', 'cancelled') or (status == 'completed' and img_status in ('failed', 'partial'))
    return {
        'id': d.get('id'), 'status': d.get('status'), 'stage': d.get('stage'), 'progress': d.get('progress'),
        'message': d.get('message'), 'updated_at': d.get('updated_at'), 'image_status': img_status,
        'can_retry': can_retry,
        'resume_summary': (res.get('resume') or {}),
    }


def _latest_job_row(conn, work_id: int):
    return conn.execute("SELECT * FROM ai_jobs WHERE work_id=? ORDER BY updated_at DESC, created_at DESC LIMIT 1", (work_id,)).fetchone()


_sweep_orphan_jobs()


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

serve(app, "creator")
app.mount("/studio-assets", StaticFiles(directory=Path(__file__).resolve().parents[1]/"frontend/creator/studio-assets"))

@api.get("/api/works/{work_id}/media")
def media_list(work_id: int):
    paths = studio_media.folder(work_id).glob("*.json")
    return [json.loads(p.read_text()) for p in sorted(paths, key=lambda p: -p.stat().st_mtime)]


@api.post("/api/works/{work_id}/media", status_code=201)
async def import_media(work_id: int, file: UploadFile = File(...)):
    return await studio_media.upload(work_id, file)


@api.get("/api/works/{work_id}/media/{key}")
def media_file(work_id: int, key: str):
    return studio_media.serve_asset(work_id, key)


@api.get("/api/health")
def health():
    return {"ok": True, "image_provider": image_engine.provider(), "image_engine_enabled": image_engine.image_enabled()}

@api.get("/api/works")
def get_works():
    _sweep_orphan_jobs()
    with db() as conn:
        rows = conn.execute("SELECT * FROM works ORDER BY id DESC").fetchall()
        latest = {}
        for jr in conn.execute("SELECT * FROM ai_jobs ORDER BY updated_at DESC").fetchall():
            if jr["work_id"] not in latest:
                latest[jr["work_id"]] = _job_brief(jr)
    out = []
    for row in rows:
        item = work_dict(row)
        item["latest_ai_job"] = latest.get(item["id"]) or None
        item["has_source"] = bool(item.get("source_path"))
        out.append(item)
    return out

@api.post("/api/works", status_code=201)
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

@api.patch("/api/works/{work_id}")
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

@api.delete("/api/works/{work_id}", status_code=204)
def remove_work(work_id: int):
    from . import pipeline_resume
    from .ai_pipeline import BASE as AI_BASE
    with db() as conn:
        row = conn.execute("SELECT source_path,cover_url FROM works WHERE id=?", (work_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "作品不存在")
        # 先把活跃任务标为 cancelled，运行线程在下一检查点停止（删 ai_jobs 行后查询不到同样视为取消）。
        conn.execute("UPDATE ai_jobs SET status='cancelled', updated_at=? WHERE work_id=? AND status IN ('queued','running')",
                     (datetime.now(timezone.utc).isoformat(), work_id))
        conn.execute("DELETE FROM publications WHERE id=?", (work_id,))
        conn.execute("DELETE FROM work_stories WHERE work_id=?", (work_id,))
        conn.execute("DELETE FROM work_characters WHERE work_id=?", (work_id,))
        conn.execute("DELETE FROM scenes WHERE work_id=?", (work_id,))
        conn.execute("DELETE FROM ai_jobs WHERE work_id=?", (work_id,))
        conn.execute("DELETE FROM works WHERE id=?", (work_id,))
    try:
        pipeline_resume.delete_work_checkpoints(AI_BASE, work_id)
        shutil.rmtree(studio_media.ROOT / str(int(work_id)), ignore_errors=True)
    except Exception:
        pass
    # Keep uploaded image files on disk for now; published snapshots embed their own copies.
    return None

@api.get("/api/works/{work_id}/story")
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

@api.put("/api/works/{work_id}/story")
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
    try:
        normalize_story(story)
        validate_graph(story)
    except (TypeError, AttributeError, KeyError, ValueError, OverflowError):
        raise HTTPException(400, "故事结构不正确")
    updated_at = datetime.now(timezone.utc).isoformat()
    with db() as conn:
        work = conn.execute("SELECT id FROM works WHERE id=?", (work_id,)).fetchone()
        if work is None:
            raise HTTPException(404, "作品不存在")
        previous = conn.execute("SELECT story_json FROM work_stories WHERE work_id=?", (work_id,)).fetchone()
        try:
            repair_lanes(chapters, json.loads(previous[0]).get("chapters", []) if previous else [])
        except (TypeError, AttributeError, ValueError, OverflowError):
            raise HTTPException(400, "时间轴轨道数据格式不正确")
        encoded = json.dumps(story, ensure_ascii=False)
        if len(encoded.encode("utf-8")) > 5 * 1024 * 1024:
            raise HTTPException(413, "故事结构数据不能超过 5MB")
        conn.execute("""INSERT INTO work_stories(work_id,story_json,updated_at) VALUES(?,?,?)
          ON CONFLICT(work_id) DO UPDATE SET story_json=excluded.story_json,updated_at=excluded.updated_at""",
          (work_id, encoded, updated_at))
    return {"ok": True, "updated_at": updated_at}

@api.post("/api/works/{work_id}/integrity-check")
def check_story_integrity(work_id: int):
    with db() as conn:
        row = conn.execute("SELECT story_json FROM work_stories WHERE work_id=?", (work_id,)).fetchone()
        work_row = conn.execute("SELECT source_path FROM works WHERE id=?", (work_id,)).fetchone()
        if work_row is None:
            raise HTTPException(404, "作品不存在")
    if row is None:
        raise HTTPException(404, "这部作品还没有故事剧本")
    try:
        story = json.loads(row["story_json"])
    except json.JSONDecodeError:
        raise HTTPException(422, "故事数据不是有效 JSON")
    source_chapters = []
    if work_row and work_row["source_path"]:
        try:
            from .ai_pipeline import extract_text, split_chapters
            source_path = (BASE / work_row["source_path"]).resolve()
            if source_path.exists():
                source_chapters = split_chapters(extract_text(source_path))
        except Exception:
            source_chapters = []
    normalize_story(story, source_chapters)
    report = audit_story(story, source_chapters)
    model_review = (story.get("qaReport") or {}).get("model_review", {})
    report["model_review"] = model_review
    for model_issue in model_review.get("issues", []) if isinstance(model_review, dict) else []:
        layer = model_issue.get("layer") if isinstance(model_issue, dict) else None
        if layer in report.get("layers", {}):
            report["layers"][layer]["model_issues"] = report["layers"][layer].get("model_issues", 0) + 1
    story["integrity"] = report
    with db() as conn:
        conn.execute("UPDATE work_stories SET story_json=?,updated_at=? WHERE work_id=?",
                     (json.dumps(story, ensure_ascii=False), datetime.now(timezone.utc).isoformat(), work_id))
    return report

def _insert_new_job(work_id: int, options: dict, initial_message: str) -> str:
    job_id = uuid.uuid4().hex
    stamp = datetime.now(timezone.utc).isoformat()
    with db() as conn:
        conn.execute("INSERT INTO ai_jobs(id,work_id,status,stage,progress,message,options_json,result_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                     (job_id, work_id, "queued", "queued", 0, initial_message, json.dumps(options, ensure_ascii=False), "{}", stamp, stamp))
    return job_id


@api.post("/api/works/{work_id}/ai-generate", status_code=202)
def start_ai_generation(work_id: int, background_tasks: BackgroundTasks, options: AIGenerationOptions):
    with db() as conn:
        work = conn.execute("SELECT id,source_path FROM works WHERE id=?", (work_id,)).fetchone()
        if work is None:
            raise HTTPException(404, "作品不存在")
        if not work["source_path"]:
            raise HTTPException(400, "请先为作品导入小说文件")
        studio_media.protect_draft(conn, work_id)
        _sweep_orphan_jobs(conn)
        active = conn.execute("SELECT id FROM ai_jobs WHERE work_id=? AND status IN ('queued','running')", (work_id,)).fetchone()
        if active:
            raise HTTPException(409, "这部作品已有 AI 制作任务正在运行")
    opts = options.model_dump()
    job_id = _insert_new_job(work_id, opts, "等待 AI 工作流启动")
    _schedule_ai_job(background_tasks, job_id, work_id, opts)
    return {"job_id": job_id, "status": "queued"}


class RetryJobPayload(BaseModel):
    job_id: Optional[str] = None


@api.post("/api/works/{work_id}/ai-retry", status_code=202)
def retry_ai_generation(work_id: int, background_tasks: BackgroundTasks, payload: RetryJobPayload | None = None):
    """按上次失败/取消任务的参数与检查点续跑，复用已完成的章节和已出图片。"""
    payload = payload or RetryJobPayload()
    with db() as conn:
        work = conn.execute("SELECT id,source_path FROM works WHERE id=?", (work_id,)).fetchone()
        if work is None:
            raise HTTPException(404, "作品不存在")
        if not work["source_path"]:
            raise HTTPException(400, "该作品没有可读取的小说文件，无法续跑；请重新导入小说")
        _sweep_orphan_jobs(conn)
        with _ACTIVE_LOCK:
            local_active = set(_ACTIVE_JOBS)
        active = conn.execute("SELECT id,status FROM ai_jobs WHERE work_id=? AND status IN ('queued','running')", (work_id,)).fetchall()
        for a in active:
            aid = a["id"]
            if aid in local_active:
                raise HTTPException(409, "该作品已有任务正在生成中，请等待完成或在进度小窗中先停止任务")
            # 本进程不活跃的 running 行（服务重启遗留）视作中断并允许重试
            conn.execute("UPDATE ai_jobs SET status='failed', message='服务重启导致任务中断，已自动标记为可续跑失败' WHERE id=?", (aid,))
        if payload.job_id:
            target = conn.execute("SELECT * FROM ai_jobs WHERE id=?", (payload.job_id,)).fetchone()
            if target is None or int(target["work_id"]) != int(work_id):
                raise HTTPException(404, "指定的原任务不存在或不属于该作品")
        else:
            target = _latest_job_row(conn, work_id)
        if target is None:
            raise HTTPException(400, "这部作品还没有可重试的历史生成任务，请点击「重新生成」")
        t_status = (target["status"] or "").lower()
        if t_status in ("queued", "running") and target["id"] not in local_active:
            # 用户明确对该中断任务点重试
            pass
        elif t_status not in ("failed", "cancelled"):
            res = json.loads(target["result_json"] or '{}') if target["result_json"] else {}
            if not (t_status == "completed" and res.get("image_status") in ("failed", "partial")):
                raise HTTPException(409, f"当前任务状态为「{target['status']}」，只有失败、取消或出图失败的任务需要重试")
        studio_media.protect_draft(conn, work_id)
        try:
            orig_opts = json.loads(target["options_json"] or '{}')
        except Exception:
            orig_opts = {}
        chain_id = str(orig_opts.get('_resume_chain_id') or target["id"])
        opts = _clean_ai_options(orig_opts)
        opts.update({'_resume_enabled': True, '_resume_chain_id': chain_id, '_retry_of': target["id"]})
    new_job_id = _insert_new_job(work_id, opts, '准备续跑：正在读取上次已完成的章节与图片缓存…')
    _schedule_ai_job(background_tasks, new_job_id, work_id, opts)
    return {"job_id": new_job_id, "status": "queued", "retry_of": target["id"], "resumed": True}


@api.post("/api/works/{work_id}/ai-regenerate", status_code=202)
def regenerate_ai_work(work_id: int, background_tasks: BackgroundTasks, payload: Optional[dict] = Body(default=None)):
    """重新创作：取消旧任务、清空旧检查点，沿用上次参数（可被 body 覆盖）从头生成。"""
    from . import pipeline_resume
    from .ai_pipeline import BASE as AI_BASE
    payload = dict(payload or {})
    with db() as conn:
        work = conn.execute("SELECT id,source_path FROM works WHERE id=?", (work_id,)).fetchone()
        if work is None:
            raise HTTPException(404, "作品不存在")
        if not work["source_path"]:
            raise HTTPException(400, "该作品没有导入小说文件，请先在作品管理中导入小说后再生成")
        conn.execute("UPDATE ai_jobs SET status='cancelled', message='已被新的重新生成任务取代' WHERE work_id=? AND status IN ('queued','running')",
                     (datetime.now(timezone.utc).isoformat(),))
        studio_media.protect_draft(conn, work_id)
        last = _latest_job_row(conn, work_id)
        base_opts = {}
        if last and last["options_json"]:
            try:
                base_opts = _clean_ai_options(json.loads(last["options_json"]))
            except Exception:
                base_opts = {}
        merged = {k: v for k, v in {**base_opts, **payload}.items() if k in AIGenerationOptions.model_fields}
        opts = AIGenerationOptions(**merged).model_dump()
    pipeline_resume.delete_work_checkpoints(AI_BASE, work_id)
    new_job_id = _insert_new_job(work_id, opts, "准备重新生成（从头创作）…")
    _schedule_ai_job(background_tasks, new_job_id, work_id, opts)
    return {"job_id": new_job_id, "status": "queued"}


@api.post("/api/ai/jobs/{job_id}/cancel")
def cancel_ai_job(job_id: str):
    with db() as conn:
        row = conn.execute("SELECT id,status FROM ai_jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "AI 制作任务不存在")
        conn.execute("UPDATE ai_jobs SET status='cancelled', message='已请求停止任务（已完成的章节与已出图片保留，可重试）', updated_at=? WHERE id=?",
                     (datetime.now(timezone.utc).isoformat(), job_id))
    return {"ok": True, "status": "cancelled"}


@api.get("/api/works/{work_id}/ai-latest")
def latest_work_ai_job(work_id: int):
    _sweep_orphan_jobs()
    with db() as conn:
        if not conn.execute("SELECT 1 FROM works WHERE id=?", (work_id,)).fetchone():
            raise HTTPException(404, "作品不存在")
        row = _latest_job_row(conn, work_id)
    brief = _job_brief(row)
    if row:
        try:
            brief["options"] = _clean_ai_options(json.loads(row["options_json"] or '{}'))
        except Exception:
            brief["options"] = {}
        res = json.loads(row["result_json"] or '{}') if row["result_json"] else {}
        brief["result_resume"] = res.get('resume') or {}
    return brief


@api.get("/api/ai/jobs/{job_id}")
def get_ai_job(job_id: str):
    with db() as conn:
        row = conn.execute("SELECT * FROM ai_jobs WHERE id=?", (job_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "AI 制作任务不存在")
    item = dict(row)
    for key in ("options_json", "result_json"):
        try: item[key.replace("_json", "")] = json.loads(item.pop(key) or "{}")
        except json.JSONDecodeError: item[key.replace("_json", "")] = {}
    try: item["art_pending"] = json.loads(item.pop("art_pending_json", "") or "[]")
    except json.JSONDecodeError: item["art_pending"] = []
    try: item["art_decision"] = json.loads(item.pop("art_decision_json", "") or "{}")
    except json.JSONDecodeError: item["art_decision"] = {}
    return item


class ArtDecisionItem(BaseModel):
    id: str
    prompt: str = ""
    negative: str = ""
    prompt_cn: str = ""
    spec: dict = Field(default_factory=dict)
    category_edits: dict = Field(default_factory=dict)


class ArtPromptPreviewRequest(BaseModel):
    item: dict
    category_edits: dict = Field(default_factory=dict)
    spec: dict = Field(default_factory=dict)


@api.post("/api/ai/art-prompt-preview")
def preview_art_prompt(payload: ArtPromptPreviewRequest):
    """根据分类槽位改动与三级分类字段实时重算主提示词（锁定模板段仍由模板约束）。"""
    from . import art_review
    return art_review.rebuild_item_prompt(
        payload.item, payload.category_edits or None, payload.spec if payload.spec else None,
        provider_kind=image_engine.provider(),
    )


class ArtDecision(BaseModel):
    action: str = "as_is"
    items: List[ArtDecisionItem] = []
    expression_requests: List[dict] = []


@api.post("/api/ai/jobs/{job_id}/art-decision")
def submit_art_decision(job_id: str, payload: ArtDecision):
    from . import art_expressions
    action = (payload.action or "as_is").strip().lower()
    if action not in {"as_is", "edited"}:
        raise HTTPException(400, "action 只能是 as_is 或 edited")
    items = [{
        "id": it.id, "prompt": (it.prompt or "").strip(),
        "negative": (it.negative or "").strip(), "prompt_cn": (it.prompt_cn or "").strip(),
        "spec": it.spec or {}, "category_edits": it.category_edits or {},
    } for it in payload.items if it.id]
    if action == "edited" and not any(it["prompt"] for it in items):
        raise HTTPException(400, "选择修改提示词时，至少要有一条主提示词不为空")
    norm_requests, req_errors = art_expressions.normalize_requests(payload.expression_requests)
    if req_errors:
        raise HTTPException(400, "；".join(req_errors[:3]))
    with db() as conn:
        row = conn.execute("SELECT status, stage FROM ai_jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "AI 制作任务不存在")
        if row["status"] not in {"queued", "running"}:
            raise HTTPException(409, "该制作任务已结束，不能再提交提示词修改")
        if row["stage"] != "art_review":
            raise HTTPException(409, "当前已不在图片提示词确认阶段（可能已超时自动绘制），请刷新任务状态")
        decision_obj = {"action": action, "items": items, "expression_requests": norm_requests}
        conn.execute(
            "UPDATE ai_jobs SET art_decision_json=?, updated_at=? WHERE id=?",
            (json.dumps(decision_obj, ensure_ascii=False), datetime.now(timezone.utc).isoformat(), job_id),
        )
    return {"ok": True, "action": action, "count": len(items), "expression_requests": len(norm_requests)}


@api.get("/api/works/{work_id}/characters")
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

@api.post("/api/audio-assets")
async def upload_audio_asset(audio_file: UploadFile = File(...)):
    """Upload a reusable BGM/SFX file for the visual-novel audio tracks."""
    allowed = {".mp3", ".wav", ".ogg", ".m4a", ".aac", ".webm", ".flac"}
    saved_path, filename = await save_upload(audio_file, AUDIO_DIR, allowed, 30 * 1024 * 1024)
    return {
        "name": Path(audio_file.filename or filename).stem,
        "file_name": Path(audio_file.filename or filename).name,
        "url": "/uploads/audio/" + filename,
        "size": saved_path.stat().st_size,
        "mime_type": audio_file.content_type or "",
    }

@api.get("/api/scenes")
def get_scenes(work_id: Optional[int] = None):
    with db() as conn:
        if work_id is None:
            rows = conn.execute("SELECT id,work_id,name,category,description,file_name,preview_url,size,mime_type,created_at FROM scenes ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute("SELECT id,work_id,name,category,description,file_name,preview_url,size,mime_type,created_at FROM scenes WHERE work_id=? OR work_id IS NULL ORDER BY id DESC", (work_id,)).fetchall()
    return [dict(row) for row in rows]

@api.post("/api/scenes", status_code=201)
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

@api.delete("/api/scenes/{scene_id}", status_code=204)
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

@api.get("/api/dashboard/stats")
def stats():
    with db() as conn:
        row = conn.execute("""SELECT COUNT(*) work_count,
          COALESCE(SUM(read_count),0) read_count,
          COALESCE(SUM(favorite_count),0) favorite_count FROM works""").fetchone()
    return {"work_count": row["work_count"], "read_count": row["read_count"],
            "favorite_count": row["favorite_count"], "revenue": 0}

@api.get("/api/images/engine")
def image_engine_status():
    """当前图片引擎状态：本地 ComfyUI 是否在线、模型是否就绪。"""
    return image_engine.describe()

@api.post("/api/images/test")
def test_image_generation(data: ImageTestRequest):
    """手动生成一张测试图，验证「提示词 → 图片引擎 → uploads 落盘」闭环。"""
    if not image_engine.image_enabled():
        raise HTTPException(503, "图片引擎未启用：请在 .env 设置 IMAGE_PROVIDER=local_comfyui 并重启服务")
    prompt = (data.prompt or "").strip()
    if not prompt:
        from . import visual_templates as vt
        prompt = {
            "character": vt.build_character_prompt(data.template_id, {"name": "测试角色", "appearance": "长发，简洁日常服装"}, lang="zh" if image_engine.provider() != "local_comfyui" else "en"),
            "scene": vt.build_background_prompt(data.template_id, {"name": "场景背景", "description": "安静的室内空间"}, lang="zh" if image_engine.provider() != "local_comfyui" else "en")[0],
            "cg": "",
            "cover": "anime key visual, vertical poster composition, expressive face, dramatic lighting, no text, no watermark",
        }[data.kind]
        if data.kind == "cg":
            prompt = vt.build_cg_prompt(data.template_id, {"beat": "关键剧情瞬间", "emotion": "情绪张力", "composition_intent": "电影感中近景"}, [{"name": "主角", "appearance": "原著主角外貌"}], lang="zh" if image_engine.provider() != "local_comfyui" else "en")
    try:
        url = image_engine.generate_image(
            image_engine.build_prompt(data.kind, prompt, data.template_id),
            data.kind,
            transparent=data.transparent,
            negative_prompt=image_engine.default_negative(data.kind, data.template_id, prompt),
            template_id=data.template_id,
        )
    except Exception as exc:
        raise HTTPException(502, f"图片生成失败：{str(exc)[:400]}")
    return {"image_url": url, "kind": data.kind, "provider": image_engine.provider(), "prompt_used": prompt}

def cover_prompt(title: str, description: str = "", mood: str = "") -> str:
    """封面提示词：中文引擎走描述式，本地 SD1.5 走英文标签式。"""
    prompt = (
        "视觉小说封面插画，无文字、无字母、无水印。主体构图鲜明，具有专业独立游戏封面质感。"
        f"标题概念：{title}。故事简介：{description}。"
        f"美术方向：{mood or '电影感、氛围感、精致插画'}。"
    )
    if image_engine.provider() == "local_comfyui":
        prompt = (
            "anime key visual, vertical poster composition, dramatic cinematic lighting, "
            "expressive character, detailed background, no text, no letters, no watermark"
            + (f", mood: {mood}" if mood and mood.isascii() else "")
        )
    return prompt

@api.post("/api/covers/preview")
def preview_cover(data: CoverPrompt):
    """返回封面即将使用的引擎提示词，供前端确认/修改后再绘制。"""
    prompt = (data.final_prompt or "").strip() or cover_prompt(data.title, data.description, data.prompt)
    width, height = image_engine.size_for("cover")
    return {"prompt": prompt, "category": "作品封面", "name": data.title or "封面", "width": width, "height": height}

@api.post("/api/covers/generate")
def generate_cover(data: CoverPrompt):
    # 封面与角色/场景图共用同一个图片引擎（默认本机 ComfyUI，无需云端 Key）。
    if not image_engine.image_enabled():
        raise HTTPException(503, "图片引擎未启用：请在 .env 设置 IMAGE_PROVIDER=local_comfyui 并重启服务")
    prompt = (data.final_prompt or "").strip() or cover_prompt(data.title, data.description, data.prompt)
    try:
        url = image_engine.generate_image(
            image_engine.build_prompt("cover", prompt),
            "cover",
            negative_prompt=image_engine.default_negative("cover"),
        )
        return {"cover_url": url, "provider": image_engine.provider()}
    except Exception as exc:
        raise HTTPException(502, f"AI 封面生成失败：{str(exc)[:240]}")


app.include_router(api)
