"""matcher.evaluate_scheme and select_clarifying_field.

The core status rules, then one test per v2 rule in matcher.RULES. Each rule
test runs the same scheme and profile with every rule on and with that one
rule off, which is how evaluate_e2e.py attributes changed verdicts.
"""
import pytest

from app import matcher
from app.matcher import GATE_ONLY_REASON, NOTHING_ABOUT_YOU, RULES, _Context, evaluate_scheme

DEPENDENT_NOTE = "the scheme requires a dependent (see the scheme text)"


def evaluate(slug, profile, confidence=None, evidence=None, facts=(), rules=RULES):
    ctx = _Context(profile, list(facts), confidence, evidence, frozenset(rules))
    return evaluate_scheme(slug, ctx)


def without(rule):
    assert rule in RULES
    return tuple(r for r in RULES if r != rule)


def condition(result, field):
    found = [c for c in result["conditions"] if c["field"] == field]
    assert len(found) == 1, f"expected one {field} condition, got {found}"
    return found[0]


def high(*keys):
    return {k: "high" for k in keys}


def fact(text):
    return {"original": text, "en": text}


# A farmer who meets every typed condition of fx-farmer-support
# (Andhra Pradesh, farmer, age 18-60, at most 5 acres).
@pytest.fixture
def ap_farmer(make_profile):
    profile = make_profile(occupation="farmer", state="Andhra Pradesh", age=40, land_acres=2)
    confidence = high("occupation", "state", "age", "land_acres")
    evidence = {"land_acres": "I own 2 acres"}
    return profile, confidence, evidence


# ---------------------------------------------------------------------------
# Core status rules
# ---------------------------------------------------------------------------

def test_every_checked_condition_passing_gives_eligible(ap_farmer):
    profile, confidence, evidence = ap_farmer
    r = evaluate("fx-farmer-support", profile, confidence, evidence)
    assert r["status"] == "eligible"
    assert r["reason"] == "every checked condition passes"
    assert {c["field"]: c["result"] for c in r["conditions"]} == {
        "age": "pass", "land": "pass", "state": "pass", "occupation": "pass"}


@pytest.mark.parametrize("confidence, status, result", [
    ("high", "not_eligible", "fail"),
    ("medium", "not_eligible", "fail"),
    ("low", "needs_checking", "unknown"),
])
def test_a_fail_needs_high_or_medium_confidence(make_profile, confidence, status, result):
    profile = make_profile(age=85, disability_percent=90)
    r = evaluate("fx-disability-pension", profile, {"age": confidence, "disability_percent": "high"})
    assert r["status"] == status
    assert condition(r, "age")["result"] == result
    if result == "unknown":
        assert condition(r, "age")["note"] == "low confidence"


def test_a_missing_value_is_unknown_and_askable(make_profile):
    r = evaluate("fx-disability-pension", make_profile(disability_percent=90), high("disability_percent"))
    age = condition(r, "age")
    assert (age["result"], age["note"], age["ask_field"], age["ask_kind"]) == ("unknown", "not stated", "age", "missing")
    assert r["status"] == "needs_checking"
    assert r["blocking_fields"] == {"age": "missing"}


def test_without_a_confidence_dict_a_stated_value_counts_as_medium(make_profile):
    r = evaluate("fx-disability-pension", make_profile(age=85, disability_percent=90), confidence=None)
    assert condition(r, "age")["confidence"] == "medium"
    assert r["status"] == "not_eligible"


@pytest.mark.parametrize("evidence, result", [
    ("Our family income is 1.5 lakh a year", "fail"),      # family income over a family cap
    ("I earn 1.5 lakh a year", "fail"),                     # individual income already over a family cap
    ("Income is 1.5 lakh a year", "unknown"),               # basis not stated: ambiguous, so no fail
])
def test_income_over_the_cap_fails_only_when_the_bases_line_up(make_profile, evidence, result):
    profile = make_profile(age=70, annual_income_inr=150000, bpl_household=True)
    r = evaluate("fx-old-age-pension", profile, high("age", "annual_income_inr", "bpl_household"),
                 {"annual_income_inr": evidence})
    assert condition(r, "income")["result"] == result
    assert r["status"] == ("not_eligible" if result == "fail" else "needs_checking")


@pytest.mark.parametrize("evidence, result, ask_kind", [
    ("Our family income is 50,000 a year", "pass", None),
    ("I earn 50,000 a year", "unknown", None),          # individual income doesn't bound family income
    ("Income is 50,000 a year", "unknown", "refine"),   # basis unclear: worth asking about
])
def test_income_under_a_family_cap_passes_only_on_a_family_basis(make_profile, evidence, result, ask_kind):
    profile = make_profile(age=70, annual_income_inr=50000, bpl_household=True)
    r = evaluate("fx-old-age-pension", profile, high("age", "annual_income_inr", "bpl_household"),
                 {"annual_income_inr": evidence})
    income = condition(r, "income")
    assert (income["result"], income["ask_kind"]) == (result, ask_kind)


