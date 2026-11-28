"""app/corrections.py: validation, the overlay, its conservative evidence, the
retrieval line, and the frontend's copy of the allowlist.

The removal tests are property-style, like the unit guard's. Over generated
profiles, removing fields only ever makes a result less decisive: a status
stays the same or becomes needs_checking.
"""
import copy
import json
import random
import re
from pathlib import Path

import pytest

from app import corrections, unit_guard
from app.corrections import CORRECTED_EVIDENCE, EDITABLE, CorrectionConflict, apply, retrieval_line, same_value
from app.matcher import RULES, _Context, evaluate_scheme, income_basis, land_basis
from app.postprocess import collect, finalize
from app.understand import PROFILE_KEYS

ROOT = Path(__file__).resolve().parents[2]
NOT_EDITABLE = ("other_facts", "family", "applying_for", "prior_benefit_schemes")


def understood(evidence=None, **fields):
    """An understand() result holding these fields, each at high confidence."""
    profile = {**dict.fromkeys(PROFILE_KEYS), "other_facts": [], **fields}
    ev = {k: f"spoken {k}" for k in fields}
    ev.update(evidence or {})
    return {"search_query_en": "x", "profile": profile, "confidence": {k: "high" for k in fields}, "evidence": ev,
            "clarifying_question": None, "status": "ok"}


def matched(slug, u):
    ctx = _Context(u["profile"], [], u["confidence"], u["evidence"], frozenset(RULES))
    return {"rank": 1, **evaluate_scheme(slug, ctx)}


def condition(result, field):
    return next(c for c in result["conditions"] if c["field"] == field)


# ---------------------------------------------------------------------------
# The allowlist
# ---------------------------------------------------------------------------

def test_the_allowlist_is_every_profile_field_but_the_four_left_out():
    assert set(EDITABLE) == set(PROFILE_KEYS) - set(NOT_EDITABLE)
    assert list(EDITABLE) == [k for k in PROFILE_KEYS if k in EDITABLE]          # profile order


def test_the_frontend_copy_matches():
    source = (ROOT / "frontend" / "src" / "lib" / "profile-fields.ts").read_text(encoding="utf-8")
    block = re.search(r"// BEGIN EDITABLE_FIELDS.*?export const EDITABLE_FIELDS = (\{.*?\}) as const;"
                      r"\s*// END EDITABLE_FIELDS", source, re.S)
    assert block, "the EDITABLE_FIELDS block in profile-fields.ts is missing or reshaped"
    assert json.loads(block.group(1)) == EDITABLE


# ---------------------------------------------------------------------------
# validate()
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("given, normalised", [
    ({"occupation": "  Tea   Stall Owner "}, {"occupation": "tea stall owner"}),
    ({"state": "telangana"}, {"state": "Telangana"}),
    ({"gender": "Female", "caste_category": "sc"}, {"gender": "female", "caste_category": "SC"}),
    ({"age": 45.0, "annual_income_inr": 150000}, {"age": 45, "annual_income_inr": 150000}),
    ({"land_acres": 2.5, "disability_percent": 0}, {"land_acres": 2.5, "disability_percent": 0}),
    ({"bpl_household": False, "is_minority": True}, {"bpl_household": False, "is_minority": True}),
    ({"age": None, "state": None}, {"age": None, "state": None}),                  # removals
    ({}, {}),
])
def test_valid_corrections_are_normalised(given, normalised):
    out = corrections.validate(given)
    assert out == normalised
    assert all(type(out[k]) is type(normalised[k]) for k in out)                  # 45.0 -> int 45


