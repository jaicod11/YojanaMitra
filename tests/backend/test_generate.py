"""generate: _check_scheme (per-scheme answer validation), claims_eligibility,
and explain() driven by the fake provider."""
import copy

import pytest

from app import generate, matcher, understand
from app.generate import _check_scheme, _contexts, claims_eligibility, denies_eligibility, explain, person_facts

AGE_CHUNK = "fx-farmer-support::eligibility::001"
AGE_CLAUSE = "The applicant must be between 18 and 60 years of age."
BANK_ACCOUNT = "The farmer should have a bank account in their name."


@pytest.fixture
def farmer(make_profile):
    """An eligible Andhra Pradesh farmer, matched against fx-farmer-support
    (eligible) and fx-old-age-pension (not_eligible on age)."""
    profile = make_profile(occupation="farmer", state="Andhra Pradesh", age=40, land_acres=2)
    other_facts = [{"original": "I have never taken a loan", "en": "I have never taken a loan"}]
    confidence = {k: "high" for k in ("occupation", "state", "age", "land_acres")}
    matched = matcher.match(profile, other_facts, ["fx-farmer-support", "fx-old-age-pension"], confidence,
                            {"land_acres": "I own 2 acres"})
    assert [m["status"] for m in matched] == ["eligible", "not_eligible"]
    return profile, other_facts, matched


@pytest.fixture
def context(farmer):
    profile, other_facts, matched = farmer
    facts = person_facts(profile, other_facts)
    [x] = _contexts([matched[0]], facts)
    return x, facts, profile


def valid_entry():
    return {"id": "S1", "relevant_unverified": [], "status": "eligible",
            "reason": "Your age, land and state meet this scheme's rules.",
            "citations": [{"chunk_id": AGE_CHUNK, "quote": AGE_CLAUSE}]}


def run_check(entry, context, language="en"):
    x, facts, profile = context
    stats = {"total": 0, "valid": 0}
    cleaned, errors = _check_scheme(entry, x, facts, profile, language, stats)
    return cleaned, errors, stats


# ---------------------------------------------------------------------------
# _check_scheme
# ---------------------------------------------------------------------------

def test_the_context_numbers_facts_and_conditions(context):
    x, facts, _ = context
    assert [(fid, field) for fid, field, _ in facts] == [
        ("F1", "occupation"), ("F2", "state"), ("F3", "age"), ("F4", "land_acres"), ("F5", "other_facts")]
    assert x["checked"] == ["F1", "F2", "F3", "F4"]           # every typed fact passed a check
    assert dict(x["rids"])["R1"] == BANK_ACCOUNT


def test_a_valid_answer_is_accepted(context):
    cleaned, errors, stats = run_check(valid_entry(), context)
    assert errors == []
    assert cleaned == {"status": "eligible", "reason": "Your age, land and state meet this scheme's rules.",
                       "citations": [{"chunk_id": AGE_CHUNK, "quote": AGE_CLAUSE}], "relevant_unverified": []}
    assert stats == {"total": 1, "valid": 1}


def test_a_relevance_flag_moves_eligible_to_needs_checking_only(context):
    entry = {**valid_entry(), "relevant_unverified": [{"condition": "R1", "fact": "F5"}],
             "status": "needs_checking", "reason": "Your age and land meet the rules; the bank account must be checked."}
    cleaned, errors, _ = run_check(entry, context)
    assert errors == []
    assert cleaned["status"] == "needs_checking"
    assert cleaned["relevant_unverified"] == [{"condition": BANK_ACCOUNT, "fact": "I have never taken a loan",
                                               "fact_field": "other_facts"}]

    _, errors, _ = run_check({**entry, "status": "eligible"}, context)
    assert any("relevant_unverified is not empty" in e for e in errors)


def mutated(**changes):
    entry = copy.deepcopy(valid_entry())
    entry.update(changes)
    return entry


