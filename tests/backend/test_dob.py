"""app/dob.py: an age worked out from a date of birth when understand() left
it empty, behind DOB_AGE (off by default).

The date reading runs on its own; /match runs with understand(), retrieval,
explain() and phrase_question() stubbed and the real dob, answers,
corrections, matcher and postprocess code. conftest.py checks every /match
response keeps the checks invariant. No LLM, no model, nothing under data/.
"""
import random
from datetime import date, datetime, timedelta, timezone

import pytest

import check_dob
from app import answers, corrections, dob, main, matcher
from app.main import MatchRequest, match_schemes
from app.understand import PROFILE_KEYS

TODAY = date(2026, 12, 3)


def read(text, today=TODAY):
    r = dob.from_description(text, today)
    return r and (r.born, r.age, r.confidence, r.evidence)


# ---------------------------------------------------------------------------
# Formats
# ---------------------------------------------------------------------------

NOV_11_1987 = date(1987, 11, 11)


@pytest.mark.parametrize("text, evidence", [
    ("I was born on 11 november 1987.", "born on 11 november 1987"),
    ("Born 11 Nov 1987, a farmer.", "Born 11 Nov 1987"),
    ("I was born on 11th of November, 1987.", "born on 11th of November, 1987"),
    ("My date of birth is Nov 11, 1987.", "date of birth is Nov 11, 1987"),
    ("born Nov. 11, 1987", "born Nov. 11, 1987"),
    ("DOB: 11/11/1987", "DOB: 11/11/1987"),
    ("D.O.B. 11-11-1987 and I grow cotton.", "D.O.B. 11-11-1987"),
    ("Date of birth 11.11.1987", "Date of birth 11.11.1987"),
    ("I was born on 1987-11-11.", "born on 1987-11-11"),
    ("11 Nov 1987 is my date of birth.", "11 Nov 1987 is my date of birth"),
    ("मेरा जन्म 11 नवंबर 1987 को हुआ।", "जन्म 11 नवंबर 1987"),
    ("मेरी जन्म तिथि 11 नवम्बर 1987 है", "जन्म तिथि 11 नवम्बर 1987"),
    ("जन्मतिथि: ११/११/१९८७", "जन्मतिथि: ११/११/१९८७"),                       # Devanagari digits
    ("నేను 11 నవంబర్ 1987 న పుట్టాను.", "11 నవంబర్ 1987 న పుట్టాను"),
    ("నా పుట్టిన తేదీ ౧౧-౧౧-౧౯౮౭", "పుట్టిన తేదీ ౧౧-౧౧-౧౯౮౭"),                   # Telugu digits
    ("జన్మ తేదీ: 11 నవంబరు 1987", "జన్మ తేదీ: 11 నవంబరు 1987"),
])
def test_every_format_gives_the_age_with_its_words_as_evidence(text, evidence):
    assert read(text) == (NOV_11_1987, 39, "high", evidence)
    assert evidence in text                               # grounded: the person's exact words
    assert main.shown_evidence(evidence, text) == evidence


@pytest.mark.parametrize("text, born", [
    ("जन्म 5 फरवरी 1990", date(1990, 2, 5)),
    ("जन्म 5 फ़रवरी 1990", date(1990, 2, 5)),                            # nukta, decomposed
    ("जन्म 5 फ़रवरी 1990", date(1990, 2, 5)),                              # nukta, precomposed
    ("జన్మ తేదీ 5 ఫిబ్రవరి 1990", date(1990, 2, 5)),
    ("born 2 Sept 1975", date(1975, 9, 2)),
    ("जन्म 2 सितम्बर 1975", date(1975, 9, 2)),
    ("జన్మ తేదీ 15 ఆగస్టు 1960", date(1960, 8, 15)),
])
def test_month_names_and_spellings(text, born):
    assert read(text)[0] == born


# ---------------------------------------------------------------------------
# The age on today's date in India
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("today, age", [
    (date(2026, 11, 10), 38),                             # the day before the birthday
    (date(2026, 11, 11), 39),                             # on it
    (date(2026, 11, 12), 39),                             # the day after
])
def test_the_day_before_on_and_after_the_birthday(today, age):
    assert read("born on 11 Nov 1987", today)[1] == age


