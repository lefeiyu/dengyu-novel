from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1] / "frontend"


def serve(app: FastAPI, product: str):
    """Expose only this product's assets and the shared player."""
    page = ROOT / product
    if (page / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=page / "assets"))
    app.mount("/shared", StaticFiles(directory=ROOT / "shared"))

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(page / "index.html")
