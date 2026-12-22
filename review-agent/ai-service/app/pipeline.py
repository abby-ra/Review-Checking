"""The review pipeline: read pages -> extract facts -> check -> write CRS."""
from __future__ import annotations

import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

from .catalog import load_catalog
from .checks import run_all_checks
from .gemini_client import LLM
from .crs import fallback_crs, judge_text_requirements, write_crs
from .extract import extract_requirements_page, extract_vendor_page
from .normalize import normalize_fact
from .pdf_utils import load_pdf

log = logging.getLogger(__name__)
Progress = Callable[[str, float], None]

CONCURRENCY = int(os.getenv("GEMINI_CONCURRENCY", "2"))


def _parallel(fn, items, progress: Progress, label: str, start: float, end: float):
    """Returns (results, errors, failed item numbers); a failed item's result is None."""
    results, done = [None] * len(items), 0
    errors, failed = [], []
    with ThreadPoolExecutor(max_workers=CONCURRENCY) as ex:
        futures = {ex.submit(fn, it): i for i, it in enumerate(items)}
        for fut in as_completed(futures):
            i = futures[fut]
            try:
                results[i] = fut.result()
            except Exception as e:  # one bad page must not kill the review
                log.exception("%s failed for item %s", label, i + 1)
                errors.append(f"{label} p.{i + 1}: {e}")
                failed.append(i + 1)
            done += 1
            progress(f"{label}: {done}/{len(items)} pages", start + (end - start) * done / len(items))
    return results, errors, sorted(failed)


def _page_list(pages: list[int]) -> str:
    return ("page " if len(pages) == 1 else "pages ") + ", ".join(map(str, pages))


def run_review(*, llm: LLM, vendor_pdf: str, design_basis_pdf: str | None, equipment_type: str,
               pages_dir: str, context: str = "", progress: Progress = lambda m, p: None) -> dict:
    cat = load_catalog(equipment_type)
    warnings: list[str] = []

    progress("Reading vendor document", 0.02)
    vpages = load_pdf(vendor_pdf, pages_dir, prefix="vendor")
    progress("Reading vendor pages", 0.05)

    # 1. vendor pages -> page info + facts
    page_out, errs, unread = _parallel(lambda p: extract_vendor_page(llm, p, len(vpages), cat),
                               vpages, progress, "Reading vendor pages", 0.05, 0.6)
    if vpages and len(unread) == len(vpages):
        raise RuntimeError(f"None of the {len(vpages)} vendor pages could be read. First error: {errs[0]}")
    warnings += errs
    incomplete: list[str] = []      # why this review cannot be treated as complete
    if unread:
        incomplete.append(f"vendor {_page_list(unread)} could not be read")
    pages, facts, observations = [], [], []
    for vp, po in zip(vpages, page_out):
        po = po or {"page_type": "OTHER", "title": "(could not be read)", "facts": [], "listed_documents": [],
                    "observations": [], "existing_review_comments": [], "page": vp.number}
        pages.append({
            "page": vp.number, "page_type": po.get("page_type", "OTHER"), "title": po.get("title", ""),
            "drawing_number": po.get("drawing_number"), "revision": po.get("revision"),
            "listed_documents": po.get("listed_documents", []),
            "existing_review_comments": po.get("existing_review_comments", []),
            "image_file": os.path.basename(vp.image_path),
        })
        facts += [normalize_fact(f, cat["param_units"]) for f in po.get("facts", [])]
        for o in po.get("observations", []):
            observations.append({"id": f"O-{len(observations) + 1:03d}", "page": vp.number,
                                  "observation": o.get("observation", ""), "basis": o.get("basis", "")})

    # 2. design basis -> requirements
    reqs: list[dict] = []
    if design_basis_pdf:
        progress("Reading design basis", 0.6)
        dpages = load_pdf(design_basis_pdf, pages_dir, prefix="designbasis")
        progress("Reading design basis pages", 0.6)
        req_out, errs, db_unread = _parallel(lambda p: extract_requirements_page(llm, p, cat, context),
                                  dpages, progress, "Reading design basis pages", 0.6, 0.8)
        warnings += errs
        if db_unread:
            incomplete.append(f"design basis {_page_list(db_unread)} could not be read")
        for r in req_out:
            reqs += [normalize_fact({**x, "placeholder": False}, cat["param_units"]) for x in (r or [])]

    # 3. deterministic checks
    progress("Checking values", 0.82)
    checked = run_all_checks(pages, facts, reqs, cat)
    raw = checked["findings"]
    if checked["unchecked_requirements"]:
        progress("Checking text requirements", 0.85)
        try:
            text_findings, text_warnings = judge_text_requirements(llm, checked["unchecked_requirements"], facts)
            raw += text_findings
            warnings += text_warnings
        except Exception as e:
            log.exception("text requirement judging failed")
            warnings.append(f"Text requirements not checked: {e}")
            incomplete.append("design basis text requirements were not checked")

    # "Not submitted" / "not stated" cannot be claimed while some pages are unread
    if unread:
        unsure = [f for f in raw if f.get("absence")]
        raw = [f for f in raw if not f.get("absence")]
        warnings += [f"Not confirmed because {_page_list(unread)} could not be read: {f['title']}" for f in unsure]

    # 4. CRS
    progress("Writing CRS comments", 0.9)
    page_index = [{"page": p["page"], "type": p["page_type"], "title": p["title"],
                   "drawing_number": p.get("drawing_number")} for p in pages]
    try:
        crs = write_crs(llm, raw, observations, page_index)
    except Exception as e:
        log.exception("CRS writer failed")
        warnings.append(f"CRS writer failed, raw findings used: {e}")
        crs = fallback_crs(raw, observations)

    if incomplete:
        crs["summary"] = f"INCOMPLETE REVIEW: {'; '.join(incomplete)}. Re-run before use. {crs.get('summary', '')}".strip()
        if crs.get("suggested_code") != "C":
            crs["suggested_code"] = None    # no approval can be suggested from a partial review

    progress("Done", 1.0)
    return {
        "equipment_type": equipment_type,
        "pages": pages,
        "facts": facts,
        "requirements": reqs,
        "raw_findings": raw,
        "observations": observations,
        "comments": crs.get("comments", []),
        "suggested_code": crs.get("suggested_code"),
        "summary": crs.get("summary", ""),
        "warnings": warnings,
    }