@pytest.mark.parametrize("given, problem", [
    ({"family": "two kids"}, "'family' is not an editable field"),
    ({"applying_for": "child"}, "'applying_for' is not an editable field"),
    ({"salary": 1}, "'salary' is not an editable field"),
    ({"age": "45"}, "age must be a number"),
    ({"age": True}, "age must be a number"),
    ({"age": 4.5}, "age must be a whole number"),
    ({"age": 0}, "age must be between 1 and 119"),
    ({"age": 120}, "age must be between 1 and 119"),
    ({"land_acres": -1}, "land_acres must be between 0 and 100000"),
    ({"land_acres": float("nan")}, "land_acres must be a number"),
    ({"annual_income_inr": 10 ** 10}, "annual_income_inr must be between"),
    ({"education_class": 13}, "education_class must be between 1 and 12"),
    ({"state": "Atlantis"}, "state must be one of"),
    ({"marital_status": "widow"}, "marital_status must be one of"),
    ({"occupation": "   "}, "occupation must not be empty"),
    ({"occupation": "x" * 81}, "occupation must be at most 80 characters"),
    ({"occupation": 7}, "occupation must be text"),
    ({"bpl_household": "yes"}, "bpl_household must be true or false"),
])
def test_invalid_corrections_are_refused(given, problem):
    with pytest.raises(ValueError, match=re.escape(problem)):
        corrections.validate(given)


def test_every_problem_is_reported_at_once():
    with pytest.raises(ValueError) as e:
        corrections.validate({"age": "x", "state": "Atlantis", "family": "y"})
    assert str(e.value).split("; ") == ["age must be a number (got 'x')",
                                        "state must be one of the 36 listed values (got 'Atlantis')",
                                        "'family' is not an editable field"]


def test_no_corrections_and_a_non_object():
    assert corrections.validate(None) is None
    with pytest.raises(ValueError, match="must be an object"):
        corrections.validate(["age"])


# ---------------------------------------------------------------------------
# apply(): a copy, at high confidence, with conservative evidence
# ---------------------------------------------------------------------------

def test_apply_never_changes_its_input():
    """understand() hands out dicts its cache still holds."""
    u = understood(age=40, state="Bihar", annual_income_inr=150000)
    u["evidence_en"] = {"age": "I am 40"}
    snapshot = copy.deepcopy(u)
    apply(u, {"age": 45, "state": None, "annual_income_inr": 150000})
    assert u == snapshot


def test_a_new_value_enters_at_high_confidence_with_the_corrected_marker():
    u = understood(age=40, evidence={"age": "I am 40 years old"})
    u["confidence"]["age"] = "low"
    u["evidence_en"] = {"age": "I am 40 years old"}
    out, done = apply(u, {"age": 45, "land_acres": 3})
    assert done == {"age": "set", "land_acres": "set"}
    assert (out["profile"]["age"], out["confidence"]["age"], out["evidence"]["age"]) == (45, "high", CORRECTED_EVIDENCE)
    assert (out["profile"]["land_acres"], out["confidence"]["land_acres"]) == (3, "high")
    assert "age" not in out["evidence_en"]


def test_a_removal_drops_value_confidence_and_evidence():
    u = understood(gender="female")
    u["evidence_en"] = {"gender": "I am a widow"}
    out, done = apply(u, {"gender": None, "age": None})
    assert done == {"gender": "removed", "age": "removed"}
    assert out["profile"]["gender"] is None
    assert "gender" not in out["confidence"] and "gender" not in out["evidence"] and "gender" not in out["evidence_en"]


@pytest.mark.parametrize("key, extracted, corrected", [
    ("state", "telangana", "Telangana"),
    ("annual_income_inr", 150000, 150000.0),
    ("land_acres", 2, 2.0),
    ("occupation", "  Tea Stall  Owner", "tea stall owner"),
    ("gender", "Female", "female"),
    ("bpl_household", True, True),
])
def test_same_as_extracted_compares_normalised_values(key, extracted, corrected):
    assert same_value(key, extracted, corrected)


@pytest.mark.parametrize("key, extracted, corrected", [
    ("annual_income_inr", 150000, 150001),
    ("annual_income_inr", None, 150000),
    ("bpl_household", True, False),
    ("occupation", "farmer", "dairy farmer"),
    ("age", True, 1),                       # a boolean is never the number 1
])
def test_different_values_are_not_the_same(key, extracted, corrected):
    assert not same_value(key, extracted, corrected)