@pytest.mark.parametrize("entry, problem", [
    (None, "missing from the answer"),
    ({k: v for k, v in valid_entry().items() if k != "relevant_unverified"}, "keys must be exactly"),
    (mutated(status="needs_checking"), "status must be 'eligible'"),
    (mutated(citations=[]), "citations must be a list of 1 to 3"),
    (mutated(citations=[{"chunk_id": AGE_CHUNK, "quote": AGE_CLAUSE}] * 4), "citations must be a list of 1 to 3"),
    (mutated(citations=[{"chunk_id": AGE_CHUNK, "quote": "Applicants must be aged 18 to 60."}]),
     "is not copied exactly"),
    (mutated(citations=[{"chunk_id": "fx-old-age-pension::eligibility::000",
                         "quote": "The applicant must be 60 years of age or above."}]), "is not a chunk of this scheme"),
    (mutated(citations=[{"chunk_id": AGE_CHUNK, "quote": "applicant"}]), "too short"),
    (mutated(relevant_unverified=[{"condition": "R1", "fact": "F3"}]), "already checked and passed"),
    (mutated(relevant_unverified=[{"condition": "R9", "fact": "F5"}]), "not one of this scheme's unchecked"),
    (mutated(relevant_unverified=[{"condition": "R1", "fact": "F9"}]), "not one of the person's facts"),
    (mutated(reason="You are not eligible for this scheme."), "but the reason says"),
    (mutated(reason="Your age meets the rule, and the benefit is 9,999 rupees."), "numbers that are in neither"),
    (mutated(reason="Your daughter can also apply."), "speaks of your daughter"),
    (mutated(reason="This scheme also covers Kerala."), "names Kerala"),
    (mutated(reason="Your age fits. Your land fits. Your state fits."), "one or two sentences"),
    (mutated(reason="आपकी आयु योजना के नियम पूरे करती है।"), "must be in English"),
    (mutated(reason=""), "non-empty string"),
])
def test_an_answer_that_breaks_a_rule_is_rejected(context, entry, problem):
    cleaned, errors, _ = run_check(entry, context)
    assert cleaned is None
    assert any(problem in e for e in errors), errors


def test_numbers_from_the_scheme_text_or_the_facts_are_allowed(context):
    entry = mutated(reason="You are 40 and own 2 acres; the scheme pays Rs. 12,000 per year.")
    assert run_check(entry, context)[1] == []


def test_a_needs_checking_reason_may_not_claim_eligibility(farmer, make_profile):
    profile, other_facts, _ = farmer
    matched = matcher.match({**profile, "land_acres": None}, other_facts, ["fx-farmer-support"],
                            {k: "high" for k in ("occupation", "state", "age")})
    assert matched[0]["status"] == "needs_checking"
    facts = person_facts({**profile, "land_acres": None}, other_facts)
    [x] = _contexts(matched, facts)
    entry = {**valid_entry(), "status": "needs_checking", "reason": "You are eligible for this scheme."}
    cleaned, errors = _check_scheme(entry, x, facts, profile, "en", {"total": 0, "valid": 0})
    assert cleaned is None
    assert any("must not say they qualify" in e for e in errors)


def test_a_reason_must_be_in_the_persons_language(context):
    _, errors, _ = run_check(valid_entry(), context, language="hi")
    assert "S1: reason must be in Hindi" in errors


def test_validate_reports_structural_problems(context):
    x, facts, profile = context
    cleaned, errors, structural, _ = generate.validate({"schemes": [valid_entry(), {**valid_entry(), "id": "S7"}],
                                                        "extra": 1}, [x], facts, profile, "en")
    assert structural == ["unknown top-level keys: ['extra']", "unknown scheme ids: ['S7']"]
    assert cleaned["S1"] is not None
    assert generate.validate([], [x], facts, profile, "en")[2] == ['the answer must be a JSON object {"schemes": [...]}']


# ---------------------------------------------------------------------------
# claims_eligibility and denies_eligibility
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, language, claims", [
    ("You are eligible for this scheme.", "en", True),
    ("You're eligible.", "en", True),
    ("You are fully eligible.", "en", True),
    ("You qualify for this pension.", "en", True),
    ("You will get Rs 1,000 a month.", "en", True),
    ("You may be eligible.", "en", False),
    ("You are not eligible.", "en", False),
    ("If your income is below the limit, you are eligible.", "en", False),
    ("To confirm you qualify, show your land records.", "en", False),
    ("You are eligible once your registration is confirmed.", "en", False),
    ("You are eligible.", "ta", True),                         # no Tamil patterns: English ones apply
    ("आप इस योजना के लिए पात्र हैं।", "hi", True),
    ("आप पात्र हो सकते हैं।", "hi", False),
    ("आप पात्र नहीं हैं।", "hi", False),
    ("మీరు ఈ పథకానికి అర్హులు.", "te", True),
    ("మీకు అర్హత ఉంది.", "te", True),                        # the claim validation caught on gold_036
    ("మీరు అర్హులు కావచ్చు.", "te", False),
    ("మీరు అర్హులు కారు.", "te", False),
])
def test_claims_eligibility(text, language, claims):
    assert bool(claims_eligibility(text, language)) is claims


