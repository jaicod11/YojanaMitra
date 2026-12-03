"""app/dob.py: an age worked out from a date of birth when understand() left
it empty, behind DOB_AGE (off by default).

The date reading runs on its own; /match runs with understand(), retrieval,
explain() and phrase_question() stubbed and the real dob, answers,
corrections, matcher and postprocess code. conftest.py checks every /match
response keeps the checks invariant. No LLM, no model, nothing under data/.
"""
import random
from collections import Counter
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
    "मेरा बेटा 11/11/2010 को पैदा हुआ",                    # the #22 cues too
    "मेरी बेटी 11/11/2012 को जन्मी",
    "మా కూతురు 11-11-2012న జన్మించింది",
    "मैं किसान हूँ।बेटी का जन्म 11/11/2010 को हुआ",          # no space after a danda (#22; #21 read 16)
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


@pytest.mark.parametrize("text", [
    "born 11/11/1987, DOB 1/1/1990",                      # one sentence, each date with its own cue
    "Born 11/11/1987. My DOB is 1/1/1990.",               # two sentences
])
def test_dates_that_disagree_give_no_age(text):
    assert read(text) is None


def test_numbers_inside_a_longer_run_are_not_a_date():
    assert read("born, phone 11-11-19871") is None


# ---------------------------------------------------------------------------
# A document's or an event's date is not a date of birth (#22)
# ---------------------------------------------------------------------------

def cues_in(text):
    return [c["cue"] for c in dob.candidates(text, TODAY)]


def test_a_birth_certificate_issued_on_a_date_gives_no_age():
    text = "my birth certificate was issued on 5 June 2010"
    assert read(text) is None
    assert cues_in(text) == [False]                        # "birth" in a document's name is no cue
    assert dob.from_reply(text, TODAY) is None             # and "issued" rules the date out even as a reply


def test_the_date_at_the_birth_cue_wins_over_a_certificate_date():
    text = "I was born on 5 June 1987 and got my birth certificate on 2 March 2001"
    assert read(text) == (date(1987, 6, 5), 39, "high", "born on 5 June 1987")


def test_a_date_next_to_issued_is_skipped():
    text = "DOB 11/11/1987, Aadhaar issued 3/4/2015"
    assert read(text) == (NOV_11_1987, 39, "high", "DOB 11/11/1987")
    assert [c["document"] for c in dob.candidates(text, TODAY)] == [False, True]


@pytest.mark.parametrize("text", [
    "Birth cert: 5 June 2010",
    "birth-certificate 05/06/2010",
    "जन्म प्रमाण पत्र 5 जून 2010",
    "जन्म प्रमाणपत्र: 05/06/2010",
    "జనన ధృవీకరణ పత్రం 05-06-2010",
    "జన్మ ధృవీకరణ పత్రం 05-06-2010",
])
def test_birth_in_a_document_name_is_not_a_cue(text):
    assert read(text) is None
    assert cues_in(text) == [False]


@pytest.mark.parametrize("text", [
    "DOB proof: Aadhaar issued on 05/06/1990",
    "Date of birth record dated 5 June 1990",
    "Birth record registered on the 5th of June 1990",
    "DOB letter received Jun 5, 1990",
    "DOB proof valid till 05/06/1990",
    "DOB card expiry date: 1990-06-05",
    "Birth record applied on 05.06.1990",
    "जन्म का रिकॉर्ड 5 जून 1990 को जारी हुआ",
    "जन्मतिथि का पंजीकरण तिथि 05/06/1990",
    "जन्म का कागज़ जारी करने की तिथि ०५/०६/१९९०",
    "जन्म रिकॉर्ड 05/06/1990 से मान्य",
    "జన్మ రికార్డు 05-06-1990న జారీ చేశారు",
    "పుట్టిన తేదీ నమోదు తేదీ: 05-06-1990",
    "జన్మ పత్రం ౦౫-౦౬-౧౯౯౦ నాడు అందుకున్నాను",
    "జన్మ రికార్డు నమోదైన తేదీ 05-06-1990",                  # a Telugu ending changes the stem's vowel
    "జన్మ రికార్డు స్వీకరించిన తేదీ 05-06-1990",              # the word runs on past its stem
])
def test_a_date_with_a_document_or_event_word_next_to_it_is_skipped(text):
    assert read(text) is None
    assert dob.from_reply(text, TODAY) is None
    assert [c["document"] for c in dob.candidates(text, TODAY)] == [True]


