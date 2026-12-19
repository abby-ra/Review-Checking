"""A stand-in model used in tests: returns what the model is expected to extract from the
sample submission (245 kV SF6 CB, CG Power 200-SFM-50AA, doc IND0019EPCRJIS99-PSS-EVD-06.1 R0).
Values are taken from the sample's GTP and GA pages; schematic / BOM / rating-plate values are
the ones quoted in the human reviewer's CRS for that document."""
from __future__ import annotations

import re


def F(param, label, raw, comp, value=None, unit="", **kw):
    return {"parameter": param, "label": label, "raw_value": raw, "comparator": comp, "value": value,
            "unit": unit, "quote": raw, "placeholder": kw.pop("placeholder", False), **kw}


PAGES = {
    1: {"page_type": "REVIEW_STAMP", "title": "Owner's engineer document review", "facts": [],
        "existing_review_comments": [{"ref": "Status", "text": "Code C - Not approved"}]},
    2: {"page_type": "GTP", "title": "Guaranteed Technical Particulars", "facts": [
        F("type_designation", "Manufacturer's type designation", "200-SFM-50AA", "text", text_value="200-SFM-50AA"),
        F("applicable_standards", "Standard applicable", "IEC 62271-100 / IS 13118", "text"),
        F("rated_voltage", "Rated Voltage", "245", "=", 245, "kV (rms)"),
        F("rated_breaking_current", "Rated short circuit Current", "50", "=", 50, "kA"),
        F("rated_normal_current", "Rated current", "2500", "=", 2500, "A", condition="at 40 degree C ambient"),
        F("rated_normal_current", "Rated current", "2500", "=", 2500, "A", condition="at 50 degree C site ambient"),
        F("rated_frequency", "Rated Frequency", "50", "=", 50, "Hz"),
        F("rated_making_current", "Latching current", "125", "=", 125, "kAp"),
        F("dc_component", "DC component", "48.03%", "=", 48.03, "%"),
    ]},
    3: {"page_type": "GTP", "title": "Guaranteed Technical Particulars", "facts": [
        F("break_time", "Rated Break time", "</= 50", "<=", 50, "ms"),
        F("opening_time", "Opening time", "</= 32", "<=", 32, "ms"),
        F("closing_time", "Rated Closing time", "</= 70", "<=", 70, "ms"),
        F("close_open_time", "Close open time", "</= 60", "<=", 60, "ms"),
        F("rated_short_time_current", "Rated Short-time withstand current 3 second", "50", "=", 50, "kA"),
        F("short_time_duration", "Rated Short-time withstand current", "3 second", "=", 3, "s"),
        F("rated_operating_sequence", "Rated operating duty", "O-0.3s-CO-3min-CO", "text",
          text_value="O-0.3s-CO-3min-CO"),
        F("trip_coil_voltage", "Trip coil", "220, (70 to 110%)", "=", 220, "V DC"),
        F("close_coil_voltage", "Close coil", "220, (85 to 110%)", "=", 220, "V DC"),
        F("dead_time_three_phase", "Three phase reclosing", "Not Applicable", "text", text_value="Not Applicable",
          unit="ms"),
        F("dead_time_single_phase", "Single phase reclosing", "300", "=", 300, "ms"),
        F("sf6_rated_pressure", "Rated pressure for extinguishing medium", "6.5; 5.5 to 6.5", "=", 6.5,
          "(kg/cm2)"),
        F("pole_discrepancy_opening", "Maximum pole discrepancy during opening", "</=3.3", "<=", 3.3, "ms"),
    ]},
    4: {"page_type": "GTP", "title": "Guaranteed Technical Particulars", "facts": [
        F("power_frequency_withstand", "One minute power withstand voltage", "460", "=", 460, "kV (rms)"),
        F("lightning_impulse_withstand", "Lightning impulse withstand voltage", "1050", "=", 1050, "kV (peak)"),
        F("creepage_distance", "Creepage distance to earth", "6125 or 25mm/kV", "=", 6125, "mm"),
        F("motor_voltage", "Spring charging motor rated supply voltage", "1 Ph, 240, 85-110%", "=", 240, "V AC"),
        F("motor_power", "Input Motor Wattage (Max.)", "750", "<=", 750, "W"),
    ]},
    5: {"page_type": "GTP", "title": "Guaranteed Technical Particulars", "facts": [
        F("sf6_quantity_per_pole", "Quantity of SF6 per pole", "6", "=", 6, "kg"),
        F("sf6_alarm_pressure", "Low pressure alarm", "6.0 +/- 0.3", "=", 6.0, "kg/cm2", tolerance=0.3),
        F("sf6_lockout_pressure", "Lockout pressure for opening", "5.5 +/- 0.3", "=", 5.5, "kg/cm2", tolerance=0.3),
        F("overall_height", "Height", "As per GA", "text", unit="mm", placeholder=True),
        F("seismic_level", "Seismic level", "0.5", "=", 0.5, "g"),
    ]},
    6: {"page_type": "GTP", "title": "Guaranteed Technical Particulars", "facts": [
        F("paint_shade", "Finish paint", "Shade RAL 7032", "text", text_value="RAL 7032"),
        F("main_contact_resistance", "Main contact resistance", "</= 55", "<=", 55, "μΩ"),
        F("max_ambient_temperature", "Maximum ambient air temperature", "50", "=", 50, "°C"),
    ]},
    7: {"page_type": "GTP", "title": "Guaranteed Technical Particulars", "facts": [
        F("wind_speed", "Wind load / Wind velocity", "260/80", "=", 80, "kg/cm2/m/sec"),
        F("seismic_level", "Seismic Level", "0.5", "=", 0.5, "g"),
        F("altitude", "Altitude", "1000", "=", 1000, "m"),
    ]},
    8: {"page_type": "DRAWING_LIST", "title": "List of drawings", "drawing_number": "EH4-7418-00", "facts": [],
        "listed_documents": [{"number": "EH4-7418-01", "title": "General arrangement"},
                             {"number": "EH4-7418-02", "title": "Control schematic"},
                             {"number": "EH4-7418-03", "title": "Bill of material"},
                             {"number": "EH4-7418-04", "title": "Rating plate"}]},
    9: {"page_type": "GA_DRAWING", "title": "General arrangement", "drawing_number": "EH4-7418-01-1", "revision": "R0",
        "facts": [
            F("phase_spacing", "Phase spacing", "4000", "=", 4000, "mm"),
            F("mechanism_height_above_plinth", "Mechanism height", "1781", "=", 1781, "mm"),
            F("overall_height", "Overall height", "7962", "=", 7962, "mm"),
            F("foundation_bolt_size", "Foundation bolt for structure", "M24", "text", text_value="M24"),
        ],
        "observations": [{"observation": "Operating mechanism housing is about 1781 mm above plinth and reached by a "
                                         "ladder; local manual trip may not be safely operable from ground.",
                          "basis": "GA elevation dimension 1781 and 'LADDER' label"}]},
    10: {"page_type": "GA_DRAWING", "title": "General arrangement - notes", "drawing_number": "EH4-7418-01-2",
         "revision": "R0", "facts": [
             F("rated_voltage", "RATED VOLTAGE", "245KV", "=", 245, "KV"),
             F("rated_normal_current", "RATED NORMAL CURRENT", "UPTO 4000A", "<=", 4000, "A"),
             F("rated_short_time_current", "RATED SHORT TIME CURRENT", "50KA,3SECS", "=", 50, "KA"),
             F("short_time_duration", "RATED SHORT TIME CURRENT", "50KA,3SECS", "=", 3, "SECS"),
             F("rated_operating_sequence", "RATED OPERATING DUTY CYCLE", "0-0.3 SEC-CO-3 MIN-CO", "text",
               text_value="0-0.3 SEC-CO-3 MIN-CO"),
             F("lightning_impulse_withstand", "RATED INSULATING LEVEL", "1050 Kvp", "=", 1050, "Kvp"),
             F("break_time", "RATED BREAK TIME", "≤60m.secs", "<=", 60, "m.secs"),
             F("closing_time", "RATED CLOSE TIME", "≤100m.secs", "<=", 100, "m.secs"),
             F("sf6_rated_pressure", "RATED SF6 GAS PRESSURE (AT 20 C)", "6.5 Kg/sq.cm", "=", 6.5, "Kg/sq.cm"),
             F("wind_speed", "WIND LOAD", "55 m/s", "=", 55, "m/s"),
             F("creepage_distance", "CREEPAGE DISTANCE", "6125 mm", "=", 6125, "mm"),
             F("terminal_pad_material", "UPPER & LOWER TERMINAL PADS MATERIAL", "AL", "text", text_value="Aluminium"),
             F("terminal_pad_thickness", "TERMINAL PADS THK", "22mm", "=", 22, "mm"),
         ]},
    11: {"page_type": "SCHEMATIC", "title": "Control schematic", "drawing_number": "EH4-7418-02-6", "facts": [
        F("motor_voltage", "Motor supply", "230 V AC", "=", 230, "V AC"),
    ]},
    14: {"page_type": "BOM", "title": "Bill of material", "drawing_number": "EH4-7418-03-2", "facts": [
        F("motor_voltage", "Spring charging motor", "230 V DC/AC", "=", 230, "V"),
        F("sf6_refill_pressure", "Gas refill", "6.3", "=", 6.3, "kg/cm2"),
        F("sf6_alarm_pressure", "Alarm-1", "6.1", "=", 6.1, "kg/cm2"),
        F("sf6_lockout_pressure", "Lockout", "5.5", "=", 5.5, "kg/cm2"),
    ]},
    23: {"page_type": "RATING_PLATE", "title": "Rating plate", "drawing_number": "EH4-7418-04", "facts": [
        F("rated_voltage", "Rated voltage", "245 kV", "=", 245, "kV"),
        F("rated_normal_current", "Rated normal current", "2500 A", "=", 2500, "A"),
    ]},
}


