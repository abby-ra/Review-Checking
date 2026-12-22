"""LLM steps after the deterministic checks:
1. judge text requirements of the design basis (e.g. 'suitable for single and three phase auto-reclosing')
2. write the CRS: merge related raw findings + credible page observations into owner's-engineer comments
A safety net guarantees no MANDATORY raw finding is dropped or downgraded by the writer, and that the
suggested code matches the comments.
"""
from __future__ import annotations

import json
from collections import defaultdict

from .gemini_client import LLM, text_block
from .normalize import fmt

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"results": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "req_index": {"type": "integer"},
            "status": {"type": "string", "enum": ["COMPLIES", "DEVIATES", "NOT_ADDRESSED", "UNCLEAR"]},
            "explanation": {"type": "string", "description": "One or two sentences citing the offered value and page"},
            "pages": {"type": "array", "items": {"type": "integer"}},
        },
        "required": ["req_index", "status", "explanation", "pages"]}}},
    "required": ["results"],
}

JUDGE_SYSTEM = """You are an owner's engineer checking a vendor submission against design-basis requirements that cannot be checked numerically.
For each requirement decide COMPLIES, DEVIATES, NOT_ADDRESSED (the submission says nothing relevant) or UNCLEAR.
Base every decision only on the offered values listed. Cite page numbers. Do not assume compliance."""


def judge_text_requirements(llm: LLM, reqs: list[dict], facts: list[dict],
                            start_id: int = 1) -> tuple[list[dict], list[str]]:
    """Returns (findings, warnings). Requirements the model could not judge become warnings."""
    if not reqs:
        return [], []
    offered = [{"parameter": f.get("parameter"), "label": f.get("label"), "value": f.get("raw_value"),
                "unit": f.get("unit"), "condition": f.get("condition"), "page": f.get("page"),
                "page_type": f.get("page_type")} for f in facts]
    req_list = [{"req_index": i, "parameter": r.get("parameter"), "requirement": r.get("text_value") or r.get("raw_value"),
                 "label": r.get("label"), "clause": r.get("clause"), "page": r.get("page")}
                for i, r in enumerate(reqs)]
    out = llm.call_tool(
        system=JUDGE_SYSTEM,
        content=[text_block("Requirements:\n" + json.dumps(req_list, ensure_ascii=False)
                            + "\n\nOffered values from the vendor submission:\n" + json.dumps(offered, ensure_ascii=False))],
        tool_name="record_judgements", tool_description="Record a decision for every requirement.",
        schema=JUDGE_SCHEMA, max_tokens=8000)
    findings, n = [], start_id
    judged: set[int] = set()
    unclear: dict[int, str] = {}
    for res in out.get("results", []):
        i = res.get("req_index")
        if not isinstance(i, int) or not 0 <= i < len(reqs) or i in judged:
            continue
        if res.get("status") not in ("COMPLIES", "DEVIATES", "NOT_ADDRESSED"):
            unclear[i] = res.get("explanation", "")
            continue
        judged.add(i)
        if res["status"] == "COMPLIES":
            continue
        r = reqs[i]
        ref = f"Design basis {r.get('clause') or ''} (p.{r.get('page')})"
        label = r.get("label") or r.get("parameter")
        findings.append({
            "id": f"T-{n:03d}", "category": "DESIGN_BASIS",
            "severity": "MANDATORY" if r.get("mandatory", True) else "ADVISORY",
            "parameter": r.get("parameter"),
            "title": f"{label}: " + ("does not meet the design basis" if res["status"] == "DEVIATES" else "requirement not addressed"),
            "observation": f"{ref} requires: {r.get('text_value') or r.get('raw_value')}. {res.get('explanation', '')}",
            "required": f"Confirm compliance with {ref.split(' (')[0]} and revise the documents.",
            "pages": res.get("pages", []), "evidence": [], "references": [ref],
            "absence": res["status"] == "NOT_ADDRESSED",
        })
        n += 1
    warnings = []
    for i, r in enumerate(reqs):
        if i not in judged:
            text = (f"Check manually: design basis {r.get('clause') or ''} (p.{r.get('page')}) "
                    f"'{r.get('text_value') or r.get('raw_value')}' could not be judged. {unclear.get(i, '')}")
            warnings.append(" ".join(text.split()))
    return findings, warnings


CRS_SCHEMA = {
    "type": "object",
    "properties": {
        "comments": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "source_ids": {"type": "array", "items": {"type": "string"},
                               "description": "IDs of the raw findings / observations this comment covers"},
                "category": {"type": "string", "enum": ["CONSISTENCY", "UNIT", "NOT_STATED", "DESIGN_BASIS",
                                                         "MISSING_DOCUMENT", "ENGINEERING"]},
                "severity": {"type": "string", "enum": ["MANDATORY", "ADVISORY"]},
                "title": {"type": "string", "description": "Short title, max 10 words"},
                "comment": {"type": "string", "description": "The observation, with values and page references"},
                "required": {"type": "string", "description": "What the vendor must do"},
                "pages": {"type": "array", "items": {"type": "integer"}},
                "references": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["source_ids", "category", "severity", "title", "comment", "required", "pages", "references"]}},
        "suggested_code": {"type": "string", "enum": ["A", "B", "C", "D", "E"]},
        "summary": {"type": "string", "description": "2-4 sentence summary of the review outcome"},
    },
    "required": ["comments", "suggested_code", "summary"],
}