def test_an_english_event_word_after_a_date_does_not_claim_it():
    # English puts the event word before its date ("issued on 3/4/2015").
    assert read("DOB 11/11/1987 issued on 3/4/2015")[1] == 39


def test_a_comma_breaks_the_link():
    assert read("Aadhaar issued, DOB 05/06/1990")[1] == 36
    assert read("मेरा जन्म 11/11/1987 को हुआ, पंजीकरण 3/4/2015 को")[1:] == (39, "high", "जन्म 11/11/1987")


def test_more_than_three_linking_words_break_the_link():
    # The event word is five linking words from the date; the cue touches it.
    assert read("issued on the date of the 05/06/1990 is my DOB")[1] == 36


@pytest.mark.parametrize("text, evidence", [
    ("Born on 11/11/1987, moved to Hyderabad on 5/6/2001", "Born on 11/11/1987"),
    ("I was born on 11 Nov 1987 and married on 2 May 2010", "born on 11 Nov 1987"),
    ("मेरा जन्म 11 नवंबर 1987 को हुआ और शादी 2 मई 2010 को", "जन्म 11 नवंबर 1987"),
])
def test_of_several_dates_only_the_one_at_the_cue_counts(text, evidence):
    assert read(text) == (NOV_11_1987, 39, "high", evidence)


@pytest.mark.parametrize("text, evidence", [
    ("मैं 11 नवंबर 1987 को पैदा हुआ था", "11 नवंबर 1987 को पैदा हुआ"),
    ("मैं 11 नवंबर 1987 को पैदा हुई।", "11 नवंबर 1987 को पैदा हुई"),
    ("मैं 11/11/1987 को जन्मा", "11/11/1987 को जन्मा"),
    ("मैं 11/11/1987 को जन्मी थी", "11/11/1987 को जन्मी"),
    ("నేను 11 నవంబర్ 1987న జన్మించాను", "11 నవంబర్ 1987న జన్మించాను"),
    ("11-11-1987న జన్మించింది", "11-11-1987న జన్మించింది"),
])
def test_the_added_birth_cues(text, evidence):
    # The cue is the whole word, so evidence after the date never stops
    # inside one ("जन्म" of "जन्मा").
    assert read(text) == (NOV_11_1987, 39, "high", evidence)
    assert main.shown_evidence(evidence, text) == evidence


def test_a_danda_ends_a_word_even_with_no_space_after_it():
    # A danda is punctuation, not part of a word: a cue right after one
    # counts, and a cue never runs on into it.
    assert read("मैं किसान हूँ।जन्म 11/11/1987")[1:] == (39, "high", "जन्म 11/11/1987")
    assert read("मैं 11/11/1987 को जन्मा।मैं किसान हूँ")[3] == "11/11/1987 को जन्मा"


# ---------------------------------------------------------------------------
# A birth cue counts only right next to its date (#23)
# ---------------------------------------------------------------------------

def test_a_cue_elsewhere_in_the_sentence_does_not_make_a_date_count():
    assert read("I was born in a village, my Aadhaar copy is dated 3/4/2015") is None
    assert read("I was born in a village, my Aadhaar copy is 3/4/2015") is None     # #22 read 11 here
    assert read("I was born in a village and my Aadhaar copy is 3/4/2015") is None   # no comma: too many words


def test_a_cue_next_to_its_date_counts():
    assert read("I was born on 11 November 1987") == (NOV_11_1987, 39, "high", "born on 11 November 1987")


def test_a_place_between_the_cue_and_the_date_breaks_the_link():
    # Only linking words may stand between: a content word is usually what
    # the date belongs to ("DOB card 3/4/2015"). The age stays unknown, the
    # safe direction, and the follow-up question can still ask for it.
    assert read("born in Ranchi on 11/11/1987") is None
    assert read("born on 11/11/1987 in Ranchi")[1] == 39
    assert read("मेरा जन्म गाँव में 11/11/1987 को हुआ") is None
    assert read("నేను 11-11-1987న ఊరిలో పుట్టాను") is None
    assert read("నేను ఊరిలో 11-11-1987న పుట్టాను")[1] == 39


