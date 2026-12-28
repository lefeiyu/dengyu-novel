import json

from fastapi import APIRouter, FastAPI, HTTPException

from fastapi.responses import FileResponse

from .audio import TYPES, audio_path
from .database import db
from .studio_media import serve_asset
from .frontend import serve

api = APIRouter()
app = FastAPI(title="StoryForge Reader")
serve(app, "reader")


@api.get("/api/reader/works")
def catalog():
    with db() as conn:
        return [json.loads(row[0]) for row in conn.execute("SELECT summary FROM publications ORDER BY id DESC")]


@api.get("/api/reader/works/{work_id}")
def detail(work_id: int):
    with db() as conn:
        row = conn.execute("SELECT summary, story FROM publications WHERE id=?", (work_id,)).fetchone()
    if not row:
        raise HTTPException(404, "作品未发布或已下架")
    story = json.loads(row[1])
    story.pop("_audio", None)
    story.pop("_media", None)
    return {**json.loads(row[0]), **story}


@api.get("/api/reader/works/{work_id}/audio/{token}")
def audio(work_id: int, token: str):
    with db() as conn:
        row = conn.execute("SELECT json_extract(story, '$._audio') FROM publications WHERE id=?",
                           (work_id,)).fetchone()
    path = audio_path(json.loads(row[0]).get(token)) if row and row[0] else None
    if not path:
        raise HTTPException(404, "音频未发布或已失效")
    return FileResponse(path, media_type=TYPES[path.suffix],
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@api.get("/api/reader/works/{work_id}/media/{token}")
def published_media(work_id: int, token: str):
    with db() as conn:
        row = conn.execute("SELECT json_extract(story, '$._media') FROM publications WHERE id=?",
                           (work_id,)).fetchone()
    return serve_asset(work_id, json.loads(row[0]).get(token) if row and row[0] else None)


app.include_router(api)
