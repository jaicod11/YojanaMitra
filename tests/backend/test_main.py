"""main: split_documents, unknown_scheme_name, and POST /match's handler run
end to end on the fixtures, with a fake retriever and the fake provider."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.corrections import CORRECTED_EVIDENCE
from app.main import (DEPENDENT_NOTE, NOTICE, MatchRequest, match_schemes, scheme_notice, split_documents,
                      unknown_scheme_name)
from app.understand import PROFILE_KEYS, UnderstandError


# ---------------------------------------------------------------------------
# split_documents
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, items", [
    # The three corpus shapes named in main.py's comments.
    ("Aadhaar CardLandholding papers", ["Aadhaar Card", "Landholding papers"]),
    ("Claim Form1. Death Certificate2. Aadhar Card", ["Claim Form", "Death Certificate", "Aadhar Card"]),
    ("Aadhar card.Address proof.", ["Aadhar card", "Address proof"]),
    # A period between two items, but not inside initials.
    ("Certificate from NDMC.Group photo", ["Certificate from NDMC", "Group photo"]),
    ("Copy of M.Sc degree", ["Copy of M.Sc degree"]),
    ("BPL CardPAN Card", ["BPL Card", "PAN Card"]),
    # The lead-in before "Documents Required" goes, and so does a bare header.
    ("TS Rythu Bheema Pathakam Documents Required Claim Form", ["Claim Form"]),
    ("Documents Required\nAadhaar Card", ["Aadhaar Card"]),
    # Bullets and newlines; abbreviations that end in a period don't split.
    ("• Aadhaar card\n• Ration card", ["Aadhaar card", "Ration card"]),
    ("Rs. 100 stamp paper. Photo", ["Rs. 100 stamp paper", "Photo"]),
    ("Ration card No. 5 from the office. Bank passbook", ["Ration card No. 5 from the office", "Bank passbook"]),
    # Duplicates collapse; empty input gives nothing.
    ("Aadhaar card. Aadhaar card.", ["Aadhaar card"]),
    ("", []),
    (None, []),
    ("   ", []),
])
def test_split_documents(text, items):
    assert split_documents(text) == items


@pytest.mark.parametrize("text, items", [
    # Shapes of the three real cases (ngy, famcofg, dsctassgcsccm) that used to lose their number.
    ("Passing certificate of class 12.Date of Birth Certificate",
     ["Passing certificate of class 12", "Date of Birth Certificate"]),
    ("Copy of the Land Deed. Form 1 & Form 14. B. For Lessee: lease deed",
     ["Copy of the Land Deed", "Form 1 & Form 14", "For Lessee: lease deed"]),
    ("Details of members as per Annexure 1.Along with a photo", ["Details of members as per Annexure 1",
                                                                 "Along with a photo"]),
    ("Income certificate in Form 16. Bank passbook", ["Income certificate in Form 16", "Bank passbook"]),
    ("Registration under Section 8. Bank passbook", ["Registration under Section 8", "Bank passbook"]),
    ("Ration card No. 5. Bank passbook", ["Ration card No. 5", "Bank passbook"]),
    # The items still split where they did; only the number moves back onto its item.
    ("Marks card of std 10) Aadhaar card", ["Marks card of std 10", "Aadhaar card"]),
    ("Marks card (std 10) Aadhaar card", ["Marks card (std 10)", "Aadhaar card"]),
])
def test_split_documents_keeps_a_number_that_belongs_to_the_item(text, items):
    assert split_documents(text) == items


@pytest.mark.parametrize("text, items", [
    # Numbered lists still split, glued or spaced, even after a word that can name a number ...
    ("Claim Form1. Death Certificate2. Aadhar Card", ["Claim Form", "Death Certificate", "Aadhar Card"]),
    ("1. Aadhaar card 2. Bank passbook 3. Photo", ["Aadhaar card", "Bank passbook", "Photo"]),
    # ... because 3 continues the list's own 1, 2: "Mobile No" is an item, not "Mobile No 3".
    ("1. Aadhaar card 2. Mobile No 3. Photo", ["Aadhaar card", "Mobile No", "Photo"]),
    ("Caste certificate 1. Income Form 2. Residence proof", ["Caste certificate", "Income Form", "Residence proof"]),
])
def test_split_documents_still_splits_numbered_lists(text, items):
    assert split_documents(text) == items


# ---------------------------------------------------------------------------
# unknown_scheme_name (against the fixture corpus's scheme names)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texts, found", [
    (("I want to apply for the Golden Harvest Yojana.",), "Golden Harvest Yojana"),
    (("Tell me about Old Age Pension Yojana.",), None),                 # a corpus name
    (("Tell me about the Old Age Pention Yojana.",), None),             # a typo still matches (>= 0.82)
    (("Is there a Pradhan Mantri Yojana for me?",), None),              # only words too common to look up
    (("Is there a Farmer Pension Scheme?",), "Farmer Pension Scheme"),  # one name must cover every word
    (("i want the golden harvest yojana",), None),                      # names are found by their capitals
    (("मुझे गोल्डन हार्वेस्ट योजना चाहिए।", "I want the Golden Harvest Yojana."), "Golden Harvest Yojana"),
    ((None, ""), None),
])
def test_unknown_scheme_name(texts, found):
    assert unknown_scheme_name(*texts) == found


# ---------------------------------------------------------------------------
# match_schemes: the POST /match handler
# ---------------------------------------------------------------------------

class FakeRetriever:
    """Returns the fixture schemes it is given, in order, each with its first
    chunk as evidence: the shape retrieval.Retriever.search returns."""

    def __init__(self, corpus, slugs):
        self.corpus, self.slugs, self.queries = corpus, slugs, []

    def search(self, query, k=10, mode="hybrid"):
        self.queries.append((query, k, mode))
        hits = []
        for slug in self.slugs[:k]:
            scheme = self.corpus.scheme(slug)
            hits.append({"slug": slug, "scheme_name": scheme["scheme_name"], "score": 1.0, "state": scheme["state"],
                         "level": scheme["level"], "category": None,
                         "evidence": {"chunk_id": f"{slug}::overview", "section": "overview",
                                      "text": f"overview of {slug}"}})
        return hits


@pytest.fixture
def retriever(corpus, monkeypatch):
    def install(*slugs):
        r = FakeRetriever(corpus, list(slugs))
        monkeypatch.setattr(main, "default_retriever", lambda: r)
        return r
    return install


TEXT = "I am a farmer in Andhra Pradesh. I am 40 years old and I own 2 acres."
UNDERSTOOD = {
    "profile": {**dict.fromkeys(PROFILE_KEYS), "other_facts": [],
                "occupation": "farmer", "state": "Andhra Pradesh", "age": 40, "land_acres": 2},
    "confidence": {"occupation": "high", "state": "high", "age": "high", "land_acres": "high"},
    "evidence": {"occupation": "I am a farmer", "state": "Andhra Pradesh", "age": "I am 40 years old",
                 "land_acres": "I own 2 acres"},
    "clarifying_question": None,
}
EXPLAINED = {"schemes": [{"id": "S1", "relevant_unverified": [], "status": "eligible",
                          "reason": "Your age, land and state meet this scheme's rules.",
                          "citations": [{"chunk_id": "fx-farmer-support::eligibility::001",
                                         "quote": "The applicant must be between 18 and 60 years of age."}]}]}


def test_match_returns_the_frontends_shape(fake_llm, retriever):
    r = retriever("fx-old-age-pension", "fx-farmer-support")
    fake_llm.answer(UNDERSTOOD, EXPLAINED)
    response = match_schemes(MatchRequest(query=TEXT, language="en")).model_dump()

    assert r.queries == [(TEXT, 10, "hybrid")]
    assert response["clarifying_question"] is None and response["notice"] is None
    assert [(p["field"], p["value"]) for p in response["profile_confidence"]] == [
        ("occupation", "farmer"), ("state", "Andhra Pradesh"), ("age", 40), ("land_acres", 2)]

    farmer, pension = response["results"]                 # eligible first, then not_eligible
    assert (farmer["slug"], farmer["status"]) == ("fx-farmer-support", "eligible")
    assert farmer["reason"] == "Your age, land and state meet this scheme's rules. 1 condition of this scheme still to confirm."
    assert farmer["caveats"] == ["The farmer should have a bank account in their name."]
    assert farmer["caveats_verbatim"] == [True]
    assert farmer["matched_clause"] == "The applicant must be between 18 and 60 years of age."
    assert farmer["documents"] == ["Aadhaar Card", "Landholding papers"]
    assert farmer["apply_url"] == farmer["source_url"] == "https://www.myscheme.gov.in/schemes/fx-farmer-support"
    assert farmer["last_updated"] == "2024-03-28"

    assert (pension["status"], pension["reason"]) == ("not_eligible", "This scheme's minimum age is 60; you said 40.")
    assert pension["caveats"] == []
    assert pension["documents"] == ["Age proof", "Income Certificate", "BPL Card"]


def test_match_without_any_provider_still_answers(fake_llm, retriever):
    """Degraded mode: no profile, template reasons, no question."""
    retriever("fx-farmer-support", "fx-bocw-education")
    no_provider = UnderstandError("no provider answered: gemini: exhausted")
    fake_llm.answer(no_provider, no_provider, no_provider)      # understand, explain, phrase_question
    response = match_schemes(MatchRequest(query="I want the Golden Harvest Yojana.", language="en")).model_dump()

    assert response["profile_confidence"] == []
    assert response["clarifying_question"] is None
    assert response["notice"] == ("We couldn't find a scheme called Golden Harvest Yojana. "
                                  "Here are schemes that may fit your situation.")
    assert {x["status"] for x in response["results"]} == {"needs_checking"}
    for result in response["results"]:
        assert result["reason"].startswith("Needs checking: nothing about you could be checked automatically")
    bocw = next(x for x in response["results"] if x["slug"] == "fx-bocw-education")
    assert bocw["requires_dependent_note"] is True
    assert DEPENDENT_NOTE not in bocw["unverified_conditions"]
    assert bocw["unverified_conditions"] == ["The worker must have been registered with the Board for at least one year."]
    assert bocw["unverified_verbatim"] == [True]
    assert bocw["documents"] == ["Registration card", "Bonafide certificate of the child"]


# ---------------------------------------------------------------------------
# The notice in the search's language
# ---------------------------------------------------------------------------

# The notice's English text before it had other languages, character for character.
ENGLISH_NOTICE = ("We couldn't find a scheme called Golden Harvest Yojana. "
                  "Here are schemes that may fit your situation.")
DEVANAGARI, TELUGU = re.compile("[ऀ-ॿ]"), re.compile("[ఀ-౿]")


def test_english_notice_is_unchanged():
    assert scheme_notice("Golden Harvest Yojana", "en") == ENGLISH_NOTICE
    assert NOTICE["en"].replace("{name}", "Golden Harvest Yojana") == ENGLISH_NOTICE


@pytest.mark.parametrize("language, script", [("hi", DEVANAGARI), ("te", TELUGU)])
def test_notice_in_hindi_and_telugu(language, script):
    notice = scheme_notice("Golden Harvest Yojana", language)
    assert notice == NOTICE[language].replace("{name}", "Golden Harvest Yojana")
    assert notice.count("Golden Harvest Yojana") == 1          # the name, as the person wrote it
    assert script.search(notice) and "{name}" not in notice
    assert "We couldn't find" not in notice


@pytest.mark.parametrize("language", ["ta", "bn", "xx", ""])
def test_notice_falls_back_to_english(language):
    assert scheme_notice("Golden Harvest Yojana", language) == ENGLISH_NOTICE


def test_notice_templates_take_the_name_once_and_nothing_else():
    assert set(NOTICE) == {"en", "hi", "te"}
    for template in NOTICE.values():
        assert template.count("{name}") == 1
        assert re.findall(r"[{}]", template.replace("{name}", "")) == []
    # A name with braces in it is shown as written, not read as a template.
    assert scheme_notice("{Odd} Yojana", "hi").startswith("{Odd} Yojana ")


@pytest.mark.parametrize("language, expected", [
    ("en", ENGLISH_NOTICE),
    ("hi", NOTICE["hi"].replace("{name}", "Golden Harvest Yojana")),
    ("te", NOTICE["te"].replace("{name}", "Golden Harvest Yojana")),
    ("ta", ENGLISH_NOTICE),
    ("bn", ENGLISH_NOTICE),
])
def test_match_gives_the_notice_in_the_search_language_and_changes_nothing_else(
        fake_llm, retriever, language, expected):
    """The degraded run from test_match_without_any_provider_still_answers, in
    each language: only the notice and the code-written reasons are in the
    search's language; slugs, statuses and checks are the English run's."""
    retriever("fx-farmer-support", "fx-bocw-education")
    no_provider = UnderstandError("no provider answered: gemini: exhausted")

    def run(lang):
        fake_llm.answer(no_provider, no_provider, no_provider)
        return match_schemes(MatchRequest(query="I want the Golden Harvest Yojana.", language=lang)).model_dump()

    english, response = run("en"), run(language)
    assert response["notice"] == expected
    assert [(r["slug"], r["status"], r["checks"]) for r in response["results"]] == \
           [(r["slug"], r["status"], r["checks"]) for r in english["results"]]


@pytest.mark.parametrize("language", ["hi", "te"])
def test_notice_translations_are_listed_for_review(language):
    review = (Path(__file__).resolve().parents[2] / "docs" / "TRANSLATIONS_REVIEW.md").read_text(encoding="utf-8")
    assert NOTICE[language] in review


def test_match_asks_the_matchers_question_then_the_next_field_after_an_answer(fake_llm, retriever):
    retriever("fx-farmer-support", "fx-bocw-education")
    nearly_empty = {**UNDERSTOOD, "profile": {**dict.fromkeys(PROFILE_KEYS), "other_facts": []},
                    "confidence": {}, "evidence": {}}
    # explain() gets an empty answer twice (then templates); the third call words the question.
    fake_llm.answer(nearly_empty, {"schemes": []}, {"schemes": []}, {"question": "What work do you do?"})
    first = match_schemes(MatchRequest(query="I need help.", language="en"))
    assert first.clarifying_question == "What work do you do?"
    # occupation and state both block rank 1 and rank 2 (score 1.5); the tie goes to the first name.
    assert "what work they do" in fake_llm.prompts[-1]

    assert first.clarifying_field == "occupation"

    # The reply names its field. Occupation isn't numeric, so the reply is appended to the query and only
    # understand() runs again (explain()'s prompt is unchanged, so its answer is cached). The matcher still
    # picks occupation, but it was already asked, so it picks again without it: state, the field tied with it.
    calls = len(fake_llm.prompts)
    fake_llm.answer(nearly_empty, {"question": "Which state do you live in?"})
    second = match_schemes(MatchRequest(query="I need help.", language="en",
                                        answers=[{"field": "occupation", "text": "I sell vegetables"}]))
    assert (second.clarifying_question, second.clarifying_field) == ("Which state do you live in?", "state")
    assert len(fake_llm.prompts) == calls + 2
    assert "I need help. I sell vegetables" in fake_llm.prompts[-2]      # appended to the query
    assert "which state they live in" in fake_llm.prompts[-1]


def test_a_clarification_is_one_answer_with_no_field(fake_llm, retriever):
    """The older `clarification` still works, and counts as a round. It names no field, so a client
    that sends it can be asked the same field again; the frontend sends `answers` instead."""
    retriever("fx-farmer-support", "fx-bocw-education")
    nearly_empty = {**UNDERSTOOD, "profile": {**dict.fromkeys(PROFILE_KEYS), "other_facts": []},
                    "confidence": {}, "evidence": {}}
    fake_llm.answer(nearly_empty, {"schemes": []}, {"schemes": []}, {"question": "What work do you do?"})
    response = match_schemes(MatchRequest(query="I need help.", language="en", clarification="Telangana"))
    assert "I need help. Telangana" in fake_llm.prompts[0]                 # appended, as it always was
    assert (response.clarifying_question, response.clarifying_field) == ("What work do you do?", "occupation")


HECTARE_TEXT = "I am a farmer in Andhra Pradesh. I am 40 years old and I own 2 hectares."
HECTARES = {**UNDERSTOOD, "evidence": {**UNDERSTOOD["evidence"], "land_acres": "I own 2 hectares"}}


@pytest.mark.parametrize("flag", [None, "0", "true", ""])
def test_with_the_unit_guard_off_nothing_changes(fake_llm, retriever, monkeypatch, flag):
    if flag is not None:
        monkeypatch.setenv("UNIT_GUARD", flag)
    monkeypatch.setattr(main.unit_guard, "apply", lambda u: pytest.fail("the unit guard ran with the flag off"))
    retriever("fx-farmer-support")
    fake_llm.answer(HECTARES, EXPLAINED)
    response = match_schemes(MatchRequest(query=HECTARE_TEXT, language="en"))
    # The frozen validator lets "2 hectares" through as 2 acres, and the scheme stays eligible.
    assert ("land_acres", 2) in [(p.field, p.value) for p in response.profile_confidence]
    assert response.results[0].status == "eligible"


def test_with_the_unit_guard_on_a_hectare_figure_is_dropped_and_asked_about(fake_llm, retriever, monkeypatch):
    monkeypatch.setenv("UNIT_GUARD", "1")
    retriever("fx-farmer-support")
    explained = {"schemes": [{"id": "S1", "relevant_unverified": [], "status": "needs_checking",
                              "reason": "Your age and state meet this scheme's rules; your land must still be confirmed.",
                              "citations": [{"chunk_id": "fx-farmer-support::eligibility::002",
                                             "quote": "The farmer must own not more than 5 acres of agricultural land."}]}]}
    fake_llm.answer(HECTARES, explained, {"question": "How many acres of land do you own?"})
    response = match_schemes(MatchRequest(query=HECTARE_TEXT, language="en"))
    assert "land_acres" not in [p.field for p in response.profile_confidence]
    assert response.results[0].status == "needs_checking"         # eligible -> needs_checking, never further
    assert response.clarifying_question == "How many acres of land do you own?"
    assert "how much land they own" in fake_llm.prompts[-1]


def test_the_unit_guard_works_on_a_copy_of_the_cached_understanding(fake_llm, retriever, monkeypatch):
    """understand() returns dicts its cache still holds; the guard must not empty them."""
    monkeypatch.setenv("UNIT_GUARD", "1")
    retriever("fx-farmer-support")
    fake_llm.answer(HECTARES, {"schemes": []}, {"schemes": []}, {"question": "How many acres of land do you own?"})
    match_schemes(MatchRequest(query=HECTARE_TEXT, language="en"))
    assert main.understand(HECTARE_TEXT, "en")["profile"]["land_acres"] == 2      # cached, untouched


@pytest.mark.parametrize("language", ["xx", "EN", "", "english"])
def test_an_unknown_language_is_refused_not_run_in_english(language):
    # It used to run in English; now it is a 422 (test_limits.py checks the HTTP side).
    with pytest.raises(ValueError, match="language must be one of"):
        MatchRequest(query=TEXT, language=language)


@pytest.mark.parametrize("language", main.LANGUAGES)
def test_every_listed_language_is_accepted(language):
    assert MatchRequest(query=TEXT, language=language).language == language


@pytest.mark.parametrize("fields", [{"query": ""}, {"query": "x" * 2001}, {"query": "ok", "clarification": "x" * 2001}])
def test_match_request_limits(fields):
    with pytest.raises(ValueError):
        MatchRequest(**fields)


# ---------------------------------------------------------------------------
# Corrections, and what the person sees about their profile
# ---------------------------------------------------------------------------

@pytest.fixture
def match_spy(monkeypatch):
    """Records what match() receives, and still runs it."""
    seen = {}
    real = main.match

    def spy(profile, facts, hits, confidence=None, evidence=None):
        seen.update(profile=profile, confidence=confidence, evidence=evidence)
        return real(profile, facts, hits, confidence, evidence)

    monkeypatch.setattr(main, "match", spy)
    return seen


@pytest.mark.parametrize("empty", [None, {}])
def test_no_corrections_changes_nothing(fake_llm, retriever, empty):
    r = retriever("fx-old-age-pension", "fx-farmer-support")
    fake_llm.answer(UNDERSTOOD, EXPLAINED)
    before = match_schemes(MatchRequest(query=TEXT, language="en")).model_dump()
    # The same request again, with an empty corrections field: both caches hit, so no LLM call.
    after = match_schemes(MatchRequest(query=TEXT, language="en", corrections=empty)).model_dump()
    assert after == before
    assert r.queries == [(TEXT, 10, "hybrid"), (TEXT, 10, "hybrid")]
    assert len(fake_llm.prompts) == 2


def test_each_field_shows_the_words_it_came_from(fake_llm, retriever):
    retriever("fx-old-age-pension", "fx-farmer-support")
    fake_llm.answer(UNDERSTOOD, EXPLAINED)
    response = match_schemes(MatchRequest(query=TEXT, language="en"))
    assert [(p.field, p.evidence, p.source) for p in response.profile_confidence] == [
        ("occupation", "I am a farmer", "extracted"), ("state", "Andhra Pradesh", "extracted"),
        ("age", "I am 40 years old", "extracted"), ("land_acres", "I own 2 acres", "extracted")]


def test_corrections_reach_the_matcher_and_retrieval(fake_llm, retriever, match_spy):
    r = retriever("fx-farmer-support", "fx-old-age-pension")
    fake_llm.answer(UNDERSTOOD, {"schemes": []}, {"schemes": []}, {"question": "What is your income per year?"})
    response = match_schemes(MatchRequest(query=TEXT, language="en",
                                          corrections={"age": 70, "land_acres": 8, "occupation": " Dairy Farmer "}))

    profile, confidence, evidence = match_spy["profile"], match_spy["confidence"], match_spy["evidence"]
    assert (profile["age"], profile["land_acres"], profile["occupation"]) == (70, 8, "dairy farmer")
    assert all(confidence[k] == "high" and evidence[k] == CORRECTED_EVIDENCE
               for k in ("age", "land_acres", "occupation"))
    assert evidence["state"] == "Andhra Pradesh"                       # untouched fields keep their words
    # The occupation changed, so retrieval gets a line naming the corrected profile.
    assert r.queries == [(f"{TEXT} State: Andhra Pradesh. Occupation: dairy farmer.", 10, "hybrid")]

    shown = {p.field: p for p in response.profile_confidence}
    assert (shown["age"].value, shown["age"].source, shown["age"].evidence) == (70, "corrected", None)
    assert (shown["state"].source, shown["state"].evidence) == ("extracted", "Andhra Pradesh")
    assert next(x for x in response.results if x.slug == "fx-farmer-support").status == "not_eligible"
    assert main.understand(TEXT, "en")["profile"]["age"] == 40          # the cached understanding is untouched


def test_a_correction_that_leaves_state_and_occupation_alone_leaves_retrieval_alone(fake_llm, retriever):
    r = retriever("fx-old-age-pension", "fx-farmer-support")
    fake_llm.answer(UNDERSTOOD, {"schemes": []}, {"schemes": []})
    match_schemes(MatchRequest(query=TEXT, language="en", corrections={"land_acres": 3, "state": "andhra pradesh"}))
    assert r.queries == [(TEXT, 10, "hybrid")]                          # land; state only confirmed


def test_a_removed_field_is_shown_as_removed_and_is_unknown_to_the_matcher(fake_llm, retriever, match_spy):
    retriever("fx-farmer-support", "fx-old-age-pension")
    fake_llm.answer(UNDERSTOOD, {"schemes": []}, {"schemes": []}, {"question": "How old are you?"})
    response = match_schemes(MatchRequest(query=TEXT, language="en", corrections={"age": None}))
    assert match_spy["profile"]["age"] is None and "age" not in match_spy["confidence"]
    removed = next(p for p in response.profile_confidence if p.field == "age")
    assert (removed.value, removed.confidence, removed.evidence, removed.source) == (None, None, None, "corrected")
    assert next(x for x in response.results if x.slug == "fx-farmer-support").status == "needs_checking"
    assert response.clarifying_question == "How old are you?"


def test_a_correction_restores_a_field_the_unit_guard_dropped(fake_llm, retriever, monkeypatch):
    monkeypatch.setenv("UNIT_GUARD", "1")
    retriever("fx-farmer-support")
    fake_llm.answer(HECTARES, EXPLAINED)
    response = match_schemes(MatchRequest(query=HECTARE_TEXT, language="en", corrections={"land_acres": 4.9}))
    land = next(p for p in response.profile_confidence if p.field == "land_acres")
    assert (land.value, land.source) == (4.9, "corrected")
    assert response.results[0].status == "eligible"


def test_words_from_the_translation_are_not_shown_as_the_persons_own(fake_llm, retriever):
    text = "मैं आंध्र प्रदेश का किसान हूँ। मेरे पास 2 एकड़ ज़मीन है।"
    hindi = {"search_query_en": "I am a farmer from Andhra Pradesh. I have 2 acres of land.",
             "profile": {**dict.fromkeys(PROFILE_KEYS), "other_facts": [],
                         "occupation": "farmer", "state": "Andhra Pradesh", "land_acres": 2},
             "confidence": {"occupation": "high", "state": "high", "land_acres": "high"},
             "evidence": {"occupation": "किसान", "state": "आंध्र प्रदेश", "land_acres": "I have 2 acres of land"},
             "clarifying_question": None}
    retriever("fx-farmer-support")
    fake_llm.answer(hindi, {"schemes": []}, {"schemes": []}, {"question": "आपकी उम्र क्या है?"})
    response = match_schemes(MatchRequest(query=text, language="hi"))
    shown = {p.field: p.evidence for p in response.profile_confidence}
    assert shown == {"occupation": "किसान", "state": "आंध्र प्रदेश", "land_acres": None}


@pytest.mark.parametrize("bad", [{"age": "45"}, {"age": True}, {"family": "two kids"}, {"state": "Atlantis"},
                                 {"age": 200}, ["age"]])
def test_invalid_corrections_are_a_422(bad):
    response = TestClient(main.app).post("/match", json={"query": TEXT, "language": "en", "corrections": bad})
    assert response.status_code == 422


def test_a_removal_that_could_add_decisiveness_is_a_422(fake_llm):
    text = "I am a student in class 10 at a college."
    student = {"profile": {**dict.fromkeys(PROFILE_KEYS), "other_facts": [],
                           "education_class": 10, "education_stage": "undergraduate"},
               "confidence": {"education_class": "high", "education_stage": "high"},
               "evidence": {"education_class": "class 10", "education_stage": "college"},
               "clarifying_question": None}
    fake_llm.answer(student)
    response = TestClient(main.app).post("/match", json={"query": text, "corrections": {"education_stage": None}})
    assert response.status_code == 422
    assert "education_stage can't be removed" in response.json()["detail"]
