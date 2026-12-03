"""POST /match's follow-up rounds: up to three questions, never the same
field twice, and parsed answers reaching the matcher as corrections.

understand(), match(), explain() and phrase_question() are stubbed, so each
test chooses what is understood and which field the matcher would ask about.
The real select_clarifying_field() picks from the stubbed matches, and the
real corrections and answers code runs.
"""
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import main
from app.corrections import CORRECTED_EVIDENCE
from app.main import MatchRequest, match_schemes
from app.matcher import NOTHING_ABOUT_YOU
from app.understand import PROFILE_KEYS

# The matcher's condition name for a profile field, where they differ.
CONDITION_FIELD = {"annual_income_inr": "income", "land_acres": "land", "caste_category": "category",
                   "disability_percent": "category", "is_minority": "category"}
NO_RECORD = "no constraint record (no eligibility text)"


class Pipeline:
    """The stubs, and what each one was given."""

    def __init__(self, monkeypatch, corpus):
        self.corpus = corpus
        self.fallback_question = None            # understand()'s own question
        self.extracted = {}                      # profile fields understand() returns
        self.blocking = ["age"]                  # fields the matcher says block, best first
        self.still_blocking = set()              # ...and keep blocking ("refine") once filled in
        self.lower = []                          # (slug, fields) blocked at ranks 2, 3, ...
        self.texts, self.profiles, self.phrased, self.explained = [], [], [], []
        monkeypatch.setattr(main, "understand", self.understand)
        monkeypatch.setattr(main, "match", self.match)
        monkeypatch.setattr(main, "explain", self.explain)
        monkeypatch.setattr(main, "phrase_question", self.phrase_question)
        monkeypatch.setattr(main, "default_retriever", lambda: self)

    def understand(self, text, language):
        self.texts.append(text)
        profile = {**dict.fromkeys(PROFILE_KEYS), "other_facts": [], **self.extracted}
        return {"search_query_en": text, "profile": profile, "confidence": {k: "high" for k in self.extracted},
                "evidence": {k: k for k in self.extracted}, "clarifying_question": self.fallback_question,
                "status": "ok"}

    def search(self, query, k=10, mode="hybrid"):
        return [{"slug": "fx-farmer-support", "evidence": {"text": "overview"}}]

    def match(self, profile, facts, hits, confidence=None, evidence=None):
        self.profiles.append({"profile": dict(profile), "confidence": dict(confidence or {}),
                              "evidence": dict(evidence or {})})
        def blocks(fields):
            return {f: "missing" if profile.get(f) is None else "refine"
                    for f in fields if profile.get(f) is None or f in self.still_blocking}

        def condition(f, kind):
            return {"field": CONDITION_FIELD.get(f, f), "result": "unknown" if kind else "pass", "decisive": True,
                    "constraint": None, "profile_value": profile.get(f), "confidence": (confidence or {}).get(f),
                    "source_span": None, "note": None, "ask_field": f if kind else None, "ask_kind": kind,
                    "gate": False}

        def result(rank, slug, fields):
            """Shaped as matcher.evaluate_scheme's: a decisive unknown for
            each field that blocks and a pass for each that no longer does,
            with the status the matcher's rules give them. With no fields,
            the shape of a scheme with no constraint record."""
            blocking = blocks(fields)
            out = {"rank": rank, "slug": slug, "scheme_name": slug, "level": "state", "state": None,
                   "conditions": [condition(f, blocking.get(f)) for f in fields], "unverified_conditions": [],
                   "own_conditions": [], "residual_touches": [], "to_confirm": [], "preferences": [],
                   "blocking_fields": blocking, "note": None}
            if not fields:
                return {**out, "status": "needs_checking", "reason": NO_RECORD, "note": NO_RECORD}
            if blocking:
                return {**out, "status": "needs_checking", "reason": "could not check: " + ", ".join(blocking)}
            if all(f == "state" for f in fields):                  # person_level_pass
                return {**out, "status": "needs_checking", "reason": NOTHING_ABOUT_YOU}
            return {**out, "status": "eligible", "reason": "every checked condition passes"}

        top = [("fx-farmer-support", self.blocking), *self.lower]
        return [result(rank, slug, fields) for rank, (slug, fields) in enumerate(top, 1)]

    def explain(self, profile, facts, matched, language):
        self.explained.append(matched)
        return {"language": language, "schemes": [], "_meta": None}

    def phrase_question(self, field, language, refine=False):
        self.phrased.append((field, language, refine))
        return f"Question about {field}?"