@pytest.mark.parametrize("evidence, result", [
    ("I own 8 acres", "fail"),
    ("I farm 8 acres on lease", "unknown"),
    ("8 acres of land", "unknown"),
])
def test_land_over_the_limit_fails_only_when_stated_as_owned(ap_farmer, evidence, result):
    profile, confidence, _ = ap_farmer
    r = evaluate("fx-farmer-support", {**profile, "land_acres": 8}, confidence, {"land_acres": evidence})
    assert condition(r, "land")["result"] == result


def test_occupation_never_fails(ap_farmer):
    profile, confidence, evidence = ap_farmer
    r = evaluate("fx-farmer-support", {**profile, "occupation": "software engineer"}, confidence, evidence)
    occupation = condition(r, "occupation")
    assert occupation["result"] == "unknown"
    assert (occupation["ask_field"], occupation["ask_kind"]) == ("occupation", "refine")
    assert r["status"] == "needs_checking"


@pytest.mark.parametrize("similarity, result", [(0.851, "pass"), (0.849, "unknown")])
def test_occupation_passes_at_the_similarity_threshold(ap_farmer, encoder, similarity, result):
    assert matcher.OCCUPATION_THRESHOLD == 0.85
    profile, confidence, evidence = ap_farmer
    encoder.similar("farmer", "cultivator", similarity)
    r = evaluate("fx-farmer-support", {**profile, "occupation": "cultivator"}, confidence, evidence)
    assert condition(r, "occupation")["result"] == result


def test_any_decisive_fail_gives_not_eligible_even_with_unknowns(ap_farmer):
    profile, confidence, evidence = ap_farmer
    r = evaluate("fx-farmer-support", {**profile, "age": 70, "occupation": None}, confidence, evidence)
    assert condition(r, "occupation")["result"] == "unknown"
    assert r["status"] == "not_eligible"
    assert r["reason"] == "a condition fails: age"


def test_a_decisive_unknown_gives_needs_checking(ap_farmer):
    profile, confidence, evidence = ap_farmer
    r = evaluate("fx-farmer-support", {**profile, "land_acres": None}, confidence, evidence)
    assert r["status"] == "needs_checking"
    assert r["reason"] == "could not check: land"


def test_a_non_decisive_unknown_does_not_block_eligible(make_profile):
    profile = make_profile(age=70, annual_income_inr=50000, bpl_household=True)
    confidence = high("age", "annual_income_inr", "bpl_household")
    evidence = {"annual_income_inr": "Our family income is 50,000 a year"}
    r = evaluate("fx-old-age-pension", profile, confidence, evidence)
    other = condition(r, "not_availing_other_scheme")
    assert (other["result"], other["decisive"]) == ("unknown", False)
    assert r["status"] == "eligible"

    # A prior benefit makes the same condition decisive: needs_checking, never a fail.
    r = evaluate("fx-old-age-pension", {**profile, "prior_benefit_schemes": ["Widow Pension"]},
                 {**confidence, "prior_benefit_schemes": "high"}, evidence)
    other = condition(r, "not_availing_other_scheme")
    assert (other["result"], other["decisive"]) == ("unknown", True)
    assert r["status"] == "needs_checking"


@pytest.mark.parametrize("state, result", [("Andhra Pradesh", "pass"), ("Telangana", "fail"), (None, "unknown")])
def test_a_state_scheme_checks_the_record_state(ap_farmer, state, result):
    profile, confidence, evidence = ap_farmer
    r = evaluate("fx-farmer-support", {**profile, "state": state}, confidence, evidence)
    assert condition(r, "state")["result"] == result
    assert "resident of Andhra Pradesh (any domicile rule in the scheme text)" in r["to_confirm"]


def test_a_central_scheme_passes_state(make_profile):
    r = evaluate("fx-disability-pension", make_profile(state="Kerala"), high("state"))
    assert condition(r, "state")["constraint"] == "central scheme"
    assert condition(r, "state")["result"] == "pass"


@pytest.mark.parametrize("disability, result", [(45, "pass"), (30, "fail")])
def test_pwd_category_uses_the_40_percent_benchmark(make_profile, disability, result):
    r = evaluate("fx-disability-pension", make_profile(age=50, disability_percent=disability),
                 high("age", "disability_percent"))
    assert condition(r, "category")["result"] == result


def test_citizenship_is_listed_to_confirm_and_never_decides(make_profile):
    r = evaluate("fx-old-age-pension", make_profile(), {})
    assert "citizen of India" in r["to_confirm"]
    assert "citizen_of_india" not in {c["field"] for c in r["conditions"]}


