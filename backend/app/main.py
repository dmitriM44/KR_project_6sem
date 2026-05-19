# file: backend/app/main.py
import os
import nats
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

nc = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global nc
    nc = await nats.connect(os.getenv("NATS_URL", "nats://nats:4222"))
    yield
    await nc.drain()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {
        "service": "backend",
        "nats": "ok" if nc and nc.is_connected else "disconnected",
        "version": "0.1.0-demo",
    }