"""app/answers.py: reading a follow-up reply as the field it was asked about,
and handing it to corrections.apply() with the reply as its evidence."""
import pytest

from app import answers, corrections
from app.answers import parse, split
from app.matcher import income_basis, land_basis
from app.understand import PROFILE_KEYS


def test_the_numeric_fields_are_real_profile_keys():
    assert set(answers.NUMERIC_FIELDS) <= set(PROFILE_KEYS)
    assert answers.NUMERIC_FIELDS == ("age", "annual_income_inr", "land_acres", "disability_percent")


@pytest.mark.parametrize("field, text, value", [
    ("age", "52", 52),
    ("age", "52 years", 52),
    ("age", "I am 52 years old", 52),
    ("age", "52 साल", 52),
    ("age", "५२", 52),                                   # Devanagari digits
    ("age", "౫౨ సంవత్సరాలు", 52),                         # Telugu digits
    ("age", "fifty two", 52),
    ("age", "52.0", 52),
    ("annual_income_inr", "1.5 lakh", 150000),
    ("annual_income_inr", "80,000", 80000),
    ("annual_income_inr", "1,50,000", 150000),           # Indian digit grouping
    ("annual_income_inr", "Rs. 80,000 a year", 80000),
    ("annual_income_inr", "1.5 लाख", 150000),
    ("annual_income_inr", "2 లక్షలు", 200000),
    ("annual_income_inr", "15 thousand", 15000),
    ("annual_income_inr", "1.1 lakh", 110000),           # not 110000.00000000001
    ("annual_income_inr", "2 crore", 20000000),
    ("land_acres", "2 acres", 2),
    ("land_acres", "2.5", 2.5),
    ("land_acres", "1 hectare", 2.471),
    ("land_acres", "२ हेक्टेयर", 4.942),
    ("disability_percent", "80%", 80),
    ("disability_percent", "80 percent", 80),
])
def test_a_reply_with_one_number_is_read_as_its_field(field, text, value):
    parsed = parse(field, text)
    assert parsed == pytest.approx(value)
    if isinstance(value, int):
        assert type(parsed) is int


@pytest.mark.parametrize("field, text", [
    # more than one number
    ("age", "52 or 53"),
    ("age", "52, and my son is 20"),
    ("annual_income_inr", "between 1 and 2 lakh"),
    ("annual_income_inr", "one and a half lakh"),        # "one" and "half": two numbers
    # no number
    ("age", "I don't know"),
    ("annual_income_inr", "a lakh or so"),
    ("land_acres", "some land"),
    # out of range, or not a whole number where one is needed
    ("age", "200"),
    ("age", "0"),
    ("age", "52.5"),
    ("disability_percent", "120%"),
    ("annual_income_inr", "20000 crore"),
    # a unit that doesn't fit the field
    ("age", "2 lakh"),
    ("age", "1 hectare"),
    ("age", "5 acres"),
    ("disability_percent", "5 acres"),
    ("land_acres", "2 lakh"),
    ("annual_income_inr", "2 acres"),
    ("annual_income_inr", "40%"),
    # income that isn't per year, and land in regional units: left to understand()
    ("annual_income_inr", "8,000 a month"),
    ("annual_income_inr", "8000 per month"),
    ("annual_income_inr", "500 per day"),
    ("annual_income_inr", "महीने के 8 हज़ार"),
    ("annual_income_inr", "నెలకు 8000"),
    ("land_acres", "3 bigha"),
    ("land_acres", "2 guntha"),
])
def test_a_reply_that_cant_be_read_with_confidence_is_not_parsed(field, text):
    assert parse(field, text) is None


@pytest.mark.parametrize("field, text", [("state", "Telangana"), ("occupation", "52"), ("education_class", "10"),
                                         (None, "52")])
def test_only_the_four_numeric_fields_are_parsed(field, text):
    assert parse(field, text) is None


def test_split_keeps_order_and_the_replies_words():
    found, evidence, texts, derived = split([
        {"field": "age", "text": " 52 years "},
        {"field": "state", "text": "Telangana"},
        {"field": "annual_income_inr", "text": "8,000 a month"},
        {"field": None, "text": "I also have a BPL card"},
        {"field": "land_acres", "text": "1 hectare"},
    ])
    assert found == {"age": 52, "land_acres": pytest.approx(2.471)}
    assert evidence == {"age": "52 years", "land_acres": "1 hectare"}
    assert texts == ["Telangana", "8,000 a month", "I also have a BPL card"]