def test_a_reply_to_the_age_question_is_unchanged():
    # The question is the cue, so where the cue stands doesn't matter.
    assert dob.from_reply("born in Ranchi on 11/11/1987", TODAY).age == 39
    assert dob.from_reply("I was born in a village, my Aadhaar copy is 3/4/2015", TODAY).age == 11


@pytest.mark.parametrize("text", [
    "Date of birth, 11/11/1987",
    "I was born. 11/11/1987 is a date I remember.",
    "मेरा जन्म हुआ। 11/11/1987 को",
    "11/11/1987, DOB",
    "పుట్టిన తేదీ, 11-11-1987",
])
def test_a_comma_or_a_full_stop_between_cue_and_date_breaks_the_link(text):
    assert read(text) is None


@pytest.mark.parametrize("text, age", [
    ("born on the date 11/11/1987", 39),                   # three linking words
    ("born on the date of 11/11/1987", None),              # four
    ("11/11/1987 is my date of birth", 39),
    ("11/11/1987 को मेरा जन्म हुआ", 39),
    ("11/11/1987న నేను జన్మించాను", 39),
])
def test_at_most_three_linking_words(text, age):
    r = read(text)
    assert (r and r[1]) == age


@pytest.mark.parametrize("text, evidence", [
    ("జనన తేదీ: 11-11-1987", "జనన తేదీ: 11-11-1987"),
    ("పుట్టిన తేదీ 11/11/1987", "పుట్టిన తేదీ 11/11/1987"),
    ("పుట్టిన రోజు 11 నవంబర్ 1987", "పుట్టిన రోజు 11 నవంబర్ 1987"),
    ("11-11-1987 నా పుట్టిన రోజు", "11-11-1987 నా పుట్టిన రోజు"),
    ("जन्म तारीख 11/11/1987", "जन्म तारीख 11/11/1987"),
    ("जन्म दिनांक: 11.11.1987", "जन्म दिनांक: 11.11.1987"),
    ("11/11/1987 मेरी जन्म तारीख है", "11/11/1987 मेरी जन्म तारीख"),
])
def test_the_cues_added_in_23(text, evidence):
    assert read(text) == (NOV_11_1987, 39, "high", evidence)
    assert main.shown_evidence(evidence, text) == evidence


def test_jnana_alone_is_still_no_cue():
    # జనన ("birth") alone stays out: it begins జనన ధృవీకరణ పత్రం, a birth certificate.
    assert read("జనన 11-11-1987") is None
    assert read("జనన ధృవీకరణ పత్రం తేదీ 11-11-1987") is None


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
# Property: a date used only with a document or event word never gives an age
# ---------------------------------------------------------------------------

EVENT_WORDS = {
    "en": ["issued", "Issued", "dated", "registered", "REGISTERED", "applied", "received", "valid", "expiry"],
    "hi": ["जारी", "पंजीकृत", "पंजीकरण", "आवेदन", "प्राप्त", "मान्य", "समाप्ति", "दिनांकित"],
    "te": ["జారీ", "నమోదు", "నమోదైన", "దరఖాస్తు", "చెల్లుబాటు", "గడువు", "స్వీకరించిన", "అందుకున్న"],
}
# (word before the date, its links) and (date, its links, word after): how
# each language attaches an event to a date.
LINKS_BEFORE = {"en": ["", "on", "on:", ":", "date:", "date is", "till", "up to", "from", "on the"],
                "hi": ["", "तिथि", "दिनांक", "करने की तिथि", "की तारीख:"],
                "te": ["", "తేదీ", "తేదీ:", "చేసిన తేదీ"]}
LINKS_AFTER = {"en": [], "hi": ["", "को", "से", "तक"], "te": ["న", " న", " నాడు", ""]}
# What else is in the sentence: nothing, a document's name before it all, or
# a real birth cue right next to the date on the other side from the event
# word (#23: a cue must touch its date), which must not rescue the date.
DOC_LEADS = {"en": "My birth certificate", "hi": "मेरा जन्म प्रमाण पत्र", "te": "నా జనన ధృవీకరణ పత్రం"}
CUE_AFTER_DATE = {"en": ["is my DOB", "is my date of birth", "(DOB)", "born"],
                  "hi": ["को जन्म", "को पैदा हुआ", "मेरी जन्मतिथि"],
                  "te": ["న పుట్టాను", "న జన్మించాను", "నా పుట్టిన తేదీ"]}
