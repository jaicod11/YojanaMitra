"""The income basis a follow-up answer states, from the clarify panel's two
choices to the matcher's income check.

The words each choice puts into the answer come from
frontend/src/lib/income-basis.json, the file the panel imports, so these
tests check the words the page really sends. The real answers, corrections
and (frozen) matcher code runs on the fixture scheme fx-old-age-pension
(family income cap 1,00,000) and on an individual-cap scheme added here. No
LLM, no model, nothing under data/.
"""
import json
from pathlib import Path

import pytest

from app import answers, corrections, main
from app.main import MatchRequest, match_schemes
from app.matcher import RULES, _Context, evaluate_scheme, income_basis
from app.understand import PROFILE_KEYS

CHOICES_FILE = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "income-basis.json"
CHOICES = json.loads(CHOICES_FILE.read_text(encoding="utf-8"))["languages"]

FAMILY_CAP = "fx-old-age-pension"                 # 1,00,000, family basis
# Amounts over and under 1,00,000 in each language's own digits and units.
AMOUNTS = {
    "en": {"over": ("1.5 lakh", 150000), "under": ("80,000", 80000)},
    "hi": {"over": ("१.५ लाख", 150000), "under": ("८०,०००", 80000)},
    "te": {"over": ("1.5 లక్షలు", 150000), "under": ("౮౦,౦౦౦", 80000)},
}
LANGUAGES = sorted(CHOICES)


def reply(language, basis, side):
    """The answer the panel sends after the person picks `basis` and types an amount."""
    amount, _ = AMOUNTS[language][side]
    return f"{CHOICES[language][basis]['words']} {amount}" if basis else amount


@pytest.fixture
def individual_cap(corpus):
    return corpus.add_scheme("fx-individual-cap", name="Individual Income Cap Scheme",
                             constraints={"income": {"max_annual_inr": 100000, "basis": "individual"}})


def understood(**fields):
    """A 70-year-old with a BPL card, which every other typed condition of
    fx-old-age-pension needs, plus the given fields as understand() read them."""
    extracted = {"age": 70, "bpl_household": True, **{k: v for k, (v, _) in fields.items()}}
    profile = {**dict.fromkeys(PROFILE_KEYS), "other_facts": [], **extracted}
    return {"profile": profile, "confidence": {k: "high" for k in extracted},
            "evidence": {"age": "I am 70", "bpl_household": "BPL card", **{k: e for k, (_, e) in fields.items()}}}


def after_reply(text, slug=FAMILY_CAP, u=None):
    """(the scheme's result, its income condition) once `text` is the
    answer to the income question: answers.split, corrections.apply, match."""
    found, evidence, appended, _ = answers.split([{"field": "annual_income_inr", "text": text}])
    assert appended == [], f"{text!r} did not parse as an income"
    u, _ = corrections.apply(u or understood(), found, evidence)
    r = evaluate_scheme(slug, _Context(u["profile"], [], u["confidence"], u["evidence"], frozenset(RULES)))
    income = [c for c in r["conditions"] if c["field"] == "income"]
    assert len(income) == 1
    return r, income[0]


# ---------------------------------------------------------------------------
# The words themselves
# ---------------------------------------------------------------------------

def test_every_ui_language_has_both_choices():
    assert LANGUAGES == ["en", "hi", "te"]
    for language in LANGUAGES:
        assert set(CHOICES[language]) == {"legend", "family", "individual"}


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("basis", ["family", "individual"])
@pytest.mark.parametrize("side", ["over", "under"])
def test_each_choice_is_read_as_its_basis_and_the_amount_still_parses(language, basis, side):
    text = reply(language, basis, side)
    assert income_basis(text) == basis
    assert answers.parse("annual_income_inr", text) == AMOUNTS[language][side][1]


@pytest.mark.parametrize("text", ["my own income 1.5 lakh", "मेरी अपनी आय 1.5 लाख", "నా సొంత ఆదాయం 1.5 లక్ష",
                                  "నా ఒక్కరి ఆదాయం 1.5 లక్ష", "हमारी आय 1.5 लाख", "మా ఆదాయం 1.5 లక్ష"])
def test_the_forms_the_basis_reader_misses_are_not_used(text):
    """Why the words are the plain forms: matcher.py reads none of these."""
    assert income_basis(text) is None
    for language in LANGUAGES:
        assert not text.startswith(CHOICES[language]["family"]["words"])
        assert not text.startswith(CHOICES[language]["individual"]["words"])


