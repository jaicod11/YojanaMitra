"""understand.validate on hand-written model answers, and understand() itself
driven by the fake provider (tests/conftest.py: fake_llm)."""
import json

import pytest

from app import understand, unit_guard
from app.understand import PROFILE_KEYS, UnderstandError, validate


def answer(profile=None, confidence=None, evidence=None, question=None, query=None):
    """A model answer in understand-v4.1's shape: every typed field null unless given."""
    obj = {"profile": {**dict.fromkeys(PROFILE_KEYS), "other_facts": [], **(profile or {})},
           "confidence": confidence or {}, "evidence": evidence or {}, "clarifying_question": question}
    if query is not None:
        obj["search_query_en"] = query
    return obj


def check(obj, text, language="en"):
    result, errors, field_errors, question_errors = validate(obj, text, language)
    return result, errors, field_errors, question_errors


# ---------------------------------------------------------------------------
# Shape and evidence
# ---------------------------------------------------------------------------

def test_a_well_formed_english_answer_is_accepted():
    text = "I am a tailor from Patna, Bihar."
    obj = answer({"occupation": "Tailor", "state": "bihar"}, {"occupation": "high", "state": "high"},
                 {"occupation": "I am a tailor", "state": "Bihar"})
    result, errors, field_errors, question_errors = check(obj, text)
    assert (errors, field_errors, question_errors) == ([], [], [])
    assert (result["profile"]["occupation"], result["profile"]["state"]) == ("tailor", "Bihar")   # normalised
    assert result["search_query_en"] == text          # English: the person's own text, set in code
    assert result["confidence"] == {"occupation": "high", "state": "high"}


def test_an_evidence_span_not_in_the_text_drops_only_that_field():
    text = "I am a tailor from Patna, Bihar."
    obj = answer({"occupation": "tailor", "state": "Bihar"}, {"occupation": "high", "state": "high"},
                 {"occupation": "I work as a tailor", "state": "Bihar"})
    result, errors, field_errors, _ = check(obj, text)
    assert errors == []
    assert len(field_errors) == 1 and field_errors[0].startswith("evidence for occupation must be")
    assert result["profile"]["occupation"] is None
    assert result["profile"]["state"] == "Bihar"


def test_a_field_without_a_confidence_is_dropped():
    obj = answer({"state": "Bihar"}, {}, {"state": "Bihar"})
    result, _, field_errors, _ = check(obj, "I live in Bihar.")
    assert field_errors == ["confidence for state must be one of ['high', 'medium', 'low']"]
    assert result["profile"]["state"] is None


@pytest.mark.parametrize("mutate, message", [
    (lambda o: o.update(extra=1), "unknown top-level keys: ['extra']"),
    (lambda o: o.pop("clarifying_question"), "missing top-level keys: ['clarifying_question']"),
    (lambda o: o["profile"].pop("family"), "profile keys must be exactly"),
    (lambda o: o.update(search_query_en="x"), "unknown top-level keys: ['search_query_en']"),   # not for English
])
def test_a_structural_problem_rejects_the_answer(mutate, message):
    obj = answer()
    mutate(obj)
    _, errors, _, _ = check(obj, "I am a farmer.")
    assert any(e.startswith(message) for e in errors), errors


def test_a_state_outside_the_list_is_dropped():
    obj = answer({"state": "Patna"}, {"state": "high"}, {"state": "Patna"})
    result, _, field_errors, _ = check(obj, "I live in Patna.")
    assert field_errors == ["state 'Patna' is not one of the listed states and union territories"]


# ---------------------------------------------------------------------------
# Numbers follow from their evidence, using only conversions it states
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, key, value, evidence", [
    ("Our family earns about 1.8 lakh a year.", "annual_income_inr", 180000, "earns about 1.8 lakh a year"),
    ("I earn 8,000 a month.", "annual_income_inr", 96000, "earn 8,000 a month"),
    ("I earn 8 thousand a month.", "annual_income_inr", 96000, "earn 8 thousand a month"),
    ("We earn 1,80,000 a year.", "annual_income_inr", 180000, "earn 1,80,000 a year"),
    ("I own 2 hectares of land.", "land_acres", 4.942, "own 2 hectares"),
    ("I own 2.5 acres.", "land_acres", 2.5, "own 2.5 acres"),
])
def test_a_number_derived_with_a_stated_conversion_is_accepted(text, key, value, evidence):
    result, _, field_errors, _ = check(answer({key: value}, {key: "high"}, {key: evidence}), text)
    assert field_errors == []
    assert result["profile"][key] == value


@pytest.mark.parametrize("text, key, value, evidence", [
    ("Our family earns about 1.8 lakh a year.", "annual_income_inr", 1800000, "earns about 1.8 lakh a year"),
    ("I earn 8,000.", "annual_income_inr", 96000, "earn 8,000"),            # no "month": no x12
    ("I own 2 acres.", "land_acres", 4.942, "own 2 acres"),                 # no "hectare": no x2.471
    ("I earn well.", "annual_income_inr", 100000, "earn well"),             # no number at all
])
def test_a_number_that_does_not_follow_from_its_evidence_is_dropped(text, key, value, evidence):
    result, _, field_errors, _ = check(answer({key: value}, {key: "high"}, {key: evidence}), text)
    assert len(field_errors) == 1, field_errors
    assert result["profile"][key] is None


