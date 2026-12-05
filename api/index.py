"""Vercel serverless Python function: a hello-world API next to the frontend.

Vercel serves this file at /api/*. It has no database; the full backend
(FastAPI + Postgres + DAO layer) lives in backend/ and runs via Docker.
"""
from fastapi import FastAPI

app = FastAPI(title="Grok Hackathon (Vercel)")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/hello")
def hello(name: str = "world"):
    return {"message": f"Hello, {name}!"}