def test_no_answers_split_into_nothing():
    assert split([]) == ({}, {}, [], {})


# ---------------------------------------------------------------------------
# A parsed answer is a correction: the same overlay, with the reply as evidence
# ---------------------------------------------------------------------------

def understood(**fields):
    profile = {**dict.fromkeys(PROFILE_KEYS), "other_facts": [], **fields}
    return {"profile": profile, "confidence": {k: "medium" for k in fields},
            "evidence": {k: f"said {k}" for k in fields}, "clarifying_question": None}


def test_a_parsed_answer_enters_at_high_confidence_with_the_reply_as_evidence():
    found, evidence, _, _ = split([{"field": "age", "text": "52 years"}])
    out, done = corrections.apply(understood(), found, evidence)
    assert done == {"age": "set"}
    assert (out["profile"]["age"], out["confidence"]["age"], out["evidence"]["age"]) == (52, "high", "52 years")


def test_the_reply_weighs_what_the_same_words_weigh_in_the_description():
    """A bare "1.5 lakh" names no basis, like a correction; "our family earns
    1.5 lakh" names the family basis, as it would in the description."""
    for text, basis in (("1.5 lakh", None), ("our family earns 1.5 lakh", "family")):
        found, evidence, _, _ = split([{"field": "annual_income_inr", "text": text}])
        out, _ = corrections.apply(understood(), found, evidence)
        assert income_basis(out["evidence"]["annual_income_inr"]) == basis
    for text, basis in (("2 acres", None), ("we own 2 acres", "owned")):
        found, evidence, _, _ = split([{"field": "land_acres", "text": text}])
        out, _ = corrections.apply(understood(), found, evidence)
        assert land_basis(out["evidence"]["land_acres"]) == basis


def test_a_reply_that_confirms_the_extracted_value_adds_its_words_to_the_evidence():
    found, evidence, _, _ = split([{"field": "age", "text": "52"}])
    out, done = corrections.apply(understood(age=52), found, evidence)
    assert done == {"age": "confirmed"}
    assert (out["confidence"]["age"], out["evidence"]["age"]) == ("high", ["said age", "52"])


def test_a_confirming_reply_states_the_basis_the_description_left_out():
    # understand read 1.5 lakh with no basis; the reply gives the same amount with its basis.
    u = understood(annual_income_inr=150000)
    u["evidence"]["annual_income_inr"] = "income is 1.5 lakh"
    found, evidence, _, _ = split([{"field": "annual_income_inr", "text": "family income 1.5 lakh"}])
    out, done = corrections.apply(u, found, evidence)
    assert done == {"annual_income_inr": "confirmed"}
    assert out["evidence"]["annual_income_inr"] == ["income is 1.5 lakh", "family income 1.5 lakh"]


def test_a_confirming_reply_keeps_a_basis_the_description_gave():
    u = understood(annual_income_inr=150000)
    u["evidence"]["annual_income_inr"] = "our family earns 1.5 lakh"
    found, evidence, _, _ = split([{"field": "annual_income_inr", "text": "1.5 lakh"}])
    out, _ = corrections.apply(u, found, evidence)
    assert income_basis(" ".join(out["evidence"]["annual_income_inr"])) == "family"


@pytest.mark.parametrize("extracted, words, expected", [
    (None, "52", "52"),
    ("said age", "52", ["said age", "52"]),
    (["a", "b"], "52", ["a", "b", "52"]),
    (["a", "52"], "52", ["a", "52"]),                   # not added twice
    ("  ", "52", "52"),
])
def test_with_words(extracted, words, expected):
    assert corrections.with_words(extracted, words) == expected


def test_an_explicit_correction_that_confirms_still_keeps_only_the_extracted_evidence():
    out, done = corrections.apply(understood(age=52), {"age": 52})
    assert done == {"age": "confirmed"}
    assert out["evidence"]["age"] == "said age"


def test_the_same_refusal_rules_apply():
    found, evidence, _, _ = split([{"field": "age", "text": "52"}])
    with pytest.raises(corrections.CorrectionConflict):
        corrections.apply(understood(education_class=10, education_stage="undergraduate"),
                          {**found, "education_stage": None}, evidence)
