# file: backend/app/main.py
from __future__ import annotations
import asyncio
import os
from contextlib import asynccontextmanager

import nats as nats_lib
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.documents import router as documents_router
from .config import settings
from .database import Base, engine
from .worker import start_classifier_listener

nc: nats_lib.NATS | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global nc

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    nc = await nats_lib.connect(settings.nats_url)
    asyncio.create_task(start_classifier_listener(nc))

    os.makedirs(settings.upload_dir, exist_ok=True)

    yield

    await nc.drain()
    await engine.dispose()


app = FastAPI(title="DocFlow Backend", version="0.1.0-demo", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents_router)


@app.get("/health")
async def health():
    return {
        "service": "backend",
        "nats": "ok" if nc and nc.is_connected else "disconnected",
        "version": "0.1.0-demo",
    }
