import json

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from app import BASE, db, playback

app = FastAPI(title="StoryForge Reader")
app.get("/playback.js")(playback)


@app.get("/")
def home():
    return FileResponse(BASE / "reader.html")


@app.get("/api/reader/works")
def catalog():
    with db() as conn:
        return [json.loads(row[0]) for row in conn.execute("SELECT summary FROM publications ORDER BY id DESC")]


@app.get("/api/reader/works/{work_id}")
def detail(work_id: int):
    with db() as conn:
        row = conn.execute("SELECT summary, story FROM publications WHERE id=?", (work_id,)).fetchone()
    if not row:
        raise HTTPException(404, "作品未发布或已下架")
    return {**json.loads(row[0]), **json.loads(row[1])}