def test_confirming_the_extracted_value_keeps_its_evidence():
    """A confirmed "our family income is 1.5 lakh" keeps its family basis."""
    u = understood(annual_income_inr=150000, evidence={"annual_income_inr": "our family income is 1.5 lakh"})
    u["confidence"]["annual_income_inr"] = "medium"
    out, done = apply(u, corrections.validate({"annual_income_inr": 150000.0}))
    assert done == {"annual_income_inr": "confirmed"}
    assert out["evidence"]["annual_income_inr"] == "our family income is 1.5 lakh"
    assert out["confidence"]["annual_income_inr"] == "high"


def test_the_marker_states_no_basis():
    assert income_basis(CORRECTED_EVIDENCE) is None
    assert land_basis(CORRECTED_EVIDENCE) is None


def test_a_corrected_income_is_never_more_decisive_than_the_same_number_typed():
    """Over the old-age pension's family cap of 100,000: typed as family income
    it fails; corrected, its basis is unknown, so it can't fail."""
    typed = understood(age=70, annual_income_inr=150000, bpl_household=True,
                       evidence={"annual_income_inr": "Our family income is 1.5 lakh"})
    assert condition(matched("fx-old-age-pension", typed), "income")["result"] == "fail"

    corrected, _ = apply(understood(age=70, bpl_household=True), {"annual_income_inr": 150000})
    r = matched("fx-old-age-pension", corrected)
    assert condition(r, "income")["result"] == "unknown"
    assert r["status"] == "needs_checking"


def test_corrected_land_is_never_more_decisive_than_the_same_number_typed():
    """Over the farmer scheme's 5-acre limit: typed as owned it fails;
    corrected, ownership is unknown, so it can't fail."""
    base = dict(occupation="farmer", state="Andhra Pradesh", age=40)
    typed = understood(**base, land_acres=8, evidence={"land_acres": "I own 8 acres"})
    assert condition(matched("fx-farmer-support", typed), "land")["result"] == "fail"
    corrected, _ = apply(understood(**base), {"land_acres": 8})
    assert condition(matched("fx-farmer-support", corrected), "land")["result"] == "unknown"


def test_a_correction_after_the_unit_guard_restores_the_field():
    u = understood(occupation="farmer", land_acres=2, evidence={"land_acres": "I own 2 hectares"})
    guarded, drops = unit_guard.apply(u)
    assert drops and guarded["profile"]["land_acres"] is None
    out, done = apply(guarded, {"land_acres": 4.9})
    assert (out["profile"]["land_acres"], out["confidence"]["land_acres"], done) == (4.9, "high", {"land_acres": "set"})


def test_removing_the_stage_while_a_class_is_given_is_refused():
    """The matcher reads the stage from the class, so this removal could make
    a stage check pass where it was unknown: more decisive, not less."""
    u = understood(education_class=10, education_stage="undergraduate")
    with pytest.raises(CorrectionConflict, match="education_stage can't be removed"):
        apply(u, {"education_stage": None})
    out, _ = apply(u, {"education_stage": None, "education_class": None})        # both: fine
    assert out["profile"]["education_stage"] is None
    apply(understood(education_stage="undergraduate"), {"education_stage": None})  # no class: fine


# ---------------------------------------------------------------------------
# retrieval_line()
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fields, fixes, line", [
    ({"state": "Bihar", "occupation": "farmer"}, {}, ""),
    ({"state": "Bihar", "occupation": "farmer"}, {"state": "Telangana"}, "State: Telangana. Occupation: farmer."),
    ({"state": None, "occupation": "farmer"}, {"occupation": "weaver"}, "Occupation: weaver."),
    ({"state": "Bihar", "occupation": "farmer"}, {"state": None}, "Occupation: farmer."),
    ({"state": "Bihar", "occupation": "farmer"}, {"state": None, "occupation": None}, ""),
    ({"state": "Bihar", "occupation": "farmer"}, {"state": "bihar"}, ""),                    # confirmed: unchanged
    ({"state": "Bihar", "occupation": "farmer"}, {"age": 45}, ""),                          # not a retrieval field
])
def test_the_retrieval_line(fields, fixes, line):
    out, done = apply(understood(**fields), corrections.validate(fixes))
    assert retrieval_line(done, out["profile"]) == line