CUE_BEFORE_DATE = {"hi": ["जन्म", "जन्मतिथि:", "मेरी जन्म तारीख"], "te": ["పుట్టిన తేదీ", "జన్మ తేదీ:", "జనన తేదీ"]}
MONTH_EN = ["January", "Feb", "March", "Apr", "May", "June", "Jul", "August", "Sept", "Oct", "November", "Dec"]
SCRIPT = {"hi": ("ऀ", "ॿ"), "te": ("ఀ", "౿")}
DIGITS = {"en": "0123456789", "hi": "०१२३४५६७८९", "te": "౦౧౨౩౪౫౬౭౮౯"}


def month_name(m, lang):
    if lang == "en":
        return MONTH_EN[m - 1]
    lo, hi = SCRIPT[lang]
    return next(name for name in dob.MONTHS[m] if lo <= name[0] <= hi)


def a_date(rng, born, lang):
    """born written in one of the formats dob.py reads, in lang's month names and digits."""
    d, m, y = born.day, born.month, born.year
    shapes = [f"{d} {month_name(m, lang)} {y}", f"{d:02d}/{m:02d}/{y}", f"{d}-{m}-{y}", f"{d:02d}.{m:02d}.{y}",
              f"{y}-{m:02d}-{d:02d}"]
    if lang == "en":
        shapes += [f"{MONTH_EN[m - 1]} {d}, {y}", f"{d}th of {MONTH_EN[m - 1]} {y}"]
    text = rng.choice(shapes)
    return text if rng.random() < 0.5 else text.translate(str.maketrans("0123456789", DIGITS[lang]))


def test_a_date_used_only_with_a_document_word_never_gives_an_age():
    rng = random.Random(22)
    cued = 0
    for _ in range(1500):
        born = TODAY - timedelta(days=rng.randint(366, 110 * 365))
        lang = rng.choice(["en", "hi", "te"])
        when, word = a_date(rng, born, lang), rng.choice(EVENT_WORDS[lang])
        context = rng.choice(["none", "document", "cue"])
        if LINKS_AFTER[lang] and rng.random() < 0.5:                 # the event word after the date
            link = rng.choice(LINKS_AFTER[lang])
            phrase = f"{when}{link} {word}" if lang == "te" and not link.startswith(" ") else f"{when} {link} {word}"
            if context == "cue":
                phrase = f"{rng.choice(CUE_BEFORE_DATE[lang])} {phrase}"
        else:                                                        # the event word before it
            phrase = f"{word} {rng.choice(LINKS_BEFORE[lang])} {when}"
            if context == "cue":
                phrase = f"{phrase} {rng.choice(CUE_AFTER_DATE[lang])}"
        if context == "document":
            phrase = f"{DOC_LEADS[lang]} {phrase}"
        has_cue = context == "cue"
        text = " ".join(phrase.split())
        assert dob.from_description(text, TODAY) is None, text
        assert dob.from_reply(text, TODAY) is None, text
        # The same words without the event word do give the age, so the
        # property isn't vacuous: the event word alone makes the difference.
        control = " ".join(text.replace(word, " ", 1).split())
        assert dob.from_reply(control, TODAY) is not None, control
        if has_cue:
            assert dob.from_description(control, TODAY) is not None, control
            cued += 1
    assert cued > 400


# ---------------------------------------------------------------------------
# Property: a date far from every cue, or behind a comma or full stop, never
# gives an age from the description (#23)
# ---------------------------------------------------------------------------