@pytest.mark.parametrize("today, age", [
    (date(2027, 2, 28), 26),                              # not a leap year: not yet
    (date(2027, 3, 1), 27),                               # counts from 1 March
    (date(2028, 2, 28), 27),
    (date(2028, 2, 29), 28),                              # a leap year: on the day
])
def test_a_29_february_birthday(today, age):
    assert read("born on 29 Feb 2000", today)[1] == age


def test_a_29_february_that_never_was_is_no_date():
    assert read("born on 29 Feb 2001") is None


def test_today_is_the_date_in_india():
    utc = timezone.utc
    assert dob.today_in_india(datetime(2026, 12, 2, 18, 29, tzinfo=utc)) == date(2026, 12, 2)
    assert dob.today_in_india(datetime(2026, 12, 2, 18, 30, tzinfo=utc)) == date(2026, 12, 3)   # 00:00 IST
    assert dob.IST.utcoffset(None) == timedelta(hours=5, minutes=30)


def test_the_clock_can_be_replaced(monkeypatch):
    monkeypatch.setattr(dob, "CLOCK", lambda: date(2026, 11, 10))
    assert dob.from_description("born on 11 Nov 1987").age == 38


@pytest.mark.parametrize("text", [
    "born on 11/11/2030",                                 # the future
    "born on 4 Dec 2026",                                 # tomorrow
    "born on 1 Jan 1900",                                 # 126
    "born on 3 Dec 1915",                                 # 111 today
])
def test_future_dates_and_ages_over_110_are_rejected(text):
    assert read(text) is None


@pytest.mark.parametrize("text", ["born on 3 Dec 1916", "born on 4 Dec 1915"])     # 110 today; 111 tomorrow
def test_an_age_of_110_is_kept(text):
    assert read(text)[1] == 110


def test_an_age_under_one_is_rejected():
    assert read("born on 1 Jan 2026") is None             # the profile's age range starts at 1


# ---------------------------------------------------------------------------
# Day and month order
# ---------------------------------------------------------------------------

def test_an_ambiguous_date_that_changes_the_age_is_low_confidence():
    # Day first, 5 June 1987, is 38 on 20 May 2026; month first, 6 May, is 39.
    assert read("born on 05/06/1987", date(2026, 5, 20)) == (date(1987, 6, 5), 38, "low", "born on 05/06/1987")


def test_an_ambiguous_date_with_one_age_either_way_is_high_confidence():
    assert read("born on 05/06/1987", TODAY) == (date(1987, 6, 5), 39, "high", "born on 05/06/1987")


@pytest.mark.parametrize("text, born, age", [
    ("born 25/12/1990", date(1990, 12, 25), 35),          # only day first is a date
    ("born 12/25/1990", date(1990, 12, 25), 35),          # only month first is
    ("born 11/11/1987", date(1987, 11, 11), 39),          # the same both ways
])
def test_a_date_with_one_reading_is_high_confidence(text, born, age):
    assert read(text)[:3] == (born, age, "high")


# ---------------------------------------------------------------------------
# Where a date counts
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "My son was born on 11/11/2010.",
    "My wife's DOB is 11 Nov 1990.",
    "Our daughter's date of birth is 1 Jan 2012",
    "मेरे बेटे का जन्म 11 नवंबर 2010 को हुआ।",
    "मेरी पत्नी की जन्मतिथि 11/11/1990 है",
    "మా అబ్బాయి పుట్టిన తేదీ 11-11-2010",
    "నా భార్య పుట్టిన తేదీ 11 నవంబర్ 1990",
])
def test_a_relative_in_the_same_sentence_rules_the_date_out(text):
    assert read(text) is None


def test_a_relative_in_another_sentence_does_not():
    assert read("My son is 10. I was born on 11 Nov 1987.")[1] == 39
    assert read("Born 11/11/1987. My wife was born 1 Jan 1990.")[1] == 39


@pytest.mark.parametrize("text", [
    "11 Nov 1987",
    "I applied on 11/11/2023 and heard nothing.",
    "My land was registered on 1987-11-11.",
    "मैंने 11/11/2023 को आवेदन किया",
])
def test_no_birth_cue_in_the_description_no_age(text):
    assert read(text) is None


