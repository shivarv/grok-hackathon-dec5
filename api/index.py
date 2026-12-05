"""Vercel serverless entry point for the Tipping Point API.

Vercel routes /api/* here (see vercel.json). This serves the same /api/tp/*
endpoints as the Docker backend, without Postgres: the bridges feature reads
the bundled CSVs in backend/data/bridges. Locally, use docker compose instead.
"""
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

# Vercel's filesystem is read-only except /tmp (audit entries are ephemeral there).
os.environ.setdefault("AUDIT_LOG_PATH", "/tmp/audit_log.jsonl")
os.environ.setdefault("BRIDGE_DATA_DIR", str(BACKEND / "data" / "bridges"))

from fastapi import FastAPI  # noqa: E402

from app.api.routes import tipping_point  # noqa: E402

app = FastAPI(title="Tipping Point AI (Vercel)")
app.include_router(tipping_point.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok", "runtime": "vercel"}


@app.get("/api/hello")
def hello(name: str = "world"):
    return {"message": f"Hello, {name}!"}
