"""The row "How we checked this" adds when a scheme needs checking but none of
its typed conditions says why (main.status_check), and the invariant it
keeps (main.status_unexplained): a needs_checking card always has a decisive
row that didn't pass, and a not_eligible card a "Doesn't match" row. Display
only.

understand(), retrieval, explain() and phrase_question() are stubbed; the
real matcher, postprocess and response code run on the fixture schemes. No
LLM, no model, nothing under data/. (conftest.py also checks the invariant on
every /match response any test produces.)
"""
import copy

import pytest

from app import main
from app.main import Check, MatchRequest, match_schemes, status_unexplained
from app.understand import PROFILE_KEYS

BANK = "The farmer should have a bank account in their name."
AGE_59 = "Applicants must be between 18 and 59 years of age at the time of enrolment."
ONE_YEAR = "The worker must have been registered with the Board for at least one year."


class Stubs:
    def __init__(self, monkeypatch, slugs, *, facts=(), explained=(), evidence=None, **extracted):
        self.slugs = slugs
        profile = {**dict.fromkeys(PROFILE_KEYS), **{k: v for k, v in extracted.items()},
                   "other_facts": [{"original": f, "en": f} for f in facts]}
        self.understood = {"search_query_en": "query", "profile": profile,
                           "confidence": {k: "high" for k in extracted},
                           "evidence": {**{k: str(v) for k, v in extracted.items()}, **(evidence or {})},
                           "clarifying_question": None, "status": "ok"}
        self.explained = list(explained)
        self.matched = None
        monkeypatch.setattr(main, "understand", lambda text, language: self.understood)
        monkeypatch.setattr(main, "default_retriever", lambda: self)
        monkeypatch.setattr(main, "explain", self.explain)
        monkeypatch.setattr(main, "phrase_question", lambda field, language, refine=False: f"About {field}?")

    def search(self, query, k=10, mode="hybrid"):
        return [{"slug": slug, "evidence": {"text": "overview"}} for slug in self.slugs]

    def explain(self, profile, facts, matched, language):
        self.matched, self.matched_copy = matched, copy.deepcopy(matched)
        return {"language": language, "schemes": self.explained, "_meta": None}


def ask():
    return match_schemes(MatchRequest(query="Tell me about schemes for me.", language="en"))


def only(response):
    [result] = response.results
    assert status_unexplained(result.status, [c.model_dump() for c in result.checks]) is None
    return result


def row(field, your_value=None, rule_text=None, rule_verbatim=False):
    return Check(field=field, outcome="unknown", your_value=your_value, rule_text=rule_text,
                 rule_verbatim=rule_verbatim, decisive=True)


AP_FARMER = dict(occupation="farmer", state="Andhra Pradesh", age=40, land_acres=2)


# ---------------------------------------------------------------------------
# One row per path that sets needs_checking with no decisive "Couldn't check"
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("with_record", [False, True])
def test_no_constraint_record_or_failed_extraction(corpus, monkeypatch, with_record):
    """matcher: no record, or extraction_failed (fx-failed): nothing was checked."""
    slug = "fx-failed" if with_record else corpus.add_scheme("fx-no-record", with_record=False)
    Stubs(monkeypatch, [slug])
    result = only(ask())
    assert result.status == "needs_checking"
    assert result.checks == [row("no_checkable_rules")]


def test_nothing_about_you(corpus, monkeypatch):
    """matcher person_level_pass: the state is the only decisive pass."""
    corpus.add_scheme("fx-open-to-all")          # central, no typed conditions
    Stubs(monkeypatch, ["fx-open-to-all"])
    result = only(ask())
    assert (result.status, [(c.field, c.outcome) for c in result.checks]) == (
        "needs_checking", [("state", "pass"), ("nothing_about_you", "unknown")])
    assert result.checks[-1] == row("nothing_about_you")


def test_registration_gate(monkeypatch):
    """matcher bocw_gate: board registration is the only check about the
    person, and the scheme has its own condition, which the row quotes."""
    Stubs(monkeypatch, ["fx-bocw-education"], state="Telangana", registered_construction_worker=True)
    result = only(ask())
    assert result.status == "needs_checking"
    assert all(c.outcome == "pass" for c in result.checks if c.decisive and c.field != "registration_gate")
    assert result.checks[-1] == row("registration_gate", None, ONE_YEAR, True)
    assert ONE_YEAR in result.caveats


def test_residual_touch(monkeypatch, encoder):
    """matcher residual_touch: something the person said is close to an
    unchecked condition. The row has their words and the condition."""
    said = "The bank account is in my wife's name."
    encoder.similar(BANK, said, 0.6)
    Stubs(monkeypatch, ["fx-farmer-support"], facts=[said], **AP_FARMER)
    result = only(ask())
    assert result.status == "needs_checking"
    assert [c.outcome for c in result.checks[:-1]] == ["pass"] * (len(result.checks) - 1)
    assert result.checks[-1] == row("other_condition", said, BANK, True)