def test_dates_that_disagree_give_no_age():
    assert read("born 11/11/1987, birth certificate says 1/1/1990") is None


def test_numbers_inside_a_longer_run_are_not_a_date():
    assert read("born, phone 11-11-19871") is None


# ---------------------------------------------------------------------------
# apply(): only when the age is empty, on a copy
# ---------------------------------------------------------------------------

def understanding(**profile):
    return {"profile": {**dict.fromkeys(PROFILE_KEYS), "other_facts": [], **profile},
            "confidence": {k: "high" for k in profile}, "evidence": {k: str(v) for k, v in profile.items()},
            "evidence_en": {"age": "translated"}, "search_query_en": "q", "clarifying_question": None}


def test_apply_fills_an_empty_age_on_a_copy():
    u = understanding(state="Telangana")
    out, reading = dob.apply(u, "I was born on 11 Nov 1987.", TODAY)
    assert (out["profile"]["age"], out["confidence"]["age"], out["evidence"]["age"]) == (39, "high", "born on 11 Nov 1987")
    assert "age" not in out["evidence_en"]
    assert reading.age == 39
    assert u["profile"]["age"] is None and "age" not in u["confidence"]          # the input is untouched


def test_apply_leaves_a_given_age_alone():
    u = understanding(age=45)
    out, reading = dob.apply(u, "I was born on 11 Nov 1987.", TODAY)
    assert (out, reading) == (u, None)
    assert out is u


def test_apply_without_a_date_returns_the_input():
    u = understanding()
    assert dob.apply(u, "I am a farmer.", TODAY) == (u, None)


@pytest.mark.parametrize("value, on", [("1", True), (" 1 ", True), ("0", False), ("", False), ("true", False)])
def test_the_flag_is_off_unless_exactly_1(monkeypatch, value, on):
    monkeypatch.setenv("DOB_AGE", value)
    assert dob.enabled() is on


def test_the_flag_is_off_by_default(monkeypatch):
    monkeypatch.delenv("DOB_AGE", raising=False)
    assert dob.enabled() is False


# ---------------------------------------------------------------------------
# A reply to the age question (app/answers.py)
# ---------------------------------------------------------------------------

@pytest.fixture
def fixed_today(monkeypatch):
    monkeypatch.setattr(dob, "CLOCK", lambda: TODAY)


def test_a_bare_date_replying_to_the_age_question_is_an_age(fixed_today):
    found, evidence, texts, derived = answers.split([{"field": "age", "text": " 11/11/1987 "}], dates=True)
    assert (found, evidence, texts, derived) == ({"age": 39}, {"age": "11/11/1987"}, [], {"age": "high"})


def test_a_reply_with_a_cue_keeps_it_in_the_evidence(fixed_today):
    found, evidence, _, _ = answers.split([{"field": "age", "text": "I was born on 11 Nov 1987"}], dates=True)
    assert (found, evidence) == ({"age": 39}, {"age": "born on 11 Nov 1987"})


def test_an_ambiguous_reply_is_low_confidence(monkeypatch):
    monkeypatch.setattr(dob, "CLOCK", lambda: date(2026, 5, 20))
    found, _, _, derived = answers.split([{"field": "age", "text": "05/06/1987"}], dates=True)
    assert (found, derived) == ({"age": 38}, {"age": "low"})


@pytest.mark.parametrize("answer", [
    {"field": "age", "text": "my son: 11/11/2010"},       # someone else's
    {"field": "age", "text": "11/11/2030"},               # the future
    {"field": "state", "text": "11/11/1987"},             # not the age question
    {"field": None, "text": "born 11/11/1987"},           # a clarification goes to the description
])
def test_a_date_reply_that_does_not_count_goes_to_the_description(fixed_today, answer):
    found, _, texts, derived = answers.split([answer], dates=True)
    assert (found, texts, derived) == ({}, [answer["text"]], {})


def test_without_the_flag_a_date_reply_goes_to_the_description(fixed_today):
    assert answers.split([{"field": "age", "text": "11/11/1987"}]) == ({}, {}, ["11/11/1987"], {})