@pytest.mark.parametrize("guard", [
    pytest.param(False, id="guard-off", marks=pytest.mark.xfail(strict=True, reason=(
        "understand._derivable always allows the ratio 1, so the unconverted figure passes validation even when "
        "the evidence states the unit: 8,000 'a month' as an annual income, 2 'lakh' as Rs 2, 2 'hectares' as 2 "
        "acres. understand.py is frozen; app/unit_guard.py drops these, but only when UNIT_GUARD=1."))),
    pytest.param(True, id="guard-on"),
])
@pytest.mark.parametrize("text, key, value, evidence", [
    ("I earn 8,000 a month.", "annual_income_inr", 8000, "earn 8,000 a month"),
    ("Our family earns 2 lakh a year.", "annual_income_inr", 2, "earns 2 lakh a year"),
    ("I own 2 hectares of land.", "land_acres", 2, "own 2 hectares"),
])
def test_a_number_that_skips_the_stated_conversion_is_dropped(guard, text, key, value, evidence):
    result, _, field_errors, _ = check(answer({key: value}, {key: "high"}, {key: evidence}), text)
    assert field_errors == []                      # validate itself (frozen) accepts it
    if guard:
        result, _ = unit_guard.apply(result)       # what main.py does when UNIT_GUARD=1
    assert result["profile"][key] is None


# ---------------------------------------------------------------------------
# Age, gender and marital status must be about the speaker
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, evidence, accepted", [
    ("I am 45 years old and work as a tailor.", "I am 45 years old", True),
    ("My son is 12 years old.", "My son is 12 years old", False),                   # someone else's age
    ("I am a farmer in Telangana, aged 55.", "aged 55", False),                     # no first-person word
    ("I am a farmer in Telangana, aged 55.", "I am a farmer in Telangana, aged 55", True),
])
def test_age_must_be_the_speakers_own(text, evidence, accepted):
    value = int(next(t for t in evidence.split() if t.strip(",.").isdigit()).strip(",."))
    result, _, field_errors, _ = check(answer({"age": value}, {"age": "high"}, {"age": evidence}), text)
    assert (result["profile"]["age"] == value) is accepted
    assert (field_errors == []) is accepted


def test_age_outside_1_to_119_is_dropped():
    _, _, field_errors, _ = check(answer({"age": 150}, {"age": "high"}, {"age": "I am 150"}), "I am 150.")
    assert field_errors == ["age 150 is outside 1-119"]


@pytest.mark.parametrize("text, value, evidence, accepted", [
    ("I am a widow from Bihar.", "female", "I am a widow", True),
    ("I'm a pregnant woman.", "female", "I'm a pregnant woman", True),
    ("My daughter is studying in class 9.", "female", "My daughter", False),
    ("I have a son.", "male", "I have a son", False),          # a child says nothing about the speaker
])
def test_gender_needs_a_self_description(text, value, evidence, accepted):
    result, _, field_errors, _ = check(answer({"gender": value}, {"gender": "high"}, {"gender": evidence}), text)
    assert (result["profile"]["gender"] == value) is accepted
    assert (field_errors == []) is accepted


def test_marital_status_is_normalised_and_must_be_the_speakers():
    text = "I am a widow from Bihar. My mother is also widowed."
    ok = answer({"marital_status": "widow"}, {"marital_status": "high"}, {"marital_status": "I am a widow"})
    assert check(ok, text)[0]["profile"]["marital_status"] == "widowed"
    other = answer({"marital_status": "widowed"}, {"marital_status": "high"},
                   {"marital_status": "My mother is also widowed"})
    assert check(other, text)[0]["profile"]["marital_status"] is None


# ---------------------------------------------------------------------------
# Clarifying question
# ---------------------------------------------------------------------------

def test_a_question_is_kept_only_for_a_nearly_empty_profile():
    text = "I am a farmer, please help me."
    nearly_empty = answer({"occupation": "farmer"}, {"occupation": "high"}, {"occupation": "I am a farmer"},
                          question="Which state do you live in?")
    result, _, _, question_errors = check(nearly_empty, text)
    assert (result["clarifying_question"], question_errors) == ("Which state do you live in?", [])

    text = "I am a farmer in Bihar."
    full = answer({"occupation": "farmer", "state": "Bihar"}, {"occupation": "high", "state": "high"},
                  {"occupation": "I am a farmer", "state": "Bihar"}, question="How old are you?")
    result, errors, field_errors, question_errors = check(full, text)
    assert result["clarifying_question"] is None
    assert question_errors and (errors, field_errors) == ([], [])


# ---------------------------------------------------------------------------
# Translation (non-English input)
# ---------------------------------------------------------------------------

