"""main: split_documents, unknown_scheme_name, and POST /match's handler run
end to end on the fixtures, with a fake retriever and the fake provider."""
import pytest

from app import main
from app.main import DEPENDENT_NOTE, MatchRequest, match_schemes, split_documents, unknown_scheme_name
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


def test_match_asks_the_matchers_question_and_not_again_after_an_answer(fake_llm, retriever):
    retriever("fx-farmer-support", "fx-bocw-education")
    nearly_empty = {**UNDERSTOOD, "profile": {**dict.fromkeys(PROFILE_KEYS), "other_facts": []},
                    "confidence": {}, "evidence": {}}
    # explain() gets an empty answer twice (then templates); the third call words the question.
    fake_llm.answer(nearly_empty, {"schemes": []}, {"schemes": []}, {"question": "What work do you do?"})
    first = match_schemes(MatchRequest(query="I need help.", language="en"))
    assert first.clarifying_question == "What work do you do?"
    # occupation and state both block rank 1 and rank 2 (score 1.5); the tie goes to the first name.
    assert "what work they do" in fake_llm.prompts[-1]

    # Only understand() is called again: explain()'s prompt is unchanged (the profile is still empty), so its
    # answer comes from the generate cache, and no question is asked once the person has answered one.
    calls = len(fake_llm.prompts)
    fake_llm.answer(nearly_empty)
    second = match_schemes(MatchRequest(query="I need help.", language="en", clarification="Telangana"))
    assert second.clarifying_question is None
    assert len(fake_llm.prompts) == calls + 1
    assert "I need help. Telangana" in fake_llm.prompts[-1]      # the answer is appended to the query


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


def test_an_unknown_language_falls_back_to_english(fake_llm, retriever):
    retriever("fx-farmer-support")
    fake_llm.answer(UNDERSTOOD, EXPLAINED)
    match_schemes(MatchRequest(query=TEXT, language="xx"))
    assert "The person wrote in English:" in fake_llm.prompts[0]


@pytest.mark.parametrize("fields", [{"query": ""}, {"query": "x" * 2001}, {"query": "ok", "clarification": "x" * 2001}])
def test_match_request_limits(fields):
    with pytest.raises(ValueError):
        MatchRequest(**fields)
