"""postprocess: caveats_for, stricter_bound, collect and finalize.

The last test is property-style: over thousands of generated inputs, finalize
never moves a status upward and never produces not_eligible.
"""
import random

import pytest

from app import postprocess
from app.matcher import RULES, _Context, evaluate_scheme
from app.postprocess import (STATUS_ORDER, caveats_for, collect, finalize, is_grounded, is_requirement, satisfies,
                             stricter_bound)


def cond(field, result="pass", constraint=None, span=None, value=None, decisive=True, gate=False):
    """One matcher condition, shaped as matcher._condition builds it."""
    return {"field": field, "result": result, "decisive": decisive, "constraint": constraint, "profile_value": value,
            "confidence": "high", "source_span": span, "note": None, "ask_field": None, "ask_kind": None,
            "gate": gate}


def result(conditions, unverified, slug="fx-scheme", rank=1):
    return {"slug": slug, "scheme_name": slug, "rank": rank, "conditions": conditions,
            "unverified_conditions": list(unverified)}


def evaluate(slug, profile, confidence):
    return evaluate_scheme(slug, _Context(profile, [], confidence, {}, frozenset(RULES)))


def high(*keys):
    return {k: "high" for k in keys}


# ---------------------------------------------------------------------------
# stricter_bound
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("residual, key, bound", [
    ("Applicants must be between 18 and 59 years of age.", "age", (18, True, 59, True)),
    ("Age should be 18 to 40 years.", "age", (18, True, 40, True)),
    ("Age above 65 years and below 80 years.", "age", (65, False, 80, False)),
    ("The applicant must have a disability of more than 80%.", "disability_percent", (80, False, None, False)),
    ("Disability of at least 40% is required.", "disability_percent", (40, True, None, False)),
    ("Disability of 80% or more.", "disability_percent", (80, True, None, False)),
    ("Income below Rs 300000 per year.", "annual_income_inr", (None, False, 300000, False)),
    ("The applicant must own up to 2.5 acres.", "land_acres", (None, False, 2.5, True)),
    # A number outside the field's plausible range (a year, for age) is ignored.
    ("Scheme started in 2020 for persons above 18 years.", "age", (18, False, None, False)),
])
def test_stricter_bound_reads_these_bounds(residual, key, bound):
    assert stricter_bound(residual, key) == bound


@pytest.mark.parametrize("residual, key", [
    ("Applicants aged 60.", "age"),                       # a number, but no bound word
    ("Pension is paid every month.", "age"),              # no number
])
def test_stricter_bound_is_none_without_a_readable_bound(residual, key):
    assert stricter_bound(residual, key) is None


@pytest.mark.xfail(strict=True, reason=(
    "postprocess.stricter_bound reads a number with at most one separator group, so Indian digit grouping "
    "'1,20,000' is read as 120, discarded as implausible, and no bound is found. postprocess.py is frozen; "
    "an eligible scheme with such a residual is downgraded by rule (c) instead of settled by rule (b)."))
def test_stricter_bound_reads_indian_digit_grouping():
    assert stricter_bound("Family income should be less than ₹1,20,000 per annum.", "annual_income_inr") == \
        (None, False, 120000, False)


@pytest.mark.xfail(strict=True, reason=(
    "postprocess._UPPER knows 'not exceeding' but not 'must not exceed', a common phrasing, so no bound is "
    "found and rule (c) downgrades. postprocess.py is frozen."))
def test_stricter_bound_reads_must_not_exceed():
    assert stricter_bound("The annual income must not exceed Rs. 250000.", "annual_income_inr") == \
        (None, False, 250000, True)


@pytest.mark.xfail(strict=True, reason=(
    "Known weakness, CHANGES_SINCE_FREEZE.md #5: 'N years or above' has a word between the number and "
    "'or above', which _LOWER does not allow. postprocess.py is frozen."))
def test_stricter_bound_reads_years_or_above():
    assert stricter_bound("The age of the male applicant should be 60 years or above.", "age") == \
        (60, True, None, False)


@pytest.mark.parametrize("value, bound, expected", [
    (80, (80, True, None, False), True),
    (80, (80, False, None, False), False),
    (59, (18, True, 59, True), True),
    (60, (18, True, 59, True), False),
    (79.9, (None, False, 80, False), True),
])
def test_satisfies_respects_inclusive_and_exclusive_bounds(value, bound, expected):
    assert satisfies(value, bound) is expected