def test_a_number_reply_is_read_as_before(fixed_today):
    assert answers.split([{"field": "age", "text": "52"}], dates=True) == ({"age": 52}, {"age": "52"}, [], {})


def test_corrections_take_a_lower_confidence_when_given():
    out, done = corrections.apply(understanding(), {"age": 38, "state": "Telangana"}, {"age": "05/06/1987"},
                                  {"age": "low"})
    assert (out["confidence"]["age"], out["evidence"]["age"], done["age"]) == ("low", "05/06/1987", "set")
    assert out["confidence"]["state"] == "high"


# ---------------------------------------------------------------------------
# Through /match
# ---------------------------------------------------------------------------

class Stubs:
    """understand() returns a profile with no age; the real dob, answers,
    corrections, matcher and postprocess run on fx-old-age-pension (60+)."""

    def __init__(self, monkeypatch, **profile):
        self.texts = []
        self.understood = understanding(**profile)
        monkeypatch.setattr(main, "understand", self.understand)
        monkeypatch.setattr(main, "default_retriever", lambda: self)
        monkeypatch.setattr(main, "explain", lambda p, f, matched, language: {"language": language, "schemes": [],
                                                                               "_meta": None})
        monkeypatch.setattr(main, "phrase_question", lambda field, language, refine=False: f"About {field}?")
        monkeypatch.setattr(dob, "CLOCK", lambda: TODAY)

    def understand(self, text, language):
        self.texts.append(text)
        return self.understood

    def search(self, query, k=10, mode="hybrid"):
        return [{"slug": "fx-old-age-pension", "evidence": {"text": "overview"}}]


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("DOB_AGE", "1")


def ask(query, **request):
    return match_schemes(MatchRequest(query=query, language="en", **request))


def age_field(response):
    return next((f for f in response.profile_confidence if f.field == "age"), None)


def age_check(response):
    return next(c for c in response.results[0].checks if c.field == "age")


def test_a_date_of_birth_in_the_description_reaches_the_matcher(monkeypatch, on):
    Stubs(monkeypatch, state="Telangana")
    response = ask("I was born on 5 March 1950. I live in Telangana.")
    field = age_field(response)
    assert (field.value, field.confidence, field.source, field.evidence) == (76, "high", "derived",
                                                                          "born on 5 March 1950")
    assert (age_check(response).outcome, age_check(response).your_value) == ("pass", 76)


@pytest.mark.parametrize("flag", [None, "0"])
def test_without_the_flag_nothing_changes(monkeypatch, flag):
    """No date is read anywhere: dob.apply never runs, answers are split as
    before, and a date reply goes to the description as it always did."""
    if flag is None:
        monkeypatch.delenv("DOB_AGE", raising=False)
    else:
        monkeypatch.setenv("DOB_AGE", flag)
    stubs = Stubs(monkeypatch, state="Telangana")
    monkeypatch.setattr(dob, "apply", lambda *a, **k: pytest.fail("dob.apply ran with DOB_AGE off"))
    monkeypatch.setattr(dob, "from_reply", lambda *a, **k: pytest.fail("dob.from_reply ran with DOB_AGE off"))
    response = ask("I was born on 5 March 1950.", answers=[{"field": "age", "text": "05/03/1950"}])
    assert age_field(response) is None
    assert age_check(response).outcome == "unknown"
    assert stubs.texts == ["I was born on 5 March 1950. 05/03/1950"]          # the reply went to the description


def test_an_explicit_correction_wins(monkeypatch, on):
    Stubs(monkeypatch, state="Telangana")
    response = ask("I was born on 5 March 1950.", corrections={"age": 58})
    field = age_field(response)
    assert (field.value, field.source, field.evidence) == (58, "corrected", None)
    assert age_check(response).outcome == "fail"


def test_an_age_understand_gave_is_kept(monkeypatch, on):
    Stubs(monkeypatch, age=45)
    field = age_field(ask("I am 45. I was born on 5 March 1950."))
    assert (field.value, field.source) == (45, "extracted")