@pytest.fixture
def pipeline(monkeypatch, corpus):
    return Pipeline(monkeypatch, corpus)


def ask(answers=None, **request):
    return match_schemes(MatchRequest(query="I need help.", language="en", answers=answers, **request))


# ---------------------------------------------------------------------------
# Rounds
# ---------------------------------------------------------------------------

def test_the_first_round_can_ask_understands_own_question(pipeline):
    pipeline.fallback_question = "What would help most?"
    response = ask()
    assert (response.clarifying_question, response.clarifying_field) == ("What would help most?", None)
    assert pipeline.phrased == []


def test_understands_own_question_is_only_for_the_first_round(pipeline):
    pipeline.fallback_question = "What would help most?"
    response = ask([{"field": None, "text": "I am a farmer"}])
    assert (response.clarifying_question, response.clarifying_field) == ("Question about age?", "age")


def test_a_field_is_never_asked_twice(pipeline):
    pipeline.blocking = ["age", "state"]
    first = ask()
    assert first.clarifying_field == "age"
    # The reply doesn't parse, so age is still missing and still the matcher's
    # first pick: the next field that blocks is asked instead.
    second = ask([{"field": "age", "text": "I don't know"}])
    assert (second.clarifying_question, second.clarifying_field) == ("Question about state?", "state")
    # Both asked and both still blocking: nothing left to ask.
    third = ask([{"field": "age", "text": "I don't know"}, {"field": "state", "text": "not sure"}])
    assert (third.clarifying_question, third.clarifying_field) == (None, None)
    assert pipeline.phrased == [("age", "en", False), ("state", "en", False)]


def test_income_asked_and_still_blocking_makes_way_for_the_next_field(pipeline):
    pipeline.blocking = ["annual_income_inr", "occupation"]
    pipeline.still_blocking = {"annual_income_inr"}          # a bare amount: basis still unknown
    response = ask([{"field": "annual_income_inr", "text": "1.5 lakh"}])
    assert response.clarifying_field == "occupation"
    assert pipeline.phrased == [("occupation", "en", False)]
    # The pick ran on a copy: the matches the results are built from still list income.
    assert pipeline.explained[-1][0]["blocking_fields"] == {"annual_income_inr": "refine",
                                                             "occupation": "missing"}


def test_the_next_field_keeps_the_matchers_minimum_score(pipeline):
    pipeline.blocking = ["annual_income_inr"]
    pipeline.still_blocking = {"annual_income_inr"}
    # state blocks only the third scheme: weight 1/3, under the 0.5 minimum.
    pipeline.lower = [("fx-girl-scholarship", []), ("fx-old-age-pension", ["state"])]
    response = ask([{"field": "annual_income_inr", "text": "1.5 lakh"}])
    assert (response.clarifying_question, response.clarifying_field) == (None, None)
    assert pipeline.phrased == []
    # At 1/2 it is enough.
    pipeline.lower = [("fx-girl-scholarship", ["state"])]
    assert ask([{"field": "annual_income_inr", "text": "1.5 lakh"}]).clarifying_field == "state"


def test_the_next_field_is_phrased_by_its_own_kind(pipeline):
    pipeline.blocking = ["age", "occupation"]
    pipeline.still_blocking = {"age", "occupation"}
    pipeline.extracted = {"occupation": "labourer"}
    ask([{"field": "age", "text": "52"}])
    assert pipeline.phrased == [("occupation", "en", True)]       # filled but unusable: a refinement


def test_the_next_field_still_counts_towards_three_rounds(pipeline):
    pipeline.blocking = ["age", "state", "occupation", "gender"]
    replies = [{"field": f, "text": "not sure"} for f in ("age", "state", "occupation")]
    # Ties go to the first field alphabetically, as in select_clarifying_field().
    assert ask(replies[:2]).clarifying_field == "gender"
    assert ask(replies).clarifying_field is None                       # the third answer was the last


def test_unasked_matches_is_a_copy_without_the_asked_fields():
    matched = [{"rank": 1, "slug": "a", "blocking_fields": {"age": "missing", "state": "refine"}, "conditions": [{}]},
               {"rank": 2, "slug": "b", "blocking_fields": {"age": "missing"}, "conditions": []}]
    before = repr(matched)
    unasked = main.unasked_matches(matched, {"age"})
    assert [r["blocking_fields"] for r in unasked] == [{"state": "refine"}, {}]
    assert repr(matched) == before
    assert unasked[0]["conditions"] is not matched[0]["conditions"]