CUES = {"before": {"en": ["born", "Born", "DOB", "D.O.B.", "date of birth", "birthday", "Birth date"],
                   "hi": ["जन्म", "जन्मतिथि", "जन्म तारीख", "जन्म दिनांक", "जन्म तिथि"],
                   "te": ["పుట్టిన తేదీ", "జనన తేదీ", "జన్మ తేదీ", "పుట్టిన రోజు"]},
        "after": {"en": ["born", "DOB", "date of birth", "birthday"],
                  "hi": ["जन्म", "पैदा हुआ", "जन्मी", "जन्मतिथि"],
                  "te": ["పుట్టాను", "జన్మించాను", "పుట్టిన తేదీ"]}}
# At most three linking words: these keep the cue attached (the controls).
NEAR = {"en": ["", "on", "is", "on the", ":", "is my"], "hi": ["", ":", "को", "को मेरा", "मेरी"],
        "te": ["", ":", "న", "నా", "నాడు"]}
# Words between a cue and a date: no cue, relative, event word or month.
FILLER = {"en": ["in", "a", "village", "near", "Ranchi", "and", "my", "Aadhaar", "copy", "we", "grow", "on", "the"],
          "hi": ["गाँव", "में", "हम", "खेती", "करते", "हैं", "और", "मेरा", "कार्ड", "को"],
          "te": ["ఊరిలో", "మేము", "వ్యవసాయం", "చేస్తాము", "మరియు", "నా", "కార్డు", "న"]}
STOPS = {"en": [",", "."], "hi": [",", "।"], "te": [",", "."]}


def test_a_date_away_from_every_cue_never_gives_an_age():
    rng = random.Random(23)
    kinds = Counter()
    for _ in range(1500):
        born = TODAY - timedelta(days=rng.randint(366, 110 * 365))
        lang, side = rng.choice(["en", "hi", "te"]), rng.choice(["before", "after"])
        when, cue = a_date(rng, born, lang), rng.choice(CUES[side][lang])
        if rng.random() < 0.5:                       # more than three words between
            kind, gap = "far", " ".join(rng.choices(FILLER[lang], k=rng.randint(4, 7)))
        else:                                        # a comma or full stop between, the rest near
            near, stop = rng.choice(NEAR[lang]), rng.choice(STOPS[lang])
            kind = "comma" if stop == "," else "full stop or danda"
            gap = rng.choice([f"{stop} {near}", f"{near}{stop}"])
        near = rng.choice(NEAR[lang])
        text, control = ((f"{cue} {gap} {when}", f"{cue} {near} {when}") if side == "before"
                         else (f"{when} {gap} {cue}", f"{when} {near} {cue}"))
        text, control = " ".join(text.split()), " ".join(control.split())
        assert dob.from_description(text, TODAY) is None, text
        # The control: the same cue and date with at most three linking
        # words between do give the age, so the gap alone makes the difference.
        assert dob.from_description(control, TODAY) is not None, control
        # As a reply to the age question the date still counts (unchanged).
        assert dob.from_reply(text, TODAY) is not None, text
        kinds[kind] += 1
    assert min(kinds.values()) > 200, kinds              # far, comma and full stop all exercised


# ---------------------------------------------------------------------------
# scripts/check_dob.py
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("I was born on 11 Nov 1987.", ("filled", 39)),
    ("11 Nov 1987", ("skipped", "no birth cue in the date's sentence")),
    ("My son was born on 11/11/2010.", ("skipped", "a relative is named in that sentence")),
    ("born on 11/11/2030", ("skipped", "not a valid date of birth (not a real date, in the future, or an age "
                                       "outside 1-110)")),
    ("born 11/11/1987, DOB 1/1/1990", ("skipped", "the dates that count give different ages")),
    ("my birth certificate was issued on 5 June 2010", ("skipped", "no birth cue in the date's sentence")),
    ("DOB on file, Aadhaar issued 3/4/2015", ("skipped", "a document or event word is next to the date "
                                                         "(issued, registered, valid till, ...)")),
    ("born 11/11/1987, birth certificate 1/1/1990", ("filled", 39)),          # only the date at the cue
    ("I was born in a village, my Aadhaar copy is 3/4/2015",
     ("skipped", "no birth cue next to the date (other words, more than 3 linking words, or a comma or full "
                 "stop between)")),
])
def test_check_dob_says_what_dob_would_do(text, expected):
    kind, detail = check_dob.outcome(text, TODAY)
    assert (kind, detail.age if kind == "filled" else detail) == expected
