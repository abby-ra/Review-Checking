"""Value and unit normalisation.

The model extracts each value with a comparator, number(s), tolerance and unit. This module
cleans that up in plain Python so every comparison afterwards is exact and repeatable:
units are mapped to a canonical spelling and converted to the catalog unit of the parameter.
Numbers are never compared by the model.
"""
from __future__ import annotations

import re
from typing import Any

# unit spelling -> canonical unit
_UNIT_ALIASES = {
    "kv": "kV", "kvrms": "kV", "kv(rms)": "kV", "kvr.m.s.": "kV", "kvr.m.s": "kV",
    "kvp": "kVp", "kv(peak)": "kVp", "kvpeak": "kVp", "kvpk": "kVp",
    "v": "V", "vdc": "V", "vac": "V", "volt": "V", "volts": "V",
    "ka": "kA", "karms": "kA", "ka(rms)": "kA",
    "kap": "kAp", "ka(peak)": "kAp", "kapeak": "kAp", "kapk": "kAp",
    "a": "A", "amp": "A", "amps": "A",
    "ms": "ms", "msec": "ms", "msecs": "ms", "m.secs": "ms", "m.sec": "ms", "millisecond": "ms",
    "milliseconds": "ms",
    "s": "s", "sec": "s", "secs": "s", "second": "s", "seconds": "s",
    "min": "min", "mins": "min", "minute": "min", "minutes": "min",
    "hz": "Hz",
    "mm": "mm", "m": "m", "cm": "cm",
    "mm/kv": "mm/kV",
    "kg/cm2": "kg/cm2", "kg/cm²": "kg/cm2", "kg/sq.cm": "kg/cm2", "kgf/cm2": "kg/cm2",
    "kgf/cm²": "kg/cm2", "kg/sqcm": "kg/cm2", "ksc": "kg/cm2",
    "bar": "bar", "bar(g)": "bar", "barg": "bar", "mpa": "MPa", "kpa": "kPa",
    "m/s": "m/s", "m/sec": "m/s", "km/h": "km/h", "kmph": "km/h", "km/hr": "km/h",
    "kg/m2": "kg/m2", "kg/m²": "kg/m2", "n/m2": "N/m2", "pa": "Pa",
    "w": "W", "kw": "kW",
    "g": "g",
    "°c": "°C", "degc": "°C", "degreec": "°C", "deg.c": "°C", "c": "°C", "ºc": "°C",
    "µm": "µm", "um": "µm", "micron": "µm", "microns": "µm", "μm": "µm",
    "µω": "µΩ", "μω": "µΩ", "microohm": "µΩ", "uohm": "µΩ", "µohm": "µΩ",
    "%": "%", "%/annum": "%", "%/year": "%", "%peryear": "%", "%perannum": "%",
    "kg": "kg", "t": "t", "tonne": "t",
    "n": "N", "kn": "kN", "kgf": "kgf",
    "db": "dB", "db(a)": "dB",
    "no": "", "no.": "", "nos": "", "nos.": "", "p.u.": "", "pu": "", "": "",
}

# canonical unit -> (dimension, factor to the dimension's base unit)
_DIMENSIONS = {
    "kV": ("voltage_rms", 1000.0), "V": ("voltage_rms", 1.0),
    "kVp": ("voltage_peak", 1.0),
    "kA": ("current", 1000.0), "A": ("current", 1.0),
    "kAp": ("current_peak", 1.0),
    "ms": ("time", 1.0), "s": ("time", 1000.0), "min": ("time", 60000.0),
    "Hz": ("frequency", 1.0),
    "mm": ("length", 1.0), "cm": ("length", 10.0), "m": ("length", 1000.0),
    "mm/kV": ("specific_length", 1.0),
    "kg/cm2": ("pressure", 1.0), "bar": ("pressure", 1.019716), "MPa": ("pressure", 10.19716),
    "kPa": ("pressure", 0.01019716),
    "m/s": ("speed", 1.0), "km/h": ("speed", 1 / 3.6),
    "kg/m2": ("area_load", 1.0), "N/m2": ("area_load", 1 / 9.80665), "Pa": ("area_load", 1 / 9.80665),
    "W": ("power", 1.0), "kW": ("power", 1000.0),
    "g": ("acceleration", 1.0),
    "°C": ("temperature", 1.0),
    "µm": ("thickness", 1.0),
    "µΩ": ("resistance", 1.0),
    "%": ("percent", 1.0),
    "kg": ("mass", 1.0), "t": ("mass", 1000.0),
    "N": ("force", 1.0), "kN": ("force", 1000.0), "kgf": ("force", 9.80665),
    "dB": ("sound", 1.0),
    "": ("count", 1.0),
}