def test_residuals_and_the_dependent_note_are_unverified_conditions(make_profile):
    r = evaluate("fx-bocw-education", make_profile(), {})
    assert r["unverified_conditions"] == [
        DEPENDENT_NOTE, "The worker must have been registered with the Board for at least one year."]


def test_a_failed_extraction_is_always_needs_checking(make_profile):
    r = evaluate("fx-failed", make_profile(age=200), high("age"))
    assert r["status"] == "needs_checking"
    assert r["reason"].startswith("constraint extraction failed: ")
    assert r["conditions"] == []


def test_a_scheme_with_no_constraint_record_is_needs_checking(corpus, make_profile):
    corpus.add_scheme("fx-no-record", with_record=False)
    r = evaluate("fx-no-record", make_profile(), {})
    assert (r["status"], r["reason"]) == ("needs_checking", "no constraint record (no eligibility text)")


def test_match_keeps_candidate_order_and_ranks(make_profile):
    hits = [{"slug": "fx-old-age-pension"}, "fx-farmer-support"]
    results = matcher.match(make_profile(), [], hits, {})
    assert [(r["rank"], r["slug"]) for r in results] == [(1, "fx-old-age-pension"), (2, "fx-farmer-support")]


def test_match_rejects_an_unknown_rule(make_profile):
    with pytest.raises(ValueError, match="unknown rules"):
        matcher.match(make_profile(), [], ["fx-farmer-support"], rules=("no_such_rule",))


# ---------------------------------------------------------------------------
# One test per v2 rule
# ---------------------------------------------------------------------------

def test_the_rules_under_test_are_all_of_them():
    assert set(RULES) == {"applying_for", "priority", "multi_branch", "bocw_occupation", "person_level_pass",
                          "residual_touch", "bocw_gate"}


def test_rule_applying_for(make_profile):
    """Asking for one's child: the person's own age and disability can't decide."""
    profile = make_profile(age=8, disability_percent=90, applying_for="child")
    confidence = high("age", "disability_percent", "applying_for")

    on = evaluate("fx-disability-pension", profile, confidence)
    assert condition(on, "age")["result"] == "unknown"
    assert "on behalf of someone else" in condition(on, "age")["note"]
    assert condition(on, "category")["result"] == "unknown"
    assert on["status"] == "needs_checking"

    off = evaluate("fx-disability-pension", profile, confidence, rules=without("applying_for"))
    assert condition(off, "age")["result"] == "fail"     # v1 guessed from family/other_facts: none here
    assert off["status"] == "not_eligible"


def test_rule_priority(make_profile):
    """"Priority will be given to SC and ST" is a preference, not a condition."""
    profile = make_profile(gender="female", education_class=10, caste_category="General", state="Karnataka")
    confidence = high("gender", "education_class", "caste_category", "state")

    on = evaluate("fx-girl-scholarship", profile, confidence)
    assert "category" not in {c["field"] for c in on["conditions"]}
    assert on["preferences"] == [{"field": "category", "value": ["SC", "ST"],
                                  "source_span": "Priority will be given to students from SC and ST families."}]
    assert on["status"] == "eligible"

    off = evaluate("fx-girl-scholarship", profile, confidence, rules=without("priority"))
    assert condition(off, "category")["result"] == "fail"
    assert off["status"] == "not_eligible"


def test_rule_multi_branch(corpus, make_profile):
    """A record with several eligible groups can't fail on category."""
    corpus.add_scheme("fx-multi-branch", constraints={"category": ["SC"], "age": {"min": 18, "max": 60}},
                      parse_flags=["multi_branch_eligibility"])
    profile = make_profile(caste_category="General", age=30)
    confidence = high("caste_category", "age")

    on = evaluate("fx-multi-branch", profile, confidence)
    assert condition(on, "category")["result"] == "unknown"
    assert "multi_branch_eligibility" in condition(on, "category")["note"]
    assert on["status"] == "needs_checking"

    off = evaluate("fx-multi-branch", profile, confidence, rules=without("multi_branch"))
    assert condition(off, "category")["result"] == "fail"
    assert off["status"] == "not_eligible"


def test_rule_bocw_occupation(corpus, make_profile):
    """A registered worker passes the occupation of a board scheme."""
    corpus.add_scheme("fx-board-scheme", constraints={"requires_bocw_registration": True,
                                                      "occupation": ["construction worker"]})
    profile = make_profile(occupation="plumber", registered_construction_worker=True)
    confidence = high("occupation", "registered_construction_worker")

    on = evaluate("fx-board-scheme", profile, confidence)
    occupation = condition(on, "occupation")
    assert (occupation["result"], occupation["gate"]) == ("pass", True)
    assert on["status"] == "eligible"           # no residuals, so bocw_gate leaves it alone

    off = evaluate("fx-board-scheme", profile, confidence, rules=without("bocw_occupation"))
    assert condition(off, "occupation")["result"] == "unknown"
    assert off["status"] == "needs_checking"