# ---------------------------------------------------------------------------
# is_requirement and caveats_for
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("residual, expected", [
    ("The farmer should have a bank account in their name.", True),
    ("Pension is credited to the applicant's bank account every month.", False),   # no marker word
    ("Dwarfs are also eligible for this scheme.", False),                          # grants, doesn't restrict
    ("Students must have passed class 10; however, students promoted are also eligible.", True),
])
def test_is_requirement(residual, expected):
    assert is_requirement(residual) is expected


def test_caveats_show_unchecked_requirements_only(make_profile):
    r = evaluate("fx-old-age-pension", make_profile(age=70), high("age"))
    shown, trigger = caveats_for(r, make_profile(age=70), high("age"))
    assert shown == [] and trigger is None      # its one residual states no requirement


def test_a_condition_mentioning_a_passed_field_is_still_a_caveat(make_profile):
    """Rule (a) is exact-clause only: mentioning "farmer" doesn't make the bank-account rule checked."""
    profile = make_profile(occupation="farmer", state="Andhra Pradesh", age=40, land_acres=2)
    confidence = high("occupation", "state", "age", "land_acres")
    r = evaluate_scheme("fx-farmer-support",
                        _Context(profile, [], confidence, {"land_acres": "I own 2 acres"}, frozenset(RULES)))
    shown, trigger = caveats_for(r, profile, confidence)
    # The 18-59 clause is a stricter age bound, settled by age 40 (rule b), so it isn't shown.
    assert shown == ["The farmer should have a bank account in their name."]
    assert trigger is None


def test_the_exact_source_clause_of_a_passed_check_is_a_restatement():
    clause = "The applicant must be between 18 and 60 years of age."
    r = result([cond("age", constraint={"min": 18, "max": 60}, span="Resident of Goa | " + clause, value=30)],
               [clause.upper().rstrip("."), "The applicant must be a resident of India."])
    shown, trigger = caveats_for(r, {"age": 30}, high("age"))
    assert shown == ["The applicant must be a resident of India."]
    assert trigger is None


def test_stricter_bound_settled_by_a_confident_answer_is_hidden_rule_b(make_profile):
    profile = make_profile(age=50, disability_percent=90)
    r = evaluate("fx-disability-pension", profile, high("age", "disability_percent"))
    assert caveats_for(r, profile, high("age", "disability_percent")) == ([], None)


def test_stricter_bound_the_answer_violates_triggers_rule_d(make_profile):
    profile = make_profile(age=50, disability_percent=45)
    r = evaluate("fx-disability-pension", profile, high("age", "disability_percent"))
    shown, trigger = caveats_for(r, profile, high("age", "disability_percent"))
    residual = "The applicant must have a disability of more than 80%."
    assert shown == [residual]
    assert trigger == {"residual": residual, "field": "category", "key": "disability_percent", "value": 45}


def test_stricter_bound_with_no_answer_triggers_rule_c(corpus, make_profile):
    residual = "The applicant must have a disability of more than 80%."
    corpus.add_scheme("fx-sc-or-pwd", constraints={"category": ["SC", "PwD"], "residual_conditions": [residual]})
    profile = make_profile(caste_category="SC")         # category passes through SC; disability never stated
    r = evaluate("fx-sc-or-pwd", profile, high("caste_category"))
    shown, trigger = caveats_for(r, profile, high("caste_category"))
    assert shown == [residual]
    assert trigger["value"] is None


def test_an_unreadable_stricter_bound_triggers_even_when_the_value_is_known():
    residual = "The age of the applicant should be 60 years or above."
    r = result([cond("age", constraint={"min": 18, "max": 70}, value=65)], [residual])
    shown, trigger = caveats_for(r, {"age": 65}, high("age"))
    assert shown == [residual]
    assert trigger["value"] == 65


def test_only_the_first_stricter_bound_is_the_trigger():
    first, second = "Age must be between 21 and 50 years.", "Age must be between 25 and 45 years."
    r = result([cond("age", constraint={"min": 18, "max": 60}, value=19)], [first, second])
    shown, trigger = caveats_for(r, {"age": 19}, high("age"))
    assert shown == [first, second]
    assert trigger["residual"] == first


def test_is_grounded_needs_an_exact_substring():
    sources = ["The applicant must be  a farmer.\nThe applicant must be a resident of Goa."]
    assert is_grounded("The applicant must be a farmer.", sources)       # whitespace is collapsed
    assert not is_grounded("The applicant must be a cultivator.", sources)
    assert not is_grounded("", sources)


