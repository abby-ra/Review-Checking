"""Model-based extraction: vendor pages -> facts, design-basis pages -> requirements."""
from __future__ import annotations

from .catalog import catalog_prompt
from .gemini_client import LLM, image_block, text_block
from .pdf_utils import PageData, render_page_images

PAGE_TYPES = [
    "REVIEW_STAMP", "TRANSMITTAL", "DRAWING_LIST", "GTP", "GA_DRAWING", "SCHEMATIC", "BOM",
    "RATING_PLATE", "SUPPORT_STRUCTURE", "TERMINAL_CONNECTOR", "QAP", "TEST_REPORT",
    "CALCULATION", "CATALOGUE", "OTHER",
]

COMPARATORS = ["=", "<=", "<", ">=", ">", "range", "text"]

_NUM_OR_NULL = {"type": ["number", "null"]}
_STR_OR_NULL = {"type": ["string", "null"]}

VALUE_PROPS = {
    "parameter": {"type": "string", "description": "Catalog key, or 'other:<snake_case>' if not in the catalog"},
    "label": {"type": "string", "description": "Parameter name exactly as written in the document"},
    "raw_value": {"type": "string", "description": "Value exactly as written, e.g. '</= 70', 'UPTO 4000A', 'As per GA'"},
    "comparator": {"type": "string", "enum": COMPARATORS},
    "value": _NUM_OR_NULL,
    "value_max": {**_NUM_OR_NULL, "description": "Upper value for ranges only"},
    "tolerance": {**_NUM_OR_NULL, "description": "± tolerance if given"},
    "unit": {"type": "string", "description": "Unit exactly as written ('' if none)"},
    "text_value": {**_STR_OR_NULL, "description": "For text parameters: the value text"},
    "condition": {**_STR_OR_NULL, "description": "Condition the value applies to, e.g. 'at 50 °C ambient'"},
    "quote": {"type": "string", "description": "Short verbatim snippet (≤ 20 words) showing where the value is"},
    "placeholder": {"type": "boolean", "description": "True if the value is deferred: 'As per GA', 'As per customer requirement', 'TBD'"},
}

PAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "page_type": {"type": "string", "enum": PAGE_TYPES},
        "title": {"type": "string", "description": "Page / drawing title"},
        "drawing_number": _STR_OR_NULL,
        "revision": _STR_OR_NULL,
        "facts": {"type": "array", "items": {
            "type": "object", "properties": VALUE_PROPS,
            "required": ["parameter", "label", "raw_value", "comparator", "unit", "quote", "placeholder"]}},
        "listed_documents": {"type": "array", "description": "Documents/drawings listed on a drawing list or transmittal",
                             "items": {"type": "object", "properties": {
                                 "number": {"type": "string"}, "title": {"type": "string"}},
                                 "required": ["number", "title"]}},
        "observations": {"type": "array", "description": "Engineering concerns a careful owner's engineer would raise about THIS page (not value mismatches with other pages). Be conservative; empty if none.",
                         "items": {"type": "object", "properties": {
                             "observation": {"type": "string"},
                             "basis": {"type": "string", "description": "What on the page supports this"}},
                             "required": ["observation", "basis"]}},
        "existing_review_comments": {"type": "array", "description": "Review markups / CRS boxes / stamps already present on the page from a previous reviewer, transcribed briefly",
                                     "items": {"type": "object", "properties": {
                                         "ref": {"type": "string", "description": "e.g. 'CRS Sl. No. 5'"},
                                         "text": {"type": "string"}}, "required": ["ref", "text"]}},
    },
    "required": ["page_type", "title", "facts", "listed_documents", "observations", "existing_review_comments"],
}

