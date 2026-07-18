# file: backend/app/main.py
from __future__ import annotations
import asyncio
import logging
import os
from contextlib import asynccontextmanager

import nats as nats_lib
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .api.auth import router as auth_router
from .api.documents import router as documents_router
from .api.notifications import router as notifications_router
from .config import settings
from .database import Base, engine
from .worker import start_classifier_listener

logger = logging.getLogger(__name__)
nc: nats_lib.NATS | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global nc

    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created")
    except Exception as exc:
        logger.error("Database init failed: %s", exc)
        raise

    try:
        nc = await nats_lib.connect(settings.nats_url)
        logger.info("Connected to NATS at %s", settings.nats_url)
    except Exception as exc:
        logger.error("NATS connection failed: %s", exc)
        raise

    asyncio.create_task(start_classifier_listener(nc))
    os.makedirs(settings.upload_dir, exist_ok=True)

    yield

    try:
        if nc:
            await nc.drain()
    except Exception as exc:
        logger.warning("NATS drain error: %s", exc)
    await engine.dispose()


app = FastAPI(title="DocFlow Backend", version="0.1.0-demo", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(notifications_router)

_static_dir = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=_static_dir), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    index_path = os.path.join(_static_dir, "index.html")
    with open(index_path, encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/health")
async def health():
    return {
        "service": "backend",
        "nats": "ok" if nc and nc.is_connected else "disconnected",
        "version": "0.1.0-demo",
    }