def test_residual_touch_shows_the_closest_pair(monkeypatch, encoder):
    near, nearer = "My bank account is a joint one.", "I enrolled when I was 58."
    encoder.similar(BANK, near, 0.55)
    encoder.similar(AGE_59, nearer, 0.7)
    Stubs(monkeypatch, ["fx-farmer-support"], facts=[near, nearer], **AP_FARMER)
    assert only(ask()).checks[-1] == row("other_condition", nearer, AGE_59, True)


def test_relevant_unverified(monkeypatch):
    """explain(): an eligible scheme with a relevant_unverified pair is shown as
    needs_checking (postprocess.collect). The row has the pair."""
    said = "I have no bank account."
    Stubs(monkeypatch, ["fx-farmer-support"], facts=[said], **AP_FARMER, explained=[{
        "slug": "fx-farmer-support", "status": "needs_checking", "reason": "It must be confirmed.",
        "citations": [], "relevant_unverified": [{"condition": BANK, "fact": said, "fact_field": "other_facts"}]}])
    result = only(ask())
    assert result.status == "needs_checking"
    assert result.checks[-1] == row("other_condition", said, BANK, True)


@pytest.mark.parametrize("slug, extracted, said, clause", [
    # age 18-60 passes, but the scheme's own text also says 18-59
    ("fx-farmer-support", {**AP_FARMER, "age": 60}, "age: 60", AGE_59),
    # a person with a disability passes the category, but the text says more than 80%
    ("fx-disability-pension", {"age": 30, "disability_percent": 45}, "disability percent: 45",
     "The applicant must have a disability of more than 80%."),
])
def test_stricter_limit(monkeypatch, slug, extracted, said, clause):
    """postprocess.finalize: a stricter bound the person's answer doesn't meet
    moves eligible to needs_checking. The row quotes that clause."""
    Stubs(monkeypatch, [slug], **extracted)
    result = only(ask())
    assert result.status == "needs_checking"
    assert result.checks[-1] == row("stricter_limit", said, clause, True)


def test_a_rule_not_in_the_schemes_text_is_flagged(corpus, monkeypatch):
    """rule_verbatim comes from is_grounded() against the eligibility text,
    like every other check."""
    corpus.add_scheme("fx-paraphrased", name="Paraphrased", eligibility_text="Farmers may apply.",
                      constraints={"occupation": ["farmer"], "age": {"min": 18, "max": 60},
                                   "residual_conditions": [AGE_59]})
    Stubs(monkeypatch, ["fx-paraphrased"], occupation="farmer", age=60)
    assert only(ask()).checks[-1] == row("stricter_limit", "age: 60", AGE_59, False)


# ---------------------------------------------------------------------------
# No row where the status is already explained, or isn't needs_checking
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("income, status", [
    (80000, "needs_checking"),      # decisive unknowns (BPL not given) already say why
    (150000, "not_eligible"),       # the income fail says why
])
def test_no_row_when_a_typed_condition_says_why(monkeypatch, income, status):
    Stubs(monkeypatch, ["fx-old-age-pension"], age=70, annual_income_inr=income,
          evidence={"annual_income_inr": f"Our family income is {income} a year"})
    result = only(ask())
    assert result.status == status
    assert not {c.field for c in result.checks} & {"no_checkable_rules", "nothing_about_you", "registration_gate",
                                                   "other_condition", "stricter_limit"}


def test_no_row_for_an_eligible_scheme(monkeypatch):
    Stubs(monkeypatch, ["fx-farmer-support"], **AP_FARMER)      # age 40 meets 18-59 too
    result = only(ask())
    assert result.status == "eligible"
    assert {c.outcome for c in result.checks} == {"pass"}


# ---------------------------------------------------------------------------
# Display only
# ---------------------------------------------------------------------------

@pytest.mark.synthetic_matches                   # the second answer has the row switched off
def test_the_row_is_added_last_and_changes_nothing_else(monkeypatch, encoder):
    said = "The bank account is in my wife's name."
    encoder.similar(BANK, said, 0.6)
    stubs = Stubs(monkeypatch, ["fx-farmer-support"], facts=[said], **AP_FARMER)
    with_row = ask().model_dump()
    assert stubs.matched == stubs.matched_copy           # the matcher's results were only read
    monkeypatch.setattr(main, "status_check", lambda *args: None)
    without = ask().model_dump()
    added = with_row["results"][0]["checks"].pop()
    assert added["field"] == "other_condition"
    assert with_row == without


# ---------------------------------------------------------------------------
# The invariant
# ---------------------------------------------------------------------------

def c(outcome, decisive=True):
    return {"field": "x", "outcome": outcome, "your_value": None, "rule_text": None,
            "rule_verbatim": False, "decisive": decisive}


@pytest.mark.parametrize("status, checks, broken", [
    ("needs_checking", [c("pass"), c("unknown")], False),
    ("needs_checking", [c("pass"), c("unknown", decisive=False)], True),      # only a non-decisive unknown
    ("needs_checking", [c("pass")], True),
    ("needs_checking", [], True),
    ("not_eligible", [c("fail"), c("pass")], False),
    ("not_eligible", [c("unknown"), c("pass")], True),
    ("not_eligible", [], True),
    ("eligible", [c("pass")], False),
    ("eligible", [], False),
])
def test_status_unexplained(status, checks, broken):
    assert (status_unexplained(status, checks) is not None) is broken
