"""Run locally with: python -m uvicorn app:app --port 8012"""

import os
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from inspection import load_rules
from service import Document, Inspector, Report

app = FastAPI(title="AI-2 Compliance Inspection")
inspector = Inspector(os.getenv("AI2_MODEL", "qwen2.5:3b"))


@app.middleware("http")
async def private_response(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    )
    return response


def active_rules():
    try:
        return load_rules()
    except (OSError, ValueError):
        raise HTTPException(503, "Rule book unavailable.")


@app.post("/api/inspect")
async def inspect(document: Document) -> Report:
    rules = active_rules()
    async with httpx.AsyncClient(
        base_url="http://127.0.0.1:11434", timeout=httpx.Timeout(85, connect=4), trust_env=False
    ) as client:
        report = await inspector.inspect(document, rules, client)
    if active_rules() != report.rules:
        raise HTTPException(409, "Rules changed during inspection. Please retry.")
    return report


app.mount("/", StaticFiles(directory=Path(__file__).with_name("web"), html=True))
