"""AI review service (FastAPI).

POST /jobs        start a review (files are read from the shared /data volume)
GET  /jobs/{id}   status, progress and result
GET  /equipment   equipment types with a catalog
GET  /health
"""
from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .catalog import available_equipment
from .pipeline import run_review

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("ai-service")

DATA_DIR = Path(os.getenv("DATA_DIR", "/data")).resolve()
app = FastAPI(title="Review Agent – AI service", version="0.1.0")

_jobs: dict[str, dict] = {}
_lock = threading.Lock()
JOB_TTL_S = 6 * 3600


class JobRequest(BaseModel):
    review_id: str
    vendor_pdf: str                 # path relative to DATA_DIR
    design_basis_pdf: str | None = None
    equipment_type: str = "circuit_breaker"
    context: str = ""               # e.g. '245 kV SF6 circuit breaker, 220 kV bay'


def _safe_path(rel: str) -> Path:
    p = (DATA_DIR / rel).resolve()
    if DATA_DIR not in p.parents:
        raise HTTPException(400, f"Path outside data directory: {rel}")
    if not p.exists():
        raise HTTPException(400, f"File not found: {rel}")
    return p


def _make_llm():
    from .gemini_client import GeminiClient
    return GeminiClient()


def _run(job_id: str, req: JobRequest, vendor: Path, db: Path | None):
    def progress(msg: str, frac: float):
        with _lock:
            _jobs[job_id].update(progress=round(frac, 3), message=msg)

    try:
        pages_dir = DATA_DIR / "pages" / req.review_id
        result = run_review(llm=_make_llm(), vendor_pdf=str(vendor), design_basis_pdf=str(db) if db else None,
                            equipment_type=req.equipment_type, pages_dir=str(pages_dir),
                            context=req.context, progress=progress)
        with _lock:
            _jobs[job_id].update(status="DONE", result=result, finished=time.time())
    except Exception as e:
        log.exception("job %s failed", job_id)
        with _lock:
            _jobs[job_id].update(status="FAILED", error=str(e), finished=time.time())


@app.get("/health")
def health():
    return {"ok": True, "model": os.getenv("GEMINI_MODEL", "gemini-helium"),
            "api_key_configured": bool(os.getenv("GEMINI_API_KEY"))}


@app.get("/equipment")
def equipment():
    return available_equipment()


@app.post("/jobs")
def create_job(req: JobRequest):
    if not os.getenv("GEMINI_API_KEY"):
        raise HTTPException(503, "GEMINI_API_KEY is not set for the AI service")
    vendor = _safe_path(req.vendor_pdf)
    db = _safe_path(req.design_basis_pdf) if req.design_basis_pdf else None
    job_id = uuid.uuid4().hex
    now = time.time()
    with _lock:
        for k in [k for k, j in _jobs.items() if j.get("finished") and now - j["finished"] > JOB_TTL_S]:
            _jobs.pop(k, None)
        _jobs[job_id] = {"status": "RUNNING", "progress": 0.0, "message": "Queued", "review_id": req.review_id}
    threading.Thread(target=_run, args=(job_id, req, vendor, db), daemon=True).start()
    return {"job_id": job_id}


@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    with _lock:
        job = _jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Unknown job (the AI service may have restarted)")
        return dict(job)
