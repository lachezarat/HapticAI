import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .models.pipeline import load_jobs_from_disk
from .routers import upload, pipeline, haptic

# Configure logging so our services' INFO messages appear in the console
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    datefmt="%H:%M:%S",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    os.makedirs(settings.upload_dir, exist_ok=True)
    load_jobs_from_disk(settings.upload_dir)
    yield


app = FastAPI(
    title="HapticAI",
    description="Transform 2D video into 4DX haptic experiences using Gemini 3",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload.router, prefix="/api", tags=["upload"])
app.include_router(pipeline.router, prefix="/api", tags=["pipeline"])
app.include_router(haptic.router, prefix="/api", tags=["haptic"])


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "HapticAI"}