@pytest.mark.parametrize("text, language, denies", [
    ("You are not eligible for this scheme.", "en", True),
    ("You don't qualify.", "en", True),
    ("You are ineligible.", "en", True),
    ("You are eligible.", "en", False),
    ("आप पात्र नहीं हैं।", "hi", True),
    ("మీరు అర్హులు కారు.", "te", True),
])
def test_denies_eligibility(text, language, denies):
    assert bool(denies_eligibility(text, language)) is denies


# ---------------------------------------------------------------------------
# explain() with a fake provider
# ---------------------------------------------------------------------------

def test_explain_uses_a_valid_answer_and_writes_not_eligible_in_code(fake_llm, farmer):
    profile, other_facts, matched = farmer
    fake_llm.answer({"schemes": [valid_entry()]})
    out = explain(profile, other_facts, matched, "en")
    farmer_entry, pension_entry = out["schemes"]
    assert (farmer_entry["source"], farmer_entry["status"], farmer_entry["reason"]) == (
        "llm", "eligible", "Your age, land and state meet this scheme's rules.")
    assert (pension_entry["source"], pension_entry["reason"]) == ("code", "This scheme's minimum age is 60; you said 40.")
    assert pension_entry["citations"] == [{"chunk_id": "fx-old-age-pension::eligibility::000",
                                           "quote": "The applicant must be 60 years of age or above."}]
    assert len(fake_llm.prompts) == 1          # one call explains every covered scheme


def test_explain_falls_back_to_the_template_after_two_bad_answers(fake_llm, farmer):
    profile, other_facts, matched = farmer
    bad = {"schemes": [{**valid_entry(), "reason": "You are eligible and will get Rs 99,999."}]}
    fake_llm.answer(bad, bad)
    entry = explain(profile, other_facts, matched, "en")["schemes"][0]
    assert (entry["source"], entry["fallback_reason"]) == ("fallback", "no valid answer after the retry")
    assert entry["reason"].startswith("Every condition we could check is met: age (40), land (2), "
                                      "state (Andhra Pradesh) and occupation (farmer).")
    assert entry["citations"][0]["chunk_id"] == "fx-farmer-support::eligibility::000"


def test_explain_without_a_provider_uses_templates_and_caches_nothing(fake_llm, farmer, corpus):
    profile, other_facts, matched = farmer
    fake_llm.answer(understand.UnderstandError("no provider answered: gemini: exhausted"))
    entry = explain(profile, other_facts, matched, "en")["schemes"][0]
    assert entry["source"] == "fallback"
    assert entry["fallback_reason"].startswith("no provider answered")
    assert not (corpus.cache_dir / "generate.jsonl").exists()


def test_explain_caches_an_answer(fake_llm, farmer, corpus):
    profile, other_facts, matched = farmer
    fake_llm.answer({"schemes": [valid_entry()]})
    first = explain(profile, other_facts, matched, "en")
    again = explain(profile, other_facts, matched, "en")
    assert (first["_meta"]["cached"], again["_meta"]["cached"]) == (False, True)
    assert len(fake_llm.prompts) == 1
    assert (corpus.cache_dir / "generate.jsonl").exists()


def test_explain_makes_no_call_when_everything_is_ruled_out(fake_llm, make_profile):
    matched = matcher.match(make_profile(age=95), [], ["fx-disability-pension"], {"age": "high"})
    out = explain(make_profile(age=95), [], matched, "hi")
    assert out["_meta"] is None and fake_llm.prompts == []
    assert out["schemes"][0]["reason"] == "इस योजना की आयु सीमा 18-79 वर्ष है; आपने अपनी आयु 95 वर्ष बताई है।"
