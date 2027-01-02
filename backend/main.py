"""Single-origin, trusted local workspace. The creator API has no account isolation yet."""
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import creator, reader
from .frontend import ROOT

app = FastAPI(title="灯屿 · StoryForge")
app.include_router(reader.api)
app.include_router(creator.api)
app.mount("/studio-assets", StaticFiles(directory=ROOT/"creator/studio-assets"))
app.mount("/assets", StaticFiles(directory=ROOT / "reader/assets"))
app.mount("/shared", StaticFiles(directory=ROOT / "shared"))

# Serve preview media, never raw novel uploads or the database.
for folder in ("covers", "characters", "scenes", "ai_assets", "audio"):
    directory = creator.UPLOAD_DIR / folder
    directory.mkdir(parents=True, exist_ok=True)
    app.mount(f"/uploads/{folder}", StaticFiles(directory=directory))


@app.middleware("http")
async def revalidate_static_code(request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.endswith((".js", ".css")) and (path.startswith("/studio-assets/") or path.startswith("/assets/") or path.startswith("/shared/")):
        response.headers["Cache-Control"] = "no-cache"
    return response


def page(product):
    html = (ROOT / product / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(html.replace("<body>", "<body data-unified>", 1),
                        headers={"Cache-Control": "no-store"})


@app.get("/creator", include_in_schema=False)
def studio():
    return page("creator")


@app.get("/", include_in_schema=False)
@app.get("/bookshelf", include_in_schema=False)
@app.get("/history", include_in_schema=False)
@app.get("/profile", include_in_schema=False)
@app.get("/book/{work_id:int}", include_in_schema=False)
@app.get("/read/{work_id:int}", include_in_schema=False)
def library():
    return page("reader")