# Impulse / making values are peak values by definition, but vendors often write plain 'kV' / 'kA'.
_PEAK_BASE = {"kVp": "kV", "kAp": "kA"}

PLACEHOLDER_PATTERNS = [
    r"^as\s*per\b", r"\bto\s*be\s*(confirmed|furnished|submitted|decided)\b", r"^tbd\b", r"^tba\b",
    r"^later\b", r"^will\s*be\b", r"^refer\b", r"^-+$", r"^n\.?a\.?$",
]


def canonical_unit(unit: str | None) -> str | None:
    """Map a unit spelling to the canonical unit; None if unknown."""
    if unit is None:
        return ""
    u = unit.strip().lower().replace(" ", "").replace("^2", "2")
    if len(u) > 2 and u[0] == "(" and u[-1] == ")":
        u = u[1:-1]
    if u in _UNIT_ALIASES:
        return _UNIT_ALIASES[u]
    # 'V DC', 'V AC' style suffixes
    u2 = re.sub(r"(dc|ac|rms)$", "", u)
    if u2 in _UNIT_ALIASES:
        return _UNIT_ALIASES[u2]
    return None


def convert(value: float, from_unit: str, to_unit: str) -> float | None:
    """Convert between canonical units of the same dimension; None if not convertible."""
    if from_unit == to_unit:
        return value
    a, b = _DIMENSIONS.get(from_unit), _DIMENSIONS.get(to_unit)
    if not a or not b or a[0] != b[0]:
        return None
    return value * a[1] / b[1]


def is_placeholder(raw: str | None) -> bool:
    if not raw:
        return False
    s = raw.strip().lower()
    return any(re.search(p, s) for p in PLACEHOLDER_PATTERNS)


# '4,000' and '1,05,000' use thousands separators; '0,3' and '6,5' use a decimal comma
_THOUSANDS = r"[1-9]\d{0,2}(?:,\d{2,3})*,\d{3}(?!\d)(?:\.\d+)?"
_NUM = rf"[-+]?(?:{_THOUSANDS}|\d+(?:[.,]\d+)?)"


def _to_float(num: str) -> float:
    if re.fullmatch(rf"[-+]?{_THOUSANDS}", num):
        return float(num.replace(",", ""))
    return float(num.replace(",", "."))


def parse_raw_value(raw: str) -> dict[str, Any]:
    """Best-effort parse of a value string, used to fill gaps the extractor left empty.

    Examples: '</= 50' -> <= 50; '6.0 +/- 0.3' -> 6.0 tol 0.3; 'UPTO 4000A' -> <= 4000;
    '5.5 to 6.5' -> range 5.5..6.5; '≤60m.secs' -> <= 60.
    """
    out: dict[str, Any] = {"comparator": None, "value": None, "value_max": None, "tolerance": None}
    if not raw:
        return out
    s = raw.strip().replace("≤", "<=").replace("≥", ">=").replace("</=", "<=").replace(">/=", ">=")
    s = s.replace("±", "+/-")
    low = s.lower()
    nums = [_to_float(n) for n in re.findall(_NUM, s)]
    if not nums:
        return out
    m_tol = re.search(rf"({_NUM})\s*\+/-\s*({_NUM})", s)
    m_rng = re.search(rf"({_NUM})\s*(?:-|to|–)\s*({_NUM})", s)
    if m_tol:
        out.update(comparator="=", value=_to_float(m_tol.group(1)), tolerance=abs(_to_float(m_tol.group(2))))
    elif re.search(r"(<=|upto|up\s*to|max|not\s*more\s*than|less\s*than\s*or\s*equal)", low):
        out.update(comparator="<=", value=nums[0])
    elif re.search(r"(>=|min(imum)?\b|not\s*less\s*than|at\s*least)", low):
        out.update(comparator=">=", value=nums[0])
    elif low.startswith("<") or "less than" in low:
        out.update(comparator="<", value=nums[0])
    elif low.startswith(">") or "more than" in low or "greater than" in low:
        out.update(comparator=">", value=nums[0])
    elif m_rng and _to_float(m_rng.group(2)) > _to_float(m_rng.group(1)):
        out.update(comparator="range", value=_to_float(m_rng.group(1)), value_max=_to_float(m_rng.group(2)))
    else:
        out.update(comparator="=", value=nums[0])
    return out