# ---------------------------------------------------------------------------
# collect and finalize
# ---------------------------------------------------------------------------

def item(match_result, status=None, reason="Generated reason.", eligibility_text=None):
    return {"match": match_result, "explanation": None, "status": status or match_result["status"],
            "reason": reason, "citations": [], "eligibility_text": eligibility_text}


def test_collect_uses_explanations_and_templates_the_rest(make_profile):
    profile = make_profile(age=50, disability_percent=90)
    matched = [{**evaluate("fx-disability-pension", profile, high("age", "disability_percent")), "rank": 1},
               {**evaluate("fx-old-age-pension", profile, high("age")), "rank": 2}]
    explained = {"schemes": [{"slug": "fx-disability-pension", "status": "needs_checking",
                              "reason": "From the model.", "citations": [{"chunk_id": "x", "quote": "y"}]}]}
    items = collect(matched, explained, "en", lambda slug: f"text of {slug}")
    assert [(i["status"], i["reason"]) for i in items][0] == ("needs_checking", "From the model.")
    assert items[1]["explanation"] is None
    assert items[1]["status"] == matched[1]["status"]
    assert items[1]["reason"].startswith(("Needs checking:", "Every condition we could check is met:"))
    assert items[1]["eligibility_text"] == "text of fx-old-age-pension"


def test_finalize_downgrades_an_eligible_scheme_on_an_unsettled_stricter_bound(corpus, make_profile):
    profile = make_profile(age=50, disability_percent=45)
    m = {**evaluate("fx-disability-pension", profile, high("age", "disability_percent")), "rank": 1}
    assert m["status"] == "eligible"
    text = corpus.scheme("fx-disability-pension")["eligibility_text"]
    [out] = finalize([item(m, eligibility_text=text)], profile, confidence=high("age", "disability_percent"))
    assert out["status"] == "needs_checking"
    assert out["reason"] == ("You said your disability is 45%; this scheme's own text says: The applicant must have "
                             "a disability of more than 80%. Checked: age (50).")
    assert out["caveats"] == ["The applicant must have a disability of more than 80%."]


def test_finalize_appends_the_count_and_never_touches_not_eligible(make_profile):
    profile = make_profile(occupation="farmer", state="Andhra Pradesh", age=40, land_acres=2)
    confidence = high("occupation", "state", "age", "land_acres")
    eligible = evaluate_scheme("fx-farmer-support",
                               _Context(profile, [], confidence, {"land_acres": "I own 2 acres"}, frozenset(RULES)))
    ruled_out = evaluate("fx-disability-pension", make_profile(age=95), high("age"))
    out = finalize([item({**ruled_out, "rank": 1}, reason="Code reason."), item({**eligible, "rank": 2})],
                   profile, confidence=confidence)
    assert [o["status"] for o in out] == ["eligible", "not_eligible"]
    assert out[0]["reason"] == "Generated reason. 1 condition of this scheme still to confirm."
    assert (out[1]["reason"], out[1]["caveats"]) == ("Code reason.", [])


def test_finalize_orders_by_status_then_personal_pass_then_rank():
    state_only = result([cond("state", constraint="central scheme")], [], slug="state-only", rank=1)
    personal = result([cond("age", constraint={"min": 18, "max": 60}, value=30)], [], slug="personal", rank=3)
    gate_only = result([cond("registered_construction_worker", constraint=True, value=True, gate=True)], [],
                       slug="gate-only", rank=2)
    ruled_out = result([cond("age", "fail")], [], slug="ruled-out", rank=0)
    items = [item({**ruled_out, "status": "not_eligible"}), item({**state_only, "status": "needs_checking"}),
             item({**gate_only, "status": "needs_checking"}), item({**personal, "status": "needs_checking"})]
    out = finalize(items, {})
    assert [o["match"]["slug"] for o in out] == ["personal", "state-only", "gate-only", "ruled-out"]


# ---------------------------------------------------------------------------
# Property: finalize is downgrade-only
# ---------------------------------------------------------------------------

RESIDUAL_TEMPLATES = [
    "Applicants must be between {a} and {b} years of age.",
    "The applicant must have a disability of more than {p}%.",
    "Disability of at least {p}% is required.",
    "Annual family income must be below Rs {n}.",
    "The annual income must not exceed Rs. {n}.",
    "The farmer must own up to {x} acres.",
    "The age of the applicant should be {a} years or above.",
    "The applicant should be a resident of India.",
    "The farmer should have a bank account in their name.",
    "Dwarfs are also eligible for this scheme.",
    "Pension is paid every month.",
    "Note 1: The applicant must not be a government employee.",
    "Only SC and ST students may apply.",
]
STATES = ("Goa", "Kerala", "Telangana")


