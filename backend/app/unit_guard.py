"""Unit guard: drop a number that ignored a unit its own evidence states.

understand.validate (frozen) checks that a numeric field follows from its
evidence using only conversions the evidence states, but it always allows no
conversion at all. So it accepts these (tests/backend/test_understand.py):

- "I earn 8,000 a month" as an annual income of 8,000;
- "we earn 2 lakh a year" as an annual income of 2 rupees;
- "I own 2 hectares" as 2 acres.

apply() catches those three cases after understand() and DROPS the field: the
value becomes null, and its confidence and evidence are removed. It never
converts the number, because code doesn't guess which figure the person
meant. A null field is simply "not stated". The matcher treats its conditions
as unknown, and the field can become the clarifying question.

The rules, each read from the field's own evidence:
- annual_income_inr, a lakh or crore amount below 1,000: the evidence says
  lakh or crore (also लाख, करोड़, లక్ష, కోటి), but the value is under 1,000.
- annual_income_inr, a monthly figure: the evidence has a monthly marker
  (month, monthly, per month, p.m., महीना/महीने, माह, मासिक, నెల), and the
  value equals a figure the evidence states, times any thousand, lakh or
  crore it names, but not 12 times one. A span that states both a monthly
  and a yearly figure can be dropped too. That costs information, never
  safety.
- land_acres in hectares: the evidence says hectares (also हेक्टेयर,
  హెక్టార్), and the value equals the number written before that word, not
  2.471 times it.

Drop-only. Removing a value can turn a condition's pass or fail into unknown,
so a status can move to needs_checking, but nothing here can make a scheme
eligible or not_eligible. tests/backend/test_unit_guard.py checks this over
generated profiles.

Off by default. app/main.py applies it only when the environment variable
UNIT_GUARD is "1" (CLAUDE.md rule 2: anything that can change a status sits
behind a flag that is off by default). Each drop is logged with the field and
the reason, never the person's text or the value.
"""
import copy
import logging
import os
import re

from app import understand as u

FLAG = "UNIT_GUARD"
GUARDED_FIELDS = ("annual_income_inr", "land_acres")
HECTARE_TO_ACRES = 2.471
REASONS = {
    "lakh_crore": "a lakh or crore amount below 1,000",
    "monthly": "a monthly figure not multiplied by 12",
    "hectare": "a hectare figure not converted to acres",
}

log = logging.getLogger("yojanamitra.unit_guard")

# understand.py's own unit words, so the guard reads units exactly as the
# validator that let these values through does, plus the "p.m." abbreviation.
_MONTHLY = re.compile(u._MONTH.pattern + r"|\bp\.\s?m\.", re.I)
_LAKH_CRORE = (u._UNITS["lakh"][0], u._UNITS["crore"][0])
_HECTARE_NUMBER = re.compile(r"(\d+(?:\.\d+)?)\s*-?\s*(?:" + u._HECTARE.pattern + ")", re.I)


def enabled():
    """True only when UNIT_GUARD is exactly "1"."""
    return os.getenv(FLAG, "").strip() == "1"


def _evidence_text(evidence, key):
    value = (evidence or {}).get(key)
    if isinstance(value, list):
        return " ".join(v for v in value if isinstance(v, str))
    return value if isinstance(value, str) else ""


def _figures(text):
    """Every number in the text, times each multiplier the text names."""
    multipliers = [1.0] + [m for rx, m in u._UNITS.values() if rx.search(text)]
    return [n * m for n in u._numbers(text) for m in multipliers]


def _equals_any(value, figures):
    return any(u._close(value, f) for f in figures)


def reason_to_drop(key, value, evidence_text):
    """The rule that drops this field, or None to keep it."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not evidence_text:
        return None
    if key == "annual_income_inr":
        if value < 1000 and any(rx.search(evidence_text) for rx in _LAKH_CRORE):
            return "lakh_crore"
        if _MONTHLY.search(evidence_text):
            figures = _figures(evidence_text)
            if _equals_any(value, figures) and not _equals_any(value, [f * 12 for f in figures]):
                return "monthly"
    elif key == "land_acres":
        hectares = [n for m in _HECTARE_NUMBER.finditer(evidence_text) for n in u._numbers(m.group(1))]
        if _equals_any(value, hectares) and not _equals_any(value, [h * HECTARE_TO_ACRES for h in hectares]):
            return "hectare"
    return None


def apply(understood):
    """(a copy of understood with the guarded fields dropped, the drops).

    The input is never changed: understand() hands out dicts that its cache
    still holds. Each drop is {"field", "rule", "reason"}."""
    out = copy.deepcopy(understood)
    profile = out.get("profile") or {}
    drops = []
    for key in GUARDED_FIELDS:
        rule = reason_to_drop(key, profile.get(key), _evidence_text(out.get("evidence"), key))
        if rule is None:
            continue
        profile[key] = None
        for part in ("confidence", "evidence", "evidence_en"):
            if isinstance(out.get(part), dict):
                out[part].pop(key, None)
        drops.append({"field": key, "rule": rule, "reason": REASONS[rule]})
        log.info("unit guard dropped %s: %s", key, REASONS[rule])
    return out, drops
