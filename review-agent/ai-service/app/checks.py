"""Deterministic review checks. Input: normalised facts / requirements. Output: raw findings.

Each raw finding:
  {id, category, severity, parameter, title, observation, required, pages, evidence, references}
"absence": True marks findings that say something is NOT in the submission; they are only
reliable when every page could be read.
categories: CONSISTENCY, UNIT, NOT_STATED, DESIGN_BASIS, MISSING_DOCUMENT
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from .normalize import bounds, fmt, lc_first, normalize_text, uc_first

REL_TOL = 0.01  # values within 1 % are treated as equal

PAGE_TYPE_LABEL = {
    "GTP": "GTP", "GA_DRAWING": "GA drawing", "SCHEMATIC": "schematic", "BOM": "BOM",
    "RATING_PLATE": "rating plate", "SUPPORT_STRUCTURE": "support structure drawing",
    "TERMINAL_CONNECTOR": "terminal connector drawing", "DRAWING_LIST": "drawing list",
    "QAP": "QAP", "TEST_REPORT": "test report", "CALCULATION": "calculation",
    "CATALOGUE": "catalogue", "TRANSMITTAL": "transmittal", "REVIEW_STAMP": "cover sheet", "OTHER": "page",
}


def _where(f: dict) -> str:
    return f"{PAGE_TYPE_LABEL.get(f.get('page_type', 'OTHER'), 'page')} p.{f.get('page')}"


def _label(cat: dict, key: str, fallback: str = "") -> str:
    p = cat["param_index"].get(key)
    return p["label"] if p else (fallback or key.replace("other:", "").replace("_", " "))


class _Ids:
    def __init__(self):
        self.n = defaultdict(int)

    def __call__(self, prefix: str) -> str:
        self.n[prefix] += 1
        return f"{prefix}-{self.n[prefix]:03d}"


def _family(c: str | None) -> str:
    return {"<=": "le", "<": "le", ">=": "ge", ">": "ge", "range": "rng"}.get(c or "", "eq")


def _close(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return a is b
    return abs(a - b) <= max(abs(a), abs(b)) * REL_TOL + 1e-9


def _same_value(a: dict, b: dict, kind: str) -> bool:
    if kind == "text" or a.get("comparator") == "text" or b.get("comparator") == "text":
        ta = normalize_text(a.get("text_value") or a.get("raw_value"))
        tb = normalize_text(b.get("text_value") or b.get("raw_value"))
        return ta == tb or (bool(ta) and bool(tb) and (ta in tb or tb in ta))
    return (_family(a.get("comparator")) == _family(b.get("comparator"))
            and _close(a.get("value_n"), b.get("value_n"))
            and _close(a.get("value_max_n"), b.get("value_max_n")))


def _conditions_compatible(a: dict, b: dict) -> bool:
    ca, cb = normalize_text(a.get("condition")), normalize_text(b.get("condition"))
    return not ca or not cb or ca == cb


def _usable(f: dict, kind: str) -> bool:
    if f.get("placeholder") or f.get("unit_problem"):
        return False
    if kind == "numeric":
        return f.get("value_n") is not None
    return bool((f.get("text_value") or f.get("raw_value") or "").strip())


# ---------------------------------------------------------------- consistency inside the submission
def check_consistency(facts: list[dict], cat: dict, ids: _Ids) -> list[dict]:
    findings = []
    groups: dict[str, list[dict]] = defaultdict(list)
    for f in facts:
        p = cat["param_index"].get(f.get("parameter", ""))
        if p and _usable(f, p["kind"]):
            groups[p["key"]].append(f)

    for key, fs in groups.items():
        kind = cat["param_index"][key]["kind"]
        # cluster equal values
        clusters: list[list[dict]] = []
        for f in fs:
            for c in clusters:
                if _same_value(c[0], f, kind):
                    c.append(f)
                    break
            else:
                clusters.append([f])
        if len(clusters) < 2:
            continue
        # a real conflict needs two different values on different pages whose conditions don't explain it
        conflict = any(
            a["page"] != b["page"] and _conditions_compatible(a, b)
            for i, ca in enumerate(clusters) for cb in clusters[i + 1:] for a in ca for b in cb
        )
        if not conflict:
            continue
        label = _label(cat, key)
        parts = []
        for c in clusters:
            where = ", ".join(sorted({_where(f) for f in c}, key=lambda s: int(s.rsplit("p.", 1)[1])))
            parts.append(f"{fmt(c[0])} ({where})")
        pages = sorted({f["page"] for f in fs})
        findings.append({
            "id": ids("C"), "category": "CONSISTENCY", "severity": "MANDATORY", "parameter": key,
            "title": f"{label}: different values in the submission",
            "observation": f"The documents give different values for {lc_first(label)}: " + "; ".join(parts) + ".",
            "required": f"State one consistent {lc_first(label)} for the offered breaker in the GTP and on every drawing "
                        f"(GA, rating plate, schematic, BOM), and confirm which value is guaranteed.",
            "pages": pages, "evidence": [_ev(f) for f in fs], "references": [],
        })
    return findings


def _ev(f: dict) -> dict:
    return {"page": f.get("page"), "page_type": f.get("page_type"), "value": fmt(f),
            "raw_value": f.get("raw_value"), "quote": f.get("quote")}


# ---------------------------------------------------------------- units
def check_units(facts: list[dict], cat: dict, ids: _Ids) -> list[dict]:
    out = []
    for f in facts:
        if f.get("unit_problem") and f.get("parameter") in cat["param_index"]:
            label = _label(cat, f["parameter"])
            out.append({
                "id": ids("U"), "category": "UNIT", "severity": "MANDATORY", "parameter": f["parameter"],
                "title": f"{label}: incorrect or unclear unit",
                "observation": f"{uc_first(_where(f))} gives {lc_first(label)} as '{f.get('raw_value')}' "
                               f"with unit '{f.get('unit')}'. {f['unit_problem']}",
                "required": f"Correct the unit and state {lc_first(label)} in "
                            f"{cat['param_index'][f['parameter']].get('unit') or 'the correct unit'}.",
                "pages": [f["page"]], "evidence": [_ev(f)], "references": [],
            })
    return out


# ---------------------------------------------------------------- required values not stated
def check_required_parameters(facts: list[dict], cat: dict, ids: _Ids) -> list[dict]:
    out = []
    by_key: dict[str, list[dict]] = defaultdict(list)
    for f in facts:
        by_key[f.get("parameter", "")].append(f)
    for key in cat.get("required_parameters", []):
        p = cat["param_index"].get(key)
        if not p:
            continue
        fs = by_key.get(key, [])
        if any(_usable(f, p["kind"]) for f in fs):
            continue
        label = p["label"]
        if fs:
            given = "; ".join(f"'{f.get('raw_value')}' ({_where(f)})" for f in fs)
            obs = f"{label} is not stated as a value. The submission gives: {given}."
        else:
            obs = f"{label} is not stated anywhere in the submission."
        out.append({
            "id": ids("N"), "category": "NOT_STATED", "severity": "MANDATORY", "parameter": key,
            "title": f"{label}: not stated",
            "observation": obs,
            "required": f"State the guaranteed {lc_first(label)}" + (f" in {p['unit']}" if p.get("unit") else "")
                        + " in the GTP.",
            "pages": sorted({f["page"] for f in fs}), "evidence": [_ev(f) for f in fs], "references": [],
            "absence": True,
        })
    return out


# ---------------------------------------------------------------- submission completeness
def _norm_dwg(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def check_documents(pages: list[dict], cat: dict, ids: _Ids) -> list[dict]:
    out = []
    present = {p.get("page_type") for p in pages}
    for req in cat.get("required_documents", []):
        if req["type"] not in present:
            out.append({
                "id": ids("D"), "category": "MISSING_DOCUMENT", "severity": req.get("severity", "MANDATORY"),
                "parameter": None,
                "title": f"{req['label']} not submitted",
                "observation": f"The submission does not include the {lc_first(req['label'])}.",
                "required": f"Submit the {lc_first(req['label'])} for review.",
                "pages": [], "evidence": [], "references": [], "absence": True,
            })

    # drawings listed on a drawing list but not included in the PDF
    included = {_norm_dwg(p.get("drawing_number") or "") for p in pages if p.get("drawing_number")}
    included.discard("")
    for p in pages:
        if p.get("page_type") not in ("DRAWING_LIST", "TRANSMITTAL"):
            continue
        for d in p.get("listed_documents", []):
            num = _norm_dwg(d.get("number", ""))
            if not num or any(num == i or i.startswith(num) or num.startswith(i) for i in included):
                continue
            out.append({
                "id": ids("D"), "category": "MISSING_DOCUMENT", "severity": "MANDATORY", "parameter": None,
                "title": f"Listed drawing {d.get('number')} not included",
                "observation": f"The drawing list (p.{p['page']}) lists {d.get('number')} '{d.get('title', '')}', "
                               f"but this drawing is not in the submission.",
                "required": f"Submit drawing {d.get('number')} or correct the drawing list.",
                "pages": [p["page"]], "evidence": [], "references": [], "absence": True,
            })
    return out


# ---------------------------------------------------------------- design basis / customer spec
def evaluate(req: dict, f: dict) -> bool | None:
    """True = complies, False = deviates, None = cannot judge numerically."""
    L, Lmax = req.get("value_n"), req.get("value_max_n")
    if L is None:
        return None
    lo, hi = bounds(f)
    tol = abs(L) * 1e-6 + 1e-9
    c = req.get("comparator")
    if c == "<=":
        return None if hi is None else hi <= L + tol
    if c == "<":
        return None if hi is None else (hi < L - tol or (f.get("comparator") == "<" and hi <= L + tol))
    if c == ">=":
        return None if lo is None else lo >= L - tol
    if c == ">":
        return None if lo is None else (lo > L + tol or (f.get("comparator") == ">" and lo >= L - tol))
    if c == "range":
        return None if lo is None or hi is None else lo >= L - tol and hi <= (Lmax if Lmax is not None else L) + tol
    if c == "=":
        v = f.get("value_n")
        if v is None:
            return None
        allowed = max(req.get("tolerance_n") or 0.0, abs(L) * REL_TOL)
        return abs(v - L) <= allowed + tol
    return None


def check_design_basis(facts: list[dict], reqs: list[dict], cat: dict, ids: _Ids) -> tuple[list[dict], list[dict]]:
    """Numeric requirements are checked here. Returns (findings, requirements needing an LLM / manual check)."""
    out, unchecked = [], []
    by_key: dict[str, list[dict]] = defaultdict(list)
    for f in facts:
        by_key[f.get("parameter", "")].append(f)

    for r in reqs:
        key = r.get("parameter", "")
        p = cat["param_index"].get(key)
        if not p or r.get("comparator") == "text" or r.get("value_n") is None or r.get("unit_problem"):
            unchecked.append(r)
            continue
        label = p["label"]
        ref = f"Design basis {r.get('clause') or ''} (p.{r.get('page')})".replace("  ", " ")
        offered = [f for f in by_key.get(key, []) if _usable(f, "numeric")]
        sev = "MANDATORY" if r.get("mandatory", True) else "ADVISORY"
        if not offered:
            out.append({
                "id": ids("S"), "category": "DESIGN_BASIS", "severity": sev, "parameter": key,
                "title": f"{label}: requirement not addressed",
                "observation": f"{ref} requires {lc_first(label)} {fmt(r)}. The submission does not state a value.",
                "required": f"State the guaranteed {lc_first(label)} and confirm compliance with {ref.split(' (')[0]}.",
                "pages": [], "evidence": [], "references": [ref], "absence": True,
            })
            continue
        bad = [f for f in offered if evaluate(r, f) is False]
        if bad:
            gives = "; ".join(f"{fmt(f)} ({_where(f)})" for f in bad)
            out.append({
                "id": ids("S"), "category": "DESIGN_BASIS", "severity": sev, "parameter": key,
                "title": f"{label}: does not meet the design basis",
                "observation": f"{ref} requires {lc_first(label)} {fmt(r)}. The submission gives {gives}, which does not comply.",
                "required": f"Offer {lc_first(label)} {fmt(r)} as per {ref.split(' (')[0]} and revise the documents.",
                "pages": sorted({f['page'] for f in bad}), "evidence": [_ev(f) for f in bad], "references": [ref],
            })
    return out, unchecked


def run_all_checks(pages: list[dict], facts: list[dict], reqs: list[dict], cat: dict) -> dict[str, Any]:
    ids = _Ids()
    findings = []
    findings += check_consistency(facts, cat, ids)
    findings += check_units(facts, cat, ids)
    db_findings, unchecked = check_design_basis(facts, reqs, cat, ids)
    findings += db_findings
    findings += check_required_parameters(facts, cat, ids)
    findings += check_documents(pages, cat, ids)
    return {"findings": findings, "unchecked_requirements": unchecked}
