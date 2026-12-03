"""Corrections: the person's own fixes to what understand() extracted.

POST /match takes an optional `corrections` object, {field: value}. A value
sets that profile field, and null removes it ("not given"). main.py applies
the corrections right after understand() and the unit guard, on a copy,
before retrieval and matching. The cached understand() result is never
changed.

- EDITABLE is the allowlist: each field's type, and its allowed values or
  range. It matches what understand.validate accepts and what the matcher
  compares. other_facts, family, applying_for and prior_benefit_schemes are
  not editable. frontend/src/lib/profile-fields.ts holds a copy, which
  tests/backend/test_corrections.py checks against this one.
- validate() normalises a request's corrections, or raises ValueError listing
  every problem; MatchRequest turns that into a 422.
- apply() overlays them onto a copy of understand()'s result:
  - A set value enters at confidence "high", with CORRECTED_EVIDENCE as its
    evidence. That marker contains no basis word, so the matcher reads a
    corrected income as basis unknown and corrected land as ownership
    unknown. A correction can therefore never be more decisive than the same
    number typed without "our family" or "I own": income over a cap and land
    over a limit come out unknown, not fail. An age a follow-up answer gives
    as an ambiguous date of birth enters at "low" instead (confidence_for). A follow-up answer that
    app/answers.py parses is a correction too, applied by this same apply().
    Its evidence is the answer text the person typed, so it weighs exactly
    what those words would weigh in the description.
  - A value equal to the extracted one, compared after normalising (state
    case, 150000 vs 150000.0, an occupation's case and spacing), is a
    confirmation. It keeps the extracted evidence, so a confirmed "our
    family income is 1.5 lakh" keeps its family basis; only the confidence
    rises to "high".
  - A removal sets the value to null and drops its confidence and evidence.
    It can only make a result less decisive, with one exception, which is
    refused: removing education_stage while education_class is still given.
    The matcher reads the stage from the class when no stage is stated, so
    that removal could turn an unknown stage check into a pass.
- retrieval_line() is the short English line main.py appends to the
  retrieval query when the person changed or removed their state or
  occupation, so retrieval reflects the corrected profile.
"""
import copy
import math
import re

from app import understand as u

CORRECTED_EVIDENCE = "[corrected]"
MAX_OCCUPATION_CHARS = 80

EDITABLE = {
    "occupation": {"type": "text", "max_length": MAX_OCCUPATION_CHARS},
    "state": {"type": "enum", "values": list(u.STATES)},
    "age": {"type": "integer", "min": 1, "max": 119},
    "gender": {"type": "enum", "values": list(u.ENUMS["gender"])},
    "annual_income_inr": {"type": "integer", "min": 0, "max": 1_000_000_000},
    "land_acres": {"type": "number", "min": 0, "max": 100_000},
    "caste_category": {"type": "enum", "values": list(u.ENUMS["caste_category"])},
    "education_class": {"type": "integer", "min": 1, "max": 12},
    "education_stage": {"type": "enum", "values": list(u.ENUMS["education_stage"])},
    "residence": {"type": "enum", "values": list(u.ENUMS["residence"])},
    "marital_status": {"type": "enum", "values": list(u.ENUMS["marital_status"])},
    "disability_percent": {"type": "integer", "min": 0, "max": 100},
    "is_minority": {"type": "boolean"},
    "bpl_household": {"type": "boolean"},
    "registered_construction_worker": {"type": "boolean"},
}
# The fields whose correction changes the retrieval query (retrieval_line).
RETRIEVAL_FIELDS = ("state", "occupation")


class CorrectionConflict(ValueError):
    """A set of corrections that is valid field by field but can't be applied."""


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _normalise(key, value):
    """(normalised value, None) or (None, problem) for one field."""
    spec = EDITABLE[key]
    kind = spec["type"]
    if value is None:
        return None, None                                     # a removal
    if kind == "text":
        if not isinstance(value, str):
            return None, f"{key} must be text"
        text = re.sub(r"\s+", " ", value).strip().lower()
        if not text:
            return None, f"{key} must not be empty"
        if len(text) > spec["max_length"]:
            return None, f"{key} must be at most {spec['max_length']} characters"
        return text, None
    if kind == "enum":
        match = next((v for v in spec["values"] if isinstance(value, str) and v.casefold() == value.strip().casefold()),
                     None)
        if match:
            return match, None
        allowed = spec["values"] if len(spec["values"]) <= 8 else f"the {len(spec['values'])} listed values"
        return None, f"{key} must be one of {allowed} (got {value!r})"
    if kind == "boolean":
        return (value, None) if isinstance(value, bool) else (None, f"{key} must be true or false (got {value!r})")
    if not _is_number(value):
        return None, f"{key} must be a number (got {value!r})"
    if kind == "integer":
        if float(value) != int(value):
            return None, f"{key} must be a whole number (got {value!r})"
        value = int(value)
    if not spec["min"] <= value <= spec["max"]:
        return None, f"{key} must be between {spec['min']} and {spec['max']} (got {value!r})"
    return value, None