CRS_SYSTEM = """You are a senior owner's engineer writing the Comment Resolution Sheet (CRS) for a vendor document review.

You receive (a) raw findings from automatic checks, each with an id, and (b) engineering observations from page reading, ids starting with 'O-'.
Write the CRS comments:
- Merge raw findings about the same topic into one comment with lettered parts (a), (b), (c), e.g. several GTP-vs-drawing mismatches of guaranteed values become one comment.
- Every MANDATORY raw finding id must appear in the source_ids of exactly one comment. Keep its severity MANDATORY.
- Include an observation only if it is technically credible and not already covered; use category ENGINEERING, usually ADVISORY.
- Use only values and page numbers present in the input. Never invent values, clauses or standards.
- Style: factual, concise, like an experienced owner's engineer. 'comment' states what the documents say and why it is a problem; 'required' starts with a verb and states exactly what the vendor must submit, confirm or revise.
- Order: mandatory comments first, most important first.
- suggested_code: A approved (no comments), B approved with comments (only minor/advisory comments), C not approved (any mandatory deviation, inconsistency in guaranteed values or missing key documents), E returned without review (submission unreadable or wrong document)."""


def write_crs(llm: LLM, raw: list[dict], observations: list[dict], page_index: list[dict]) -> dict:
    payload = {
        "page_index": page_index,
        "raw_findings": [{k: f.get(k) for k in ("id", "category", "severity", "title", "observation", "required",
                                                 "pages", "references")} for f in raw],
        "observations": observations,
    }
    out = llm.call_tool(system=CRS_SYSTEM,
                        content=[text_block(json.dumps(payload, ensure_ascii=False))],
                        tool_name="write_crs", tool_description="Write the CRS comments.",
                        schema=CRS_SCHEMA, max_tokens=16000)
    return finalize_code(ensure_coverage(out, raw))


def ensure_coverage(out: dict, raw: list[dict]) -> dict:
    """Append any MANDATORY raw finding the writer did not cover; undo any downgrade to ADVISORY."""
    mandatory = {f["id"] for f in raw if f["severity"] == "MANDATORY"}
    for c in out.get("comments", []):
        if mandatory & set(c.get("source_ids", [])):
            c["severity"] = "MANDATORY"
    covered = {sid for c in out.get("comments", []) for sid in c.get("source_ids", [])}
    for f in raw:
        if f["severity"] == "MANDATORY" and f["id"] not in covered:
            out.setdefault("comments", []).append(raw_to_comment(f))
    return out


def finalize_code(out: dict) -> dict:
    """The suggested code may not be more favourable than the comments allow."""
    comments, code = out.get("comments", []), out.get("suggested_code")
    if any(c.get("severity") == "MANDATORY" for c in comments):
        fixed = code if code in ("C", "E") else "C"
    else:
        fixed = "B" if comments and code == "A" else code
    if fixed != code:
        out["suggested_code"] = fixed
        out["summary"] = (f"{out.get('summary') or ''} Suggested code changed from {code or 'none'} to {fixed} "
                          f"to match the comments.").strip()
    return out


def raw_to_comment(f: dict) -> dict:
    return {"source_ids": [f["id"]], "category": f["category"], "severity": f["severity"], "title": f["title"],
            "comment": f["observation"], "required": f["required"], "pages": f.get("pages", []),
            "references": f.get("references", [])}


def fallback_crs(raw: list[dict], observations: list[dict]) -> dict:
    """Used when the writer call fails: raw findings become comments one-to-one."""
    comments = [raw_to_comment(f) for f in sorted(raw, key=lambda f: f["severity"] != "MANDATORY")]
    for o in observations:
        comments.append({"source_ids": [o["id"]], "category": "ENGINEERING", "severity": "ADVISORY",
                         "title": "Engineering observation", "comment": o["observation"],
                         "required": "Clarify / confirm.", "pages": [o["page"]], "references": []})
    mandatory = any(c["severity"] == "MANDATORY" for c in comments)
    return {"comments": comments, "suggested_code": "C" if mandatory else ("B" if comments else "A"),
            "summary": f"{len(comments)} comments generated by automatic checks (CRS writer unavailable)."}


def fact_table(facts: list[dict], cat: dict) -> list[dict]:
    """Facts grouped per parameter, for the UI."""
    groups = defaultdict(list)
    for f in facts:
        groups[f.get("parameter", "")].append(f)
    rows = []
    for key, fs in groups.items():
        p = cat["param_index"].get(key)
        rows.append({"parameter": key, "label": p["label"] if p else fs[0].get("label"),
                     "in_catalog": bool(p), "values": [{"display": fmt(f), **f} for f in fs]})
    return rows
