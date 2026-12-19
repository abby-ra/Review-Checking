from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

CATALOG_DIR = Path(__file__).parent


@lru_cache
def load_catalog(equipment_type: str) -> dict:
    path = CATALOG_DIR / f"{equipment_type}.yaml"
    if not path.exists():
        raise ValueError(f"No catalog for equipment type '{equipment_type}' ({path.name} missing)")
    cat = yaml.safe_load(path.read_text(encoding="utf-8"))
    cat["param_index"] = {p["key"]: p for p in cat["parameters"]}
    cat["param_units"] = {p["key"]: p.get("unit", "") if p["kind"] == "numeric" else None
                          for p in cat["parameters"]}
    return cat


def available_equipment() -> list[dict]:
    out = []
    for p in sorted(CATALOG_DIR.glob("*.yaml")):
        cat = load_catalog(p.stem)
        out.append({"type": cat["equipment_type"], "label": cat["label"]})
    return out


def catalog_prompt(cat: dict) -> str:
    lines = [f"- {p['key']}: {p['label']}" + (f" [{p['unit']}]" if p.get("unit") else "")
             for p in cat["parameters"]]
    return "\n".join(lines)