def test_rule_person_level_pass(corpus, make_profile):
    """Eligible needs at least one passed condition about the person, not just the state."""
    corpus.add_scheme("fx-open-to-all")         # central, no typed conditions: only "state" passes
    on = evaluate("fx-open-to-all", make_profile(), {})
    assert (on["status"], on["reason"]) == ("needs_checking", NOTHING_ABOUT_YOU)

    off = evaluate("fx-open-to-all", make_profile(), {}, rules=without("person_level_pass"))
    assert off["status"] == "eligible"


def test_rule_residual_touch(ap_farmer, encoder):
    """A fact close to an unchecked condition turns eligible into needs_checking."""
    profile, confidence, evidence = ap_farmer
    said = "The bank account is in my wife's name."
    encoder.similar("The farmer should have a bank account in their name.", said, 0.6)

    on = evaluate("fx-farmer-support", profile, confidence, evidence, facts=[fact(said)])
    assert on["status"] == "needs_checking"
    assert [(t["other_fact"], round(t["similarity"], 2)) for t in on["residual_touches"]] == [(said, 0.6)]

    off = evaluate("fx-farmer-support", profile, confidence, evidence, facts=[fact(said)],
                   rules=without("residual_touch"))
    assert (off["status"], off["residual_touches"]) == ("eligible", [])


def test_rule_residual_touch_needs_the_threshold(ap_farmer, encoder):
    assert matcher.RESIDUAL_TOUCH_THRESHOLD == 0.48
    profile, confidence, evidence = ap_farmer
    said = "I sell vegetables at the market."
    encoder.similar("The farmer should have a bank account in their name.", said, 0.47)
    r = evaluate("fx-farmer-support", profile, confidence, evidence, facts=[fact(said)])
    assert (r["status"], r["residual_touches"]) == ("eligible", [])


def test_rule_residual_touch_never_produces_not_eligible(ap_farmer, encoder):
    profile, confidence, evidence = ap_farmer
    said = "The bank account is in my wife's name."
    encoder.similar("The farmer should have a bank account in their name.", said, 0.9)
    r = evaluate("fx-farmer-support", {**profile, "age": 70}, confidence, evidence, facts=[fact(said)])
    assert r["residual_touches"]
    assert r["status"] == "not_eligible"        # from the age fail, not from the touch
    r = evaluate("fx-farmer-support", {**profile, "land_acres": None}, confidence, evidence, facts=[fact(said)])
    assert r["status"] == "needs_checking"


def test_rule_bocw_gate(make_profile):
    """Registration admits a worker to the board's schemes; it doesn't check the scheme's own conditions."""
    profile = make_profile(state="Telangana", registered_construction_worker=True)
    confidence = high("state", "registered_construction_worker")

    on = evaluate("fx-bocw-education", profile, confidence)
    assert (on["status"], on["reason"]) == ("needs_checking", GATE_ONLY_REASON)
    assert on["own_conditions"] == ["The worker must have been registered with the Board for at least one year."]

    off = evaluate("fx-bocw-education", profile, confidence, rules=without("bocw_gate"))
    assert (off["status"], off["own_conditions"]) == ("eligible", [])


# ---------------------------------------------------------------------------
# select_clarifying_field
# ---------------------------------------------------------------------------

def test_clarify_picks_the_field_blocking_most_top_candidates(make_profile):
    results = matcher.match(make_profile(), [], ["fx-farmer-support", "fx-girl-scholarship"], {})
    choice = matcher.select_clarifying_field(results)
    assert (choice["field"], choice["kind"], choice["score"]) == ("state", "missing", 1.5)
    assert choice["blocks"] == ["fx-farmer-support", "fx-girl-scholarship"]


def test_clarify_skips_not_eligible_candidates_and_low_scores(make_profile):
    profile = make_profile(disability_percent=10)       # rules out the disability pension, says nothing else
    results = matcher.match(profile, [], ["fx-disability-pension", "fx-failed", "fx-failed", "fx-farmer-support"],
                            high("disability_percent"))
    assert results[0]["status"] == "not_eligible"
    assert results[0]["blocking_fields"] == {"age": "missing"}      # blocks, but not_eligible is skipped
    choice = matcher.select_clarifying_field(results)
    assert choice["field"] is None
    assert choice["below_min_score"]["score"] == 0.25      # only rank 4 blocks: 1/4 < 0.5