def test_a_date_replying_to_the_age_question_is_derived(monkeypatch, on):
    stubs = Stubs(monkeypatch, state="Telangana")
    response = ask("I need a pension.", answers=[{"field": "age", "text": "5 March 1950"}])
    field = age_field(response)
    assert (field.value, field.confidence, field.source, field.evidence) == (76, "high", "derived", "5 March 1950")
    assert stubs.texts == ["I need a pension."]                                    # not appended
    assert age_check(response).outcome == "pass"


def test_an_ambiguous_date_never_fails_the_age_check(monkeypatch, on):
    """On 20 May 2026, 05/06/1966 is 59 read day first (5 June) and 60 read
    month first (6 May). 59 would fail the pension's 60+, but at low
    confidence the matcher doesn't use it."""
    Stubs(monkeypatch, state="Telangana")
    monkeypatch.setattr(dob, "CLOCK", lambda: date(2026, 5, 20))
    response = ask("I was born on 05/06/1966.")
    field = age_field(response)
    assert (field.value, field.confidence, field.source) == (59, "low", "derived")
    assert (age_check(response).outcome, age_check(response).your_value) == ("unknown", 59)     # not "fail"
    assert response.results[0].status == "needs_checking"


def test_a_derived_age_can_be_edited_like_any_other(monkeypatch, on):
    Stubs(monkeypatch, state="Telangana")
    first = age_field(ask("I was born on 5 March 1950."))
    second = age_field(ask("I was born on 5 March 1950.", corrections={"age": first.value}))
    assert (first.source, second.source, second.value) == ("derived", "corrected", 76)


def test_the_source_is_derived_in_the_json(monkeypatch, on):
    from fastapi.testclient import TestClient
    Stubs(monkeypatch, state="Telangana")
    body = TestClient(main.app).post("/match", json={"query": "DOB: 05-03-1950", "language": "en"}).json()
    age = next(f for f in body["profile_confidence"] if f["field"] == "age")
    assert (age["source"], age["evidence"], age["value"]) == ("derived", "DOB: 05-03-1950", 76)


# ---------------------------------------------------------------------------
# Property: a low-confidence derived age never produces not_eligible
# ---------------------------------------------------------------------------

AGE_BOUNDS = [(18, 40), (40, 60), (60, None), (None, 35), (21, 59), (35, 36)]


def test_a_low_confidence_derived_age_never_produces_not_eligible(corpus):
    slugs = [corpus.add_scheme(f"fx-age-{lo}-{hi}", constraints={"age": {"min": lo, "max": hi}})
             for lo, hi in AGE_BOUNDS]
    rng = random.Random(20261203)
    low = would_fail = 0
    while low < 400:
        a, b = rng.sample(range(1, 13), 2)
        year = rng.randint(1916, 2024)
        today = date(2026, rng.randint(1, 12), rng.randint(1, 28))
        u, reading = dob.apply(understanding(), f"I was born on {a:02d}/{b:02d}/{year}.", today)
        if reading is None or reading.confidence != "low":
            continue
        low += 1
        profile, confidence = u["profile"], u["confidence"]
        for r in matcher.match(profile, [], slugs, confidence, u["evidence"]):
            age = next(c for c in r["conditions"] if c["field"] == "age")
            assert age["result"] == "unknown" and r["status"] != "not_eligible", (a, b, year, today, r["slug"])
        high = matcher.match(profile, [], slugs, {**confidence, "age": "high"}, u["evidence"])
        would_fail += sum(r["status"] == "not_eligible" for r in high)
    assert would_fail > 100              # the same ages at high confidence do fail: the property isn't vacuous


# ---------------------------------------------------------------------------
# scripts/check_dob.py
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("I was born on 11 Nov 1987.", ("filled", 39)),
    ("11 Nov 1987", ("skipped", "no birth cue in the date's sentence")),
    ("My son was born on 11/11/2010.", ("skipped", "a relative is named in that sentence")),
    ("born on 11/11/2030", ("skipped", "not a valid date of birth (not a real date, in the future, or an age "
                                       "outside 1-110)")),
    ("born 11/11/1987, birth certificate 1/1/1990", ("skipped", "the dates that count give different ages")),
])
def test_check_dob_says_what_dob_would_do(text, expected):
    kind, detail = check_dob.outcome(text, TODAY)
    assert (kind, detail.age if kind == "filled" else detail) == expected
