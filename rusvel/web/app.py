from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from rusvel.db.database import init_db
from rusvel.web.routes import router

app = FastAPI(title="Rusvel Marketing Agency", version="0.1.0")

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# Create static dir if it doesn't exist
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(router)


@app.on_event("startup")
def startup():
    init_db()


def run():
    """Run the dashboard server."""
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
