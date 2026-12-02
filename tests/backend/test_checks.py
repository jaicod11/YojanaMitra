"""Result.checks: each scheme's typed conditions, for the card's "How we
checked this". Display only.

understand(), retrieval, explain() and phrase_question() are stubbed; the
real matcher, postprocess and response code runs on the fixture schemes. No
LLM, no model, nothing under data/.
"""
import pytest

from app import main
from app.main import MatchRequest, match_schemes, rule_quote, scheme_checks
from app.understand import PROFILE_KEYS


class Stubs:
    def __init__(self, monkeypatch, slugs, **extracted):
        self.slugs = slugs
        profile = {**dict.fromkeys(PROFILE_KEYS), "other_facts": [], **{k: v for k, (v, _) in extracted.items()}}
        self.understood = {"search_query_en": "query", "profile": profile,
                           "confidence": {k: "high" for k in extracted},
                           "evidence": {k: e for k, (_, e) in extracted.items()},
                           "clarifying_question": None, "status": "ok"}
        self.matched = []
        monkeypatch.setattr(main, "understand", lambda text, language: self.understood)
        monkeypatch.setattr(main, "default_retriever", lambda: self)
        monkeypatch.setattr(main, "explain", self.explain)
        monkeypatch.setattr(main, "phrase_question", lambda field, language, refine=False: f"About {field}?")

    def search(self, query, k=10, mode="hybrid"):
        return [{"slug": slug, "evidence": {"text": "overview"}} for slug in self.slugs]

    def explain(self, profile, facts, matched, language):
        self.matched.append(matched)
        return {"language": language, "schemes": [], "_meta": None}


def ask():
    return match_schemes(MatchRequest(query="I am 70. Our family income is 1.5 lakh a year.", language="en"))


@pytest.fixture
def pension(monkeypatch):
    """fx-old-age-pension (central; age 60+, family income up to 1,00,000,
    BPL, not already getting a pension) for a 70-year-old whose family earns
    1.5 lakh and who said nothing about BPL."""
    return Stubs(monkeypatch, ["fx-old-age-pension"], age=(70, "I am 70"),
                 annual_income_inr=(150000, "Our family income is 1.5 lakh a year"))


def by_field(result):
    return {c.field: c for c in result.checks}


def test_every_typed_condition_is_a_check_fails_then_passes_then_unknowns(pension):
    result = ask().results[0]
    assert result.status == "not_eligible"
    assert [(c.field, c.outcome) for c in result.checks] == [
        ("income", "fail"),
        ("age", "pass"), ("state", "pass"),
        ("bpl_household", "unknown"), ("not_availing_other_scheme", "unknown"),
    ]


def test_a_check_carries_the_persons_value_and_the_schemes_own_words(pension):
    checks = by_field(ask().results[0])
    income = checks["income"]
    assert (income.your_value, income.rule_text, income.rule_verbatim, income.decisive) == (
        150000, "The annual family income must not exceed Rs. 1,00,000.", True, True)
    assert (checks["age"].your_value, checks["age"].rule_text) == (70, "The applicant must be 60 years of age or above.")
    assert checks["bpl_household"].your_value is None                         # not given


def test_a_check_with_no_rule_text_says_so(pension):
    state = by_field(ask().results[0])["state"]          # a central scheme: from its level, not a sentence
    assert (state.outcome, state.rule_text, state.rule_verbatim) == ("pass", None, False)


def test_a_condition_that_cannot_decide_alone_is_marked(pension):
    checks = by_field(ask().results[0])
    assert checks["not_availing_other_scheme"].decisive is False
    assert all(c.decisive for f, c in checks.items() if f != "not_availing_other_scheme")


@pytest.mark.synthetic_matches                   # the second answer has its checks switched off
def test_checks_leave_every_other_field_unchanged(pension, monkeypatch):
    with_checks = ask().model_dump()
    matched = pension.matched[-1]
    monkeypatch.setattr(main, "scheme_checks", lambda conditions, scheme_text: [])
    without = ask().model_dump()
    assert [r.pop("checks") for r in without["results"]] == [[]]
    assert with_checks["results"][0].pop("checks")
    assert with_checks == without
    assert pension.matched[-1] == matched                # the matcher's conditions were only read


def test_a_scheme_with_no_constraint_record_has_only_the_row_that_says_so(monkeypatch):
    Stubs(monkeypatch, ["fx-failed"])
    result = ask().results[0]
    assert result.status == "needs_checking"
    assert [(c.field, c.outcome, c.decisive) for c in result.checks] == [("no_checkable_rules", "unknown", True)]


def test_checks_are_in_the_json_response(pension):
    from fastapi.testclient import TestClient
    body = TestClient(main.app).post("/match", json={"query": "I am 70.", "language": "en"}).json()
    first = body["results"][0]["checks"][0]
    assert set(first) == {"field", "outcome", "your_value", "rule_text", "rule_verbatim", "decisive"}
    assert first["outcome"] == "fail"


# ---------------------------------------------------------------------------
# The rule's words
# ---------------------------------------------------------------------------

TEXT = ["The family must hold a BPL card.  Only BPL households\nmay apply. Residents of Telangana only."]


@pytest.mark.parametrize("span, expected", [
    (None, (None, False)),
    ("  ", (None, False)),
    ("The family must hold a BPL card.", ("The family must hold a BPL card.", True)),
    ("Only BPL households may apply.", ("Only BPL households may apply.", True)),        # whitespace evened out
    ("The family must hold a ration card.", ("The family must hold a ration card.", False)),
    # A list the matcher joined: checked part by part, shown joined with " … ".
    ("The family must hold a BPL card. | Only BPL households may apply.",
     ("The family must hold a BPL card. … Only BPL households may apply.", True)),
    ("The family must hold a BPL card. | Applicants must be farmers.",
     ("The family must hold a BPL card. … Applicants must be farmers.", False)),
])
def test_rule_quote(span, expected):
    assert rule_quote(span, TEXT) == expected


def test_a_joined_rule_from_a_real_record(corpus, monkeypatch):
    corpus.add_scheme("fx-bpl-list", name="BPL List Scheme", eligibility_text=TEXT[0],
                      constraints={"bpl_household": True},
                      provenance={"bpl_household": ["The family must hold a BPL card.",
                                                    "Only BPL households may apply."]})
    Stubs(monkeypatch, ["fx-bpl-list"], bpl_household=(True, "I have a BPL card"))
    bpl = by_field(ask().results[0])["bpl_household"]
    assert (bpl.outcome, bpl.rule_verbatim) == ("pass", True)
    assert bpl.rule_text == "The family must hold a BPL card. … Only BPL households may apply."


def test_scheme_checks_keeps_the_matchers_order_within_each_outcome():
    conditions = [{"field": f, "result": r, "profile_value": None, "source_span": None, "decisive": True}
                  for f, r in [("a", "unknown"), ("b", "pass"), ("c", "fail"), ("d", "pass"), ("e", "fail")]]
    assert [c.field for c in scheme_checks(conditions, [""])] == ["c", "e", "b", "d", "a"]