def validate(corrections):
    """The corrections, normalised, or None when there are none. Raises
    ValueError naming every problem."""
    if corrections is None:
        return None
    if not isinstance(corrections, dict):
        raise ValueError("corrections must be an object of {field: value}")
    problems, out = [], {}
    for key, value in corrections.items():
        if key not in EDITABLE:
            problems.append(f"{key!r} is not an editable field")
            continue
        normalised, problem = _normalise(key, value)
        if problem:
            problems.append(problem)
        else:
            out[key] = normalised
    if problems:
        raise ValueError("; ".join(problems))
    return out


def same_value(key, extracted, corrected):
    """Whether a correction equals the extracted value, after normalising."""
    if extracted is None or corrected is None:
        return False
    if EDITABLE[key]["type"] in ("integer", "number"):
        return _is_number(extracted) and _is_number(corrected) and math.isclose(extracted, corrected,
                                                                                 rel_tol=0, abs_tol=1e-9)
    if EDITABLE[key]["type"] == "boolean":
        return extracted is corrected
    if isinstance(extracted, str) and isinstance(corrected, str):
        squash = lambda s: re.sub(r"\s+", " ", s).strip().casefold()   # noqa: E731
        return squash(extracted) == squash(corrected)
    return False


def with_words(evidence, words):
    """understand()'s evidence for a field (one span, a list, or none) with
    the person's reply added as one more span. The matcher joins the spans,
    so it reads both, as it would if both were in the description."""
    spans = [s for s in (evidence if isinstance(evidence, list) else [evidence]) if isinstance(s, str) and s.strip()]
    if not spans:
        return words
    return spans if words in spans else [*spans, words]


def apply(understood, corrections, evidence_for=None, confidence_for=None):
    """(a copy of understood with the corrections applied, what was done).

    corrections must already be validated. What was done maps each field to
    "set" (a new value), "confirmed" (the extracted value, normalised) or
    "removed". Raises CorrectionConflict for a removal that could make a
    result more decisive (see the module docstring).

    evidence_for gives a set value's evidence when the person's own words
    exist: a parsed follow-up answer (app/answers.py) carries the answer text
    they typed. That makes it exactly as decisive as the same words typed in
    the description. Any other set value carries CORRECTED_EVIDENCE. When an
    answer confirms the extracted value, its words are added to the extracted
    evidence (see with_words) rather than replacing it, for the same reason.

    confidence_for gives a value's confidence when it isn't "high": an age
    app/dob.py read from a date whose day/month order changes it is "low",
    so the matcher never uses it."""
    out = copy.deepcopy(understood)
    profile = out.setdefault("profile", {})
    confidence = out.setdefault("confidence", {})
    evidence = out.setdefault("evidence", {})
    evidence_en = out.get("evidence_en") if isinstance(out.get("evidence_en"), dict) else {}
    done = {}
    for key, value in (corrections or {}).items():
        if value is None:
            profile[key] = None
            confidence.pop(key, None)
            evidence.pop(key, None)
            evidence_en.pop(key, None)
            done[key] = "removed"
            continue
        if same_value(key, profile.get(key), value):
            done[key] = "confirmed"                    # keeps the extracted evidence
            if words := (evidence_for or {}).get(key):
                # A reply that confirms the value adds its words to that
                # evidence, so the basis it states ("family income 1.5 lakh")
                # is read as if both had been typed in the description.
                evidence[key] = with_words(evidence.get(key), words)
        else:
            evidence[key] = (evidence_for or {}).get(key) or CORRECTED_EVIDENCE
            evidence_en.pop(key, None)
            done[key] = "set"
        profile[key] = value
        confidence[key] = (confidence_for or {}).get(key, "high")
    if done.get("education_stage") == "removed" and profile.get("education_class") is not None:
        raise CorrectionConflict("education_stage can't be removed while education_class is given: the class sets "
                                 "the stage then. Correct the stage, or remove the class too.")
    return out, done


def retrieval_line(done, profile):
    """"State: Telangana. Occupation: farmer." for the retrieval query, when
    the person set a new state or occupation or removed one; "" otherwise.
    It names the corrected profile's state and occupation, whichever are
    still given."""
    if not any(done.get(f) in ("set", "removed") for f in RETRIEVAL_FIELDS):
        return ""
    parts = [f"{label}: {profile[f]}." for f, label in (("state", "State"), ("occupation", "Occupation"))
             if profile.get(f)]
    return " ".join(parts)