HINDI = "मैं 45 साल का हूँ। मेरे पास 2 एकड़ ज़मीन है।"


@pytest.mark.parametrize("query, problem", [
    ("I am 45 years old. I have 2 acres of land.", None),
    ("I am 45 years old. I have some land.", "drops numbers"),
    ("I am 45 years old. I have 2 acres of land and earn 60,000.", "adds numbers"),
    ("मैं 45 साल का हूँ. I have 2 acres of land.", "entirely in English"),
    ("I am 45 years old. I have 2 acres of land under PM-KISAN.", "names a scheme"),
    ("A 45-year-old person is looking for schemes for 2 acres of land.", "not a summary"),
])
def test_a_translation_must_keep_every_number_and_add_nothing(query, problem):
    _, errors, _, _ = check(answer(query=query), HINDI, "hi")
    if problem is None:
        assert errors == []
    else:
        assert any(problem in e for e in errors), errors


def test_a_translation_must_keep_a_negation():
    text = "मैंने कभी लोन नहीं लिया।"
    assert check(answer(query="I have never taken a loan."), text, "hi")[1] == []
    errors = check(answer(query="I have taken a loan."), text, "hi")[1]
    assert errors == ["the text contains a negation, and search_query_en must keep it"]


def test_self_evidence_for_a_translation_is_checked_in_english():
    text = "మా అమ్మకు 70 ఏళ్లు. నా వయసు 45."        # "My mother is 70. My age is 45."
    query = "My mother is 70 years old. My age is 45."
    good = answer({"age": 45}, {"age": "high"}, {"age": {"original": "నా వయసు 45", "en": "My age is 45"}}, query=query)
    result, errors, field_errors, _ = check(good, text, "te")
    assert (errors, field_errors) == ([], [])
    assert result["evidence_en"] == {"age": "My age is 45"}

    mothers = answer({"age": 70}, {"age": "high"},
                     {"age": {"original": "మా అమ్మకు 70 ఏళ్లు", "en": "My mother is 70 years old"}}, query=query)
    result, _, field_errors, _ = check(mothers, text, "te")
    assert result["profile"]["age"] is None
    assert field_errors[0].startswith("age must be the person's own")


# ---------------------------------------------------------------------------
# understand() with a fake provider
# ---------------------------------------------------------------------------

TEXT = "I am a tailor from Patna, Bihar."
GOOD = answer({"occupation": "tailor", "state": "Bihar"}, {"occupation": "high", "state": "high"},
              {"occupation": "I am a tailor", "state": "Bihar"})
BAD_EVIDENCE = answer({"occupation": "tailor", "state": "Bihar"}, {"occupation": "high", "state": "high"},
                      {"occupation": "I stitch clothes", "state": "Bihar"})


def test_understand_retries_once_with_the_problems_listed(fake_llm):
    fake_llm.answer(BAD_EVIDENCE, GOOD)
    u = understand.understand(TEXT, "en")
    assert (u["status"], u["profile"]["occupation"], u["notes"]) == ("ok", "tailor", [])
    assert len(fake_llm.prompts) == 2
    assert "Your previous answer was rejected for these reasons:" in fake_llm.prompts[1]
    assert "evidence for occupation" in fake_llm.prompts[1]


def test_understand_drops_a_field_that_fails_twice_and_keeps_the_rest(fake_llm):
    fake_llm.answer(BAD_EVIDENCE, BAD_EVIDENCE)
    u = understand.understand(TEXT, "en")
    assert u["status"] == "ok"
    assert (u["profile"]["occupation"], u["profile"]["state"]) == (None, "Bihar")
    assert u["notes"] and u["notes"][0].startswith("field dropped: evidence for occupation")


def test_understand_is_invalid_after_two_structural_failures(fake_llm):
    fake_llm.answer("not json", "still not json")
    u = understand.understand(TEXT, "en")
    assert u["status"] == "invalid"
    assert u["search_query_en"] == TEXT               # English keeps the person's text for retrieval
    assert all(v is None for k, v in u["profile"].items() if k != "other_facts")


def test_understand_caches_in_tmp_and_never_calls_twice(fake_llm, corpus):
    fake_llm.answer(GOOD)
    first = understand.understand(TEXT, "en")
    again = understand.understand(TEXT, "en")
    assert (first["_meta"]["cached"], again["_meta"]["cached"]) == (False, True)
    assert len(fake_llm.prompts) == 1
    lines = (corpus.cache_dir / "understand.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["prompt_version"] == understand.PROMPT_VERSION


def test_a_provider_failure_raises_and_caches_nothing(fake_llm, corpus):
    fake_llm.answer(UnderstandError("no provider answered: gemini: exhausted"))
    with pytest.raises(UnderstandError):
        understand.understand(TEXT, "en")
    assert not (corpus.cache_dir / "understand.jsonl").exists()


def test_a_retired_prompt_version_is_served_from_the_cache_only():
    with pytest.raises(UnderstandError, match="retired"):
        understand.understand(TEXT, "en", version="understand-v1")