def random_case(rng):
    def residual():
        return rng.choice(RESIDUAL_TEMPLATES).format(a=rng.randint(10, 70), b=rng.randint(40, 90),
                                                     p=rng.choice([40, 60, 80]), n=rng.randint(1, 9) * 50000,
                                                     x=rng.choice([1, 2.5, 5]))

    def condition():
        field = rng.choice(["age", "income", "land", "category", "state", "occupation", "gender",
                            "registered_construction_worker"])
        constraint, value = {
            "age": ({"min": rng.choice([None, 18]), "max": rng.choice([None, 60])}, rng.randint(1, 99)),
            "income": ({"max_annual_inr": 100000, "basis": "family"}, rng.randint(0, 400000)),
            "land": ({"min_acres": None, "max_acres": 5.0}, rng.choice([1, 2.5, 8])),
            "category": (rng.choice([["PwD"], ["SC", "PwD"], ["SC"]]), None),
            "state": (rng.choice(["central scheme", *STATES]), rng.choice(STATES)),
            "occupation": (["farmer"], "farmer"),
            "gender": ("female", "female"),
            "registered_construction_worker": (True, True),
        }[field]
        return cond(field, rng.choice(["pass", "pass", "unknown", "fail"]), constraint,
                    span=rng.choice([None, residual(), "Some clause."]), value=value,
                    decisive=rng.random() > 0.1, gate=field == "registered_construction_worker")

    items = []
    for rank in rng.sample(range(1, 50), rng.randint(1, 10)):
        unverified = [residual() for _ in range(rng.randint(0, 5))]
        status = rng.choice(list(STATUS_ORDER))
        m = {**result([condition() for _ in range(rng.randint(0, 6))], unverified, slug=f"s{rank}", rank=rank),
             "status": rng.choice(list(STATUS_ORDER))}
        text = " ".join(rng.sample(unverified, len(unverified) // 2)) if rng.random() < 0.7 else None
        items.append(item(m, status=status, eligibility_text=text))
    profile = {key: (rng.choice([None, number]) if rng.random() < 0.8 else None)
               for key, number in (("age", rng.randint(1, 99)), ("annual_income_inr", rng.randint(0, 500000)),
                                   ("land_acres", rng.choice([0.5, 2, 8])), ("disability_percent", rng.randint(0, 100)))}
    confidence = {key: rng.choice(["high", "medium", "low"]) for key, v in profile.items() if v is not None}
    return items, profile, confidence, rng.choice(["en", "hi", "te", "ta"])


def test_finalize_never_upgrades_and_never_produces_not_eligible():
    rng = random.Random(20261128)
    downgrades = 0
    for _ in range(3000):
        items, profile, confidence, language = random_case(rng)
        before = {i["match"]["slug"]: i["status"] for i in items}
        out = finalize(items, profile, confidence=confidence, language=language)

        assert sorted(o["match"]["slug"] for o in out) == sorted(before)
        for o in out:
            was, now = before[o["match"]["slug"]], o["status"]
            assert STATUS_ORDER[now] >= STATUS_ORDER[was], (was, now)                # never upward
            assert (now == "not_eligible") == (was == "not_eligible"), (was, now)    # never creates not_eligible
            assert now == was or (was, now) == ("eligible", "needs_checking")
            assert set(o["caveats"]) <= set(o["match"]["unverified_conditions"])
            if now == "not_eligible":
                assert o["caveats"] == []
            downgrades += (was, now) == ("eligible", "needs_checking")
        assert [STATUS_ORDER[o["status"]] for o in out] == sorted(STATUS_ORDER[o["status"]] for o in out)
    assert downgrades > 100, "the generator should exercise the downgrade path"


def test_finalize_returns_copies_and_leaves_its_input_alone(make_profile):
    profile = make_profile(age=50, disability_percent=45)
    m = {**evaluate("fx-disability-pension", profile, high("age", "disability_percent")), "rank": 1}
    original = item(m)
    snapshot = repr(original)
    finalize([original], profile, confidence=high("age", "disability_percent"))
    assert repr(original) == snapshot
    assert postprocess.STATUS_ORDER == {"eligible": 0, "needs_checking": 1, "not_eligible": 2}