def normalize_text(s: str | None) -> str:
    """Normalise a text value so 'O-0.3s-CO-3min-CO' == 'O - 0.3 SEC - CO - 3 MIN - CO'."""
    if not s:
        return ""
    t = s.strip().lower()
    t = re.sub(r"^0(?=\s*-)", "o", t)          # '0-0.3 SEC-CO' typed with a zero instead of letter O
    t = re.sub(r"\bsecs?\b|\bseconds?\b", "s", t)
    t = re.sub(r"\bmins?\b|\bminutes?\b", "min", t)
    t = re.sub(r"(\d)\s*(s|sec|secs)\b", r"\1s", t)
    t = re.sub(r"[^a-z0-9.]", "", t)
    return t


def normalize_fact(fact: dict[str, Any], param_units: dict[str, str]) -> dict[str, Any]:
    """Return a copy of an extracted fact with canonical unit and converted numbers.

    Adds: unit_canonical, value_n / value_max_n / tolerance_n (in the catalog unit),
    unit_problem (str|None), placeholder (bool).
    """
    f = dict(fact)
    raw = f.get("raw_value") or ""
    f["placeholder"] = bool(f.get("placeholder")) or is_placeholder(raw)

    # fill numeric gaps from the raw string
    if f.get("comparator") in (None, "") or (f.get("value") is None and f.get("comparator") != "text"):
        parsed = parse_raw_value(raw)
        for k, v in parsed.items():
            if f.get(k) in (None, ""):
                f[k] = v
    if f.get("comparator") in (None, ""):
        f["comparator"] = "text"

    target = param_units.get(f.get("parameter", ""))
    unit_c = canonical_unit(f.get("unit"))
    f["unit_canonical"] = unit_c
    f["unit_problem"] = None
    f["value_n"] = f.get("value")
    f["value_max_n"] = f.get("value_max")
    f["tolerance_n"] = f.get("tolerance")

    if target is None or f["comparator"] == "text" or f.get("value") is None or f["placeholder"]:
        return f

    if unit_c is None:
        f["unit_problem"] = f"Unit '{f.get('unit')}' is not a recognised unit for this parameter (expected {target or 'no unit'})."
        return f
    if unit_c == "" and target != "":
        # unit omitted: assume the catalog unit, but do not flag (GTP tables often put units in a column)
        return f
    if convert(1.0, unit_c, target) is None and target in _PEAK_BASE:
        target = _PEAK_BASE[target]      # same number, the 'peak' suffix was just left out
    factor_ok = convert(1.0, unit_c, target)
    if factor_ok is None:
        f["unit_problem"] = f"Unit '{f.get('unit')}' does not match the expected unit for this parameter ({target})."
        return f
    for src, dst in (("value", "value_n"), ("value_max", "value_max_n"), ("tolerance", "tolerance_n")):
        if f.get(src) is not None:
            f[dst] = convert(float(f[src]), unit_c, target)
    return f


def bounds(f: dict[str, Any]) -> tuple[float | None, float | None]:
    """Lower / upper bound implied by a normalised offered value."""
    v, vmax, tol = f.get("value_n"), f.get("value_max_n"), f.get("tolerance_n") or 0.0
    c = f.get("comparator")
    if v is None:
        return None, None
    if c in ("<=", "<"):
        return None, v
    if c in (">=", ">"):
        return v, None
    if c == "range":
        return v, vmax if vmax is not None else v
    return v - tol, v + tol


def fmt(f: dict[str, Any]) -> str:
    """Human-readable form of a fact's value, e.g. '≤ 70 ms', '6.0 ± 0.3 kg/cm2'."""
    raw = (f.get("raw_value") or "").strip()
    c, v = f.get("comparator"), f.get("value")
    unit = f.get("unit_canonical") or f.get("unit") or ""
    if c == "text" or v is None:
        return raw or "—"
    sym = {"<=": "≤ ", "<": "< ", ">=": "≥ ", ">": "> ", "=": "", "range": ""}.get(c, "")
    num = f"{v:g}"
    if c == "range" and f.get("value_max") is not None:
        num = f"{v:g} – {f['value_max']:g}"
    if f.get("tolerance"):
        num += f" ± {f['tolerance']:g}"
    return f"{sym}{num} {unit}".strip()


def lc_first(s: str) -> str:
    """'Rated break time' -> 'rated break time'; 'SF6 alarm' stays 'SF6 alarm'."""
    if len(s) > 1 and s[0].isupper() and s[1].islower():
        return s[0].lower() + s[1:]
    return s


def uc_first(s: str) -> str:
    return s[:1].upper() + s[1:]