VENDOR_SYSTEM = """You are a senior owner's engineer extracting data from a vendor document submission for a {equipment_label}, page by page, so it can be checked for consistency and compliance.

Use these canonical parameter keys. Always map a value to the best matching key; use 'other:<snake_case>' only for technically important values with no matching key.
{catalog}

Rules:
1. Extract every technical value on the page that matches a catalog parameter: GTP rows, drawing notes, title blocks, dimension callouts, BOM/legend entries (e.g. pressure switch settings, motor rating), rating-plate fields, schematic notes (coil/motor voltages, number of trip coils).
2. Report values exactly as written in raw_value and unit, then fill comparator / value / value_max / tolerance:
   '</= 50' -> '<=' 50; 'UPTO 4000A' -> '<=' 4000 A; '6.0 +/- 0.3' -> '=' 6.0 tolerance 0.3; '5.5 to 6.5' -> 'range' 5.5..6.5; 'Not Applicable' -> 'text'.
3. Split combined values: '50KA, 3SECS' -> rated_short_time_current 50 kA AND short_time_duration 3 s. '220, (70 to 110%)' -> trip_coil_voltage 220 V (put the range in condition).
4. Put the unit from the unit column if the GTP has one. Copy wrong or odd units exactly as written; do not correct them.
5. Deferred values ('As per GA', 'As per customer requirement', 'As per IEC', 'TBD') -> placeholder=true.
6. Ignore red/colored review markups, comment boxes, CRS notes, approval stamps and arrows added by a reviewer when extracting facts. Transcribe them only in existing_review_comments.
7. Never guess a value you cannot read. Skip it rather than invent it.
8. observations: only genuine engineering concerns visible on this page (unsafe access/height, missing information the page should show, a single earthing point, a clearly wrong statement). Not cosmetic issues. Empty if none."""

DB_SCHEMA = {
    "type": "object",
    "properties": {
        "requirements": {"type": "array", "items": {
            "type": "object",
            "properties": {
                **{k: v for k, v in VALUE_PROPS.items() if k not in ("placeholder",)},
                "clause": {"type": "string", "description": "Clause / section / table reference, e.g. 'Cl. 1.7.2 item 13'"},
                "mandatory": {"type": "boolean"},
            },
            "required": ["parameter", "label", "raw_value", "comparator", "unit", "quote", "clause", "mandatory"],
        }},
    },
    "required": ["requirements"],
}

DB_SYSTEM = """You are a senior owner's engineer building a checklist from a project's design basis / technical specification. Extract every requirement that applies to the {equipment_label} being reviewed ({context}) or to all equipment (site conditions, galvanising, wind, seismic, auxiliary supply, paint, statutory requirements).

Use these canonical parameter keys; use 'other:<snake_case>' when no key fits:
{catalog}

Rules:
- One requirement per checkable value. Give the clause reference exactly.
- comparator is the requirement's limit type: 'shall not exceed 75 ms' -> '<=' 75; 'less than 75 ms' -> '<' 75; 'minimum 80 microns' -> '>=' 80; a fixed rating -> '='.
- If a table lists values per voltage level, extract only the row for this equipment's voltage level.
- Text requirements (e.g. 'suitable for single and three phase auto-reclosing') -> comparator 'text', text_value = the requirement.
- Skip requirements for other equipment. Never invent values. Empty list if the page has none."""


def extract_vendor_page(llm: LLM, page: PageData, total_pages: int, cat: dict) -> dict:
    system = VENDOR_SYSTEM.format(equipment_label=cat["label"], catalog=catalog_prompt(cat))
    images_b64 = render_page_images(page)
    intro = (f"Page {page.number} of {total_pages}."
             + (" Image 1 is the full page; images 2-3 are zoomed halves of the same page." if len(images_b64) > 1 else "")
             + "\n\nText layer of the page (may be empty or garbled for drawings; trust the image when they differ):\n"
             + (page.text.strip() or "(no text layer)"))
    content = [image_block(b) for b in images_b64] + [text_block(intro)]
    out = llm.call_tool(system=system, content=content, tool_name="record_page",
                        tool_description="Record the page type and all extracted values from this page.",
                        schema=PAGE_SCHEMA, max_tokens=12000)
    out["page"] = page.number
    for f in out.get("facts", []):
        f["page"] = page.number
        f["page_type"] = out.get("page_type", "OTHER")
    return out


def extract_requirements_page(llm: LLM, page: PageData, cat: dict, context: str) -> list[dict]:
    system = DB_SYSTEM.format(equipment_label=cat["label"], catalog=catalog_prompt(cat), context=context)
    content: list[dict] = []
    if len(page.text.strip()) < 200:      # scanned or table-as-image page: send the image
        content.append(image_block(render_page_images(page, split_drawing=False)[0]))
    content.append(text_block(f"Design basis page {page.number}:\n\n{page.text.strip() or '(no text layer, use the image)'}"))
    out = llm.call_tool(system=system, content=content, tool_name="record_requirements",
                        tool_description="Record the requirements found on this design basis page.",
                        schema=DB_SCHEMA, max_tokens=8000)
    reqs = out.get("requirements", [])
    for r in reqs:
        r["page"] = page.number
    return reqs