def test_there_are_at_most_three_rounds(pipeline):
    pipeline.blocking = ["caste_category"]
    replies = [{"field": "age", "text": "52"}, {"field": "state", "text": "Telangana"},
               {"field": "occupation", "text": "weaver"}]
    assert ask(replies[:2]).clarifying_field == "caste_category"         # round 3 still asks
    response = ask(replies)                                              # after the third answer: no more
    assert (response.clarifying_question, response.clarifying_field) == (None, None)


def test_a_fourth_answer_is_a_422(pipeline):
    four = [{"field": f, "text": "x"} for f in ("age", "state", "occupation", "gender")]
    with pytest.raises(ValidationError, match="at most 3 answers"):
        MatchRequest(query="I need help.", answers=four)
    with pytest.raises(ValidationError, match="at most 3 answers"):              # a clarification counts
        MatchRequest(query="I need help.", answers=four[:3], clarification="and this")
    response = TestClient(main.app).post("/match", json={"query": "I need help.", "answers": four})
    assert response.status_code == 422


@pytest.mark.parametrize("answer", [{"field": "salary", "text": "52"}, {"field": "age", "text": "   "},
                                    {"field": "age"}])
def test_a_malformed_answer_is_a_422(answer):
    response = TestClient(main.app).post("/match", json={"query": "I need help.", "answers": [answer]})
    assert response.status_code == 422


def test_a_refine_pick_is_phrased_as_a_refinement(pipeline, monkeypatch):
    monkeypatch.setattr(main, "select_clarifying_field",
                        lambda matched, top: {"field": "occupation", "kind": "refine"})
    response = ask()
    assert response.clarifying_field == "occupation"
    assert pipeline.phrased == [("occupation", "en", True)]


def test_no_answers_and_an_empty_list_are_the_same_request(pipeline):
    assert ask(None).model_dump() == ask([]).model_dump()
    assert pipeline.texts == ["I need help.", "I need help."]


# ---------------------------------------------------------------------------
# Answers reaching the matcher
# ---------------------------------------------------------------------------

def test_a_numeric_reply_reaches_the_matcher_as_a_correction(pipeline):
    pipeline.blocking = ["age", "annual_income_inr", "state"]
    ask([{"field": "age", "text": "52 years"}, {"field": "annual_income_inr", "text": "1.5 lakh"}])
    seen = pipeline.profiles[-1]
    assert (seen["profile"]["age"], seen["confidence"]["age"], seen["evidence"]["age"]) == (52, "high", "52 years")
    assert (seen["profile"]["annual_income_inr"], seen["evidence"]["annual_income_inr"]) == (150000, "1.5 lakh")
    assert pipeline.texts[-1] == "I need help."              # parsed replies are not appended to the text


def test_every_other_reply_is_appended_to_the_description_in_order(pipeline):
    ask([{"field": "state", "text": "Telangana"}, {"field": "age", "text": "52 or 53"},
         {"field": None, "text": "I have a BPL card"}])
    assert pipeline.texts[-1] == "I need help. Telangana 52 or 53 I have a BPL card"
    assert pipeline.profiles[-1]["profile"]["age"] is None   # two numbers: not read as age


def test_a_clarification_is_appended_after_the_answers(pipeline):
    ask([{"field": "state", "text": "Telangana"}], clarification="and I am a widow")
    assert pipeline.texts[-1] == "I need help. Telangana and I am a widow"


def test_an_explicit_correction_wins_over_a_parsed_reply(pipeline):
    ask([{"field": "age", "text": "52"}], corrections={"age": 60})
    seen = pipeline.profiles[-1]
    assert (seen["profile"]["age"], seen["evidence"]["age"]) == (60, CORRECTED_EVIDENCE)


def test_a_parsed_reply_is_listed_as_something_the_person_told_us(pipeline):
    response = ask([{"field": "age", "text": "52"}])
    age = next(p for p in response.profile_confidence if p.field == "age")
    assert (age.value, age.source, age.evidence) == (52, "corrected", None)


def test_the_corrections_refusal_rules_apply_with_answers(pipeline):
    pipeline.extracted = {"education_class": 10, "education_stage": "undergraduate"}
    with pytest.raises(main.HTTPException) as e:
        ask([{"field": "age", "text": "52"}], corrections={"education_stage": None})
    assert e.value.status_code == 422