class FakeLLM:
    def __init__(self):
        self.calls = []

    def call_tool(self, *, system, content, tool_name, tool_description, schema, max_tokens=8000):
        self.calls.append(tool_name)
        if tool_name == "record_page":
            txt = " ".join(c.get("text", "") for c in content if c["type"] == "text")
            n = int(re.search(r"Page (\d+) of", txt).group(1))
            base = {"page_type": "OTHER", "title": "", "facts": [], "listed_documents": [],
                    "observations": [], "existing_review_comments": []}
            page = {**base, **PAGES.get(n, {})}
            page["facts"] = [dict(f) for f in page["facts"]]
            return page
        if tool_name == "write_crs":
            # deliberately cover only part of the findings to exercise the coverage safety net
            import json
            raw = json.loads(content[0]["text"])["raw_findings"]
            first = raw[:2]
            return {"comments": [{"source_ids": [f["id"] for f in first], "category": "CONSISTENCY",
                                  "severity": "MANDATORY", "title": "Guaranteed values differ",
                                  "comment": "(a) ... (b) ...", "required": "Revise.", "pages": [2, 10],
                                  "references": []}],
                    "suggested_code": "C", "summary": "Not approved."}
        if tool_name == "record_judgements":
            return {"results": []}
        raise AssertionError(f"unexpected tool {tool_name}")
