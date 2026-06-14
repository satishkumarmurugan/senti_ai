"""
app.py — FastAPI backend (the proper API server).

Run:  uvicorn backend.app:app --host 0.0.0.0 --port 8000 --reload
(install:  pip install -r backend/requirements.txt)

Exposes the REST API under /api/* and serves the frontend (frontend/) as static
files at /. All endpoints delegate to backend.services, which owns the scheduler
and the sentinel core library.
"""
import os
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from . import services, schemas

app = FastAPI(title="Sentinel AI API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])

INTERVAL = int(os.getenv("SENTINEL_SCAN_INTERVAL", "3600"))
WRITE_BACK = os.getenv("SENTINEL_WRITE_BACK", "1") == "1"


@app.on_event("startup")
def _startup():
    # first scan runs here so the API serves data immediately
    services.start_scheduler(interval_sec=INTERVAL, write_back=WRITE_BACK)


@app.get("/api/status")
def get_status():
    return services.status()

@app.get("/api/watchlist")
def get_watchlist():
    return services.watchlist()

@app.get("/api/entities")
def get_entities():
    return services.entities()

@app.get("/api/entity")
def get_entity(id: str = Query(...)):
    d = services.entity(id)
    if not d:
        raise HTTPException(404, "unknown entity")
    return d

@app.post("/api/ask")
def post_ask(req: schemas.AskRequest):
    q = (req.question or "").strip()
    if not q:
        raise HTTPException(400, "empty question")
    res = services.ask(q)
    if res is None:
        raise HTTPException(503, "still warming up")
    return res

@app.post("/api/run")
def post_run(req: schemas.RunRequest):
    eid = (req.entity_id or "").strip()
    if not eid:
        raise HTTPException(400, "entity_id required")
    trace = services.run_trace(eid)
    if not trace:
        raise HTTPException(404, "unknown entity")
    return trace

@app.post("/api/refresh")
def post_refresh():
    return services.refresh()

@app.post("/api/interval")
def post_interval(req: schemas.IntervalRequest):
    if req.seconds < 10:
        raise HTTPException(400, "minimum interval is 10 seconds")
    return services.set_interval(req.seconds)


# serve the frontend (mounted last so /api/* wins)
_FRONTEND = os.path.join(os.path.dirname(__file__), "..", "frontend")
app.mount("/", StaticFiles(directory=_FRONTEND, html=True), name="frontend")
