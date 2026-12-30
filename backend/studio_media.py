"""Immutable, work-scoped editor assets. Reader URLs only resolve via a live snapshot."""
import json
import re
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from fastapi.responses import FileResponse

from .database import BASE, db

ROOT = BASE / "private" / "studio"
TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".webp": "image/webp", ".mp4": "video/mp4", ".webm": "video/webm"}


def folder(work_id):
    with db() as conn:
        if not conn.execute("SELECT 1 FROM works WHERE id=?", (work_id,)).fetchone():
            raise HTTPException(404, "作品不存在")
    directory = ROOT / str(work_id)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def resolve(work_id, key):
    if isinstance(key, str) and re.fullmatch(r"[a-f0-9]{32}\.[a-z]+[0-9]*", key):
        path = ROOT / str(work_id) / key
        if path.suffix in TYPES and not path.is_symlink() and path.is_file():
            return path
    raise HTTPException(404, "素材不存在或未发布")


def serve_asset(work_id, key):
    path = resolve(work_id, key)
    return FileResponse(path, media_type=TYPES[path.suffix],
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


async def upload(work_id, file):
    directory = folder(work_id)
    name = Path(file.filename or "").name
    ext = Path(name).suffix.lower()
    head = await file.read(32)
    signatures = {".png": head.startswith(b"\x89PNG\r\n\x1a\n"),
                  ".jpg": head.startswith(b"\xff\xd8\xff"), ".jpeg": head.startswith(b"\xff\xd8\xff"),
                  ".webp": head[:4] == b"RIFF" and head[8:12] == b"WEBP",
                  ".mp4": head[4:8] == b"ftyp", ".webm": head.startswith(b"\x1aE\xdf\xa3")}
    if not signatures.get(ext):
        raise HTTPException(400, "文件格式与扩展名不符或不支持")
    video = TYPES[ext].startswith("video/")
    limit = 200 if video else 25
    key = uuid4().hex + ext
    path = directory / key
    info = dict(id=key, name=name, video=video)
    try:
        with path.open("xb") as dest:
            dest.write(head)
            while chunk := await file.read(1024 * 1024):
                if dest.tell() + len(chunk) > limit * 1024**2:
                    raise HTTPException(413, f"素材不能超过 {limit} MB")
                dest.write(chunk)
        path.with_suffix(".json").write_text(json.dumps(info))
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return info


def publish_media(raw, chapter, work_id, files):
    def public_url(asset, video):
        path = resolve(work_id, asset)
        if TYPES[path.suffix].startswith("video/") != video:
            raise HTTPException(400, "素材类型不匹配")
        token = files.setdefault(asset, uuid4().hex)
        return f"/api/reader/works/{work_id}/media/{token}"

    beats = set()
    for i, node in enumerate(chapter["nodes"]):
        if node.get("type"):
            beats.add(node.get("timelineCol", i))
            if "videoId" in node:
                node["videoUrl"] = public_url(node.pop("videoId"), True)
    for item in raw.get("imageTracks", []):
        start = int(item.get("startIndex", 0))
        end = start + max(1, int(item.get("duration", 1)))
        if item.get("hidden") or not any(start <= b < end for b in beats):
            continue
        track = {k: item[k] for k in (
            "startIndex duration x y width height angle flipX flipY opacity zIndex locked underCast startTime endTime"
        ).split() if isinstance(item.get(k), (int, float))}
        if isinstance(item.get('sceneNodeId'), str):
            track['sceneNodeId'] = item['sceneNodeId']
        track.update(id=uuid4().hex, url=public_url(item["assetId"], False))
        chapter.setdefault("imageTracks", []).append(track)


def protect_draft(conn, work_id):
    row = conn.execute("SELECT story_json FROM work_stories WHERE work_id=?", (work_id,)).fetchone()
    if row:
        story = json.loads(row[0])
        if story.get("manualEdits") or any(c.get("imageTracks") or any(
                n.get("videoId") or n.get("source_type") == "author_edited"
                for n in c.get("nodes", [])) for c in story.get("chapters", [])):
            raise HTTPException(409, "已有手动编辑的分镜，已阻止 AI 覆盖。请另建作品生成。")