# ---------------------------------------------------------------------------
# Property: a removal only makes a result less decisive
# ---------------------------------------------------------------------------

@pytest.fixture
def schemes(corpus):
    corpus.add_scheme("fx-mixed", level="state", state="Kerala", constraints={
        "residence": "rural", "marital_status": "widowed", "category": ["SC", "Minority"],
        "education": {"stage": "post-matric"}, "income": {"max_annual_inr": 200000, "basis": "individual"},
        "land": {"min_acres": 1.0, "max_acres": 10.0}, "gender": "female"})
    corpus.add_scheme("fx-classes", constraints={"education": {"min_class": 9, "max_class": 12, "stage": "school"},
                                                 "category": ["PwD"]})
    return ["fx-farmer-support", "fx-old-age-pension", "fx-disability-pension", "fx-bocw-education",
            "fx-girl-scholarship", "fx-mixed", "fx-classes"]


VALUES = {
    "occupation": ["farmer", "construction worker", "tailor"], "state": ["Andhra Pradesh", "Kerala", "Telangana"],
    "age": [8, 30, 65, 85], "gender": ["female", "male"], "annual_income_inr": [50000, 150000, 400000],
    "land_acres": [0.5, 3, 8, 12], "caste_category": ["SC", "General"], "education_class": [5, 10, 12],
    "education_stage": ["school", "higher_secondary", "undergraduate"], "residence": ["rural", "urban"],
    "marital_status": ["widowed", "married"], "disability_percent": [20, 50, 90], "is_minority": [True, False],
    "bpl_household": [True, False], "registered_construction_worker": [True, False],
}
EVIDENCE = {"annual_income_inr": ["our family income is {}", "I earn {}", "income is {}"],
            "land_acres": ["I own {} acres", "{} acres on lease", "{} acres"]}


def random_understanding(rng):
    fields = {k: rng.choice(v) for k, v in VALUES.items() if rng.random() < 0.6}
    u = understood(**fields)
    for k in fields:
        u["confidence"][k] = rng.choice(["high", "high", "medium", "low"])
        if k in EVIDENCE:
            u["evidence"][k] = rng.choice(EVIDENCE[k]).format(fields[k])
    return u


def test_a_removal_never_makes_a_result_more_decisive(schemes):
    rng = random.Random(20261128)
    moved, refused = {}, 0
    for _ in range(1500):
        u = random_understanding(rng)
        present = [k for k in EDITABLE if u["profile"].get(k) is not None]
        removals = {k: None for k in rng.sample(present, rng.randint(1, len(present)))} if present else {"age": None}
        try:
            removed, _ = apply(u, removals)
        except CorrectionConflict:
            refused += 1             # the one removal that could add decisiveness is refused
            assert "education_stage" in removals and u["profile"]["education_class"] is not None
            continue

        before = [matched(slug, u) for slug in schemes]
        after = [matched(slug, removed) for slug in schemes]
        for b, a in zip(before, after):
            assert a["status"] in (b["status"], "needs_checking"), (b["slug"], b["status"], a["status"], removals)
            for cb, ca in zip(b["conditions"], a["conditions"]):
                assert ca["result"] in (cb["result"], "unknown"), (b["slug"], cb["field"], removals)
            if a["status"] != b["status"]:
                moved[(b["status"], a["status"])] = moved.get((b["status"], a["status"]), 0) + 1

        # And through post-processing, as /match returns it.
        final_before = {e["match"]["slug"]: e["status"]
                        for e in finalize(collect(before, {"schemes": []}, "en"), u["profile"],
                                          confidence=u["confidence"])}
        for e in finalize(collect(after, {"schemes": []}, "en"), removed["profile"], confidence=removed["confidence"]):
            assert e["status"] in (final_before[e["match"]["slug"]], "needs_checking")

    assert moved.get(("eligible", "needs_checking"), 0) > 0
    assert moved.get(("not_eligible", "needs_checking"), 0) > 0
    assert set(moved) <= {("eligible", "needs_checking"), ("not_eligible", "needs_checking")}
    assert refused > 0, "the generator should reach the refused stage removal"