# ---------------------------------------------------------------------------
# A family cap (fx-old-age-pension)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("language", LANGUAGES)
def test_a_family_income_over_a_family_cap_fails(language):
    r, income = after_reply(reply(language, "family", "over"))
    assert income["result"] == "fail"
    assert r["status"] == "not_eligible"


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_family_income_under_a_family_cap_passes(language):
    r, income = after_reply(reply(language, "family", "under"))
    assert income["result"] == "pass"
    assert "annual_income_inr" not in r["blocking_fields"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_an_own_income_over_a_family_cap_fails(language):
    """The matcher's rule: one person's income alone already over a family cap."""
    r, income = after_reply(reply(language, "individual", "over"))
    assert income["result"] == "fail"
    assert r["status"] == "not_eligible"


@pytest.mark.parametrize("language", LANGUAGES)
def test_an_own_income_under_a_family_cap_stays_unknown_and_is_not_asked_again(language):
    """The matcher's rule: one person's income doesn't bound the family's. The
    basis is known, so there is nothing more to ask about income."""
    r, income = after_reply(reply(language, "individual", "under"))
    assert (income["result"], income["ask_field"]) == ("unknown", None)
    assert "annual_income_inr" not in r["blocking_fields"]
    assert r["status"] != "not_eligible"


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("side", ["over", "under"])
def test_a_bare_amount_stays_unknown(language, side):
    r, income = after_reply(reply(language, None, side))
    assert (income["result"], income["ask_field"], income["ask_kind"]) == ("unknown", "annual_income_inr", "refine")
    assert r["blocking_fields"] == {"annual_income_inr": "refine"}
    assert r["status"] != "not_eligible"


# ---------------------------------------------------------------------------
# An individual cap
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("side, result", [("under", "pass"), ("over", "fail")])
def test_an_own_income_against_an_individual_cap(individual_cap, side, result):
    _, income = after_reply(reply("en", "individual", side), slug=individual_cap)
    assert income["result"] == result


@pytest.mark.parametrize("side, result, ask", [("under", "pass", None), ("over", "unknown", None)])
def test_a_family_income_against_an_individual_cap(individual_cap, side, result, ask):
    """Under: a family figure bounds each member's. Over: the bases don't line up."""
    _, income = after_reply(reply("en", "family", side), slug=individual_cap)
    assert (income["result"], income["ask_field"]) == (result, ask)


# ---------------------------------------------------------------------------
# The same amount understand() already read
# ---------------------------------------------------------------------------

def test_a_reply_that_repeats_the_amount_with_a_basis_still_decides():
    """The income question is a refinement when understand read the amount but
    no basis. The reply repeats the amount, so it confirms the value; its
    words still reach the matcher."""
    u = understood(annual_income_inr=(150000, "income is 1.5 lakh"))
    r, income = after_reply("family income 1.5 lakh", u=u)
    assert income["result"] == "fail"
    assert r["status"] == "not_eligible"


def test_a_bare_reply_keeps_the_basis_the_description_gave():
    u = understood(annual_income_inr=(80000, "our family earns 80,000"))
    _, income = after_reply("80,000", u=u)
    assert income["result"] == "pass"


# ---------------------------------------------------------------------------
# Through POST /match
# ---------------------------------------------------------------------------

class Stubs:
    """understand(), retrieval, explain() and phrase_question() stubbed; the
    real answers, corrections, matcher and postprocess code runs."""

    def __init__(self, monkeypatch, slug, extracted):
        self.slug, self.extracted, self.phrased = slug, extracted, []
        monkeypatch.setattr(main, "understand", lambda text, language: {
            **understood(**self.extracted), "search_query_en": text, "clarifying_question": None, "status": "ok"})
        monkeypatch.setattr(main, "default_retriever", lambda: self)
        monkeypatch.setattr(main, "explain", lambda profile, facts, matched, language:
                            {"language": language, "schemes": [], "_meta": None})
        monkeypatch.setattr(main, "phrase_question", self.phrase_question)

    def search(self, query, k=10, mode="hybrid"):
        return [{"slug": self.slug, "evidence": {"text": "overview"}}]

    def phrase_question(self, field, language, refine=False):
        self.phrased.append((field, refine))
        return f"Question about {field}?"


def post(answers_=None):
    return match_schemes(MatchRequest(query="I am 70 and have a BPL card.", language="en", answers=answers_))


def test_through_match_a_family_reply_over_the_cap_rules_the_scheme_out(monkeypatch):
    stubs = Stubs(monkeypatch, FAMILY_CAP, {"annual_income_inr": (150000, "income is 1.5 lakh")})
    first = post()
    assert first.clarifying_field == "annual_income_inr"            # basis unknown: asked as a refinement
    assert first.results[0].status != "not_eligible"
    second = post([{"field": "annual_income_inr", "text": "family income 1.5 lakh"}])
    assert second.results[0].status == "not_eligible"
    assert stubs.phrased == [("annual_income_inr", True)]


def test_through_match_a_bare_reply_leaves_the_scheme_to_check(monkeypatch):
    Stubs(monkeypatch, FAMILY_CAP, {})
    response = post([{"field": "annual_income_inr", "text": "1.5 lakh"}])
    assert response.results[0].status == "needs_checking"
    assert response.clarifying_field is None                   # income was asked; nothing else blocks
