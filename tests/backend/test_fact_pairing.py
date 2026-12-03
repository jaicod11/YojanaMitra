"""app/fact_pairing.py (FACT_PAIRING=1): an eligible scheme whose unchecked
condition is clearly about a field the person gave becomes needs_checking,
with the same "other_condition" row explain()'s relevance check (path 5)
gives, whatever explain() returned.

The schemes are written into the test corpus with the real condition texts of
the cached results this changes (rythu-bima, afag, ysrjk) and of the one it
must not (nfbs); the real matcher, postprocess and response code run on them.
understand(), retrieval, explain() and phrase_question() are stubbed. No LLM,
no model, nothing under data/.
"""
import copy
import random

import pytest

from app import fact_pairing, generate, main, matcher
from app.generate import claims_eligibility, fallback_reason
from app.main import Check, MatchRequest, match_schemes, status_unexplained
from app.postprocess import collect, finalize
from app.understand import PROFILE_KEYS

# -- the real condition texts ---------------------------------------------------

RYTHU_LAND = "The applicant must own some piece of agricultural land under his/her name."
RYTHU = [
    "The scheme covers all farmers between the ages of 18 and 60 years, including tenant farmers",
    "The farmers must be from Telangana state.",
    "The scheme is only applicable to farmers.",
    "To prove their residence, the farmer must possess a Domicile certificate of the state under his name.",
    "The farmers must belong to the age group of 18-59 years to avail of the scheme as of July 1st of the current "
    "financial year.",
    "The age of the applicant will be verified as the age described on his/her Aadhar Card.",
    "The applicant can apply for a single policy only.",
    RYTHU_LAND,
    "The farmer should have a bank account in their name and it should be linked to their Aadhaar card.",
    "The farmer should pay the required premium amount to register for the scheme.",
    "The scheme does not cover death or disability due to suicide by the farmer.",
]
AFAG_LAND = "Farmers may be required to own agricultural land in the state in order to be eligible for the scheme."
AFAG = [
    "Farmers may be required to be residents of the state of West Bengal in order to be eligible for the scheme.",
    AFAG_LAND,
    "The scheme may only be available for certain types of crops, such as food crops or cash crops.",
    "The scheme may have specific requirements for the size of the landholding in order to be eligible for "
    "financial assistance.",
    "The scheme may have conditions regarding previous participation in other agricultural schemes.",
    "Farmers may be required to meet certain income criteria in order to be eligible for the scheme.",
]
YSRJK_VILLAGES = ("There are 1094 over-exploited revenue villages notified as per G.O.MS.No.548 dated 27-02-2020 of "
                  "the PR&RD department. Lands falling in these villages are not eligible under the scheme, "
                  "Government notifies the list of over-exploited revenue villages from time to time.")
YSRJK = ["The applicant should be without an existing bore well/tube well OR having a failed bore well/tube well.",
         YSRJK_VILLAGES]
NFBS = ["The primary breadwinner of the applicant's family must have been deceased.",
        "The age of the deceased breadwinner must have been more than 18 years and less than 60 years.",
        "The applicant must be the succeeding primary breadwinner of the family."]


def farm_scheme(corpus, slug, state, residuals, **constraints):
    """A state scheme for farmers whose unchecked conditions are `residuals`,
    with an eligibility text that holds each of them word for word."""
    return corpus.add_scheme(slug, level="state", state=state, eligibility_text=" ".join(residuals),
                             constraints={"state": state, "occupation": ["farmer"],
                                          "residual_conditions": residuals, **constraints})


@pytest.fixture
def schemes(corpus):
    farm_scheme(corpus, "fx-rythu-bima", "Telangana", RYTHU, age={"min": 18, "max": 59})
    farm_scheme(corpus, "fx-afag", "West Bengal", AFAG)
    farm_scheme(corpus, "fx-ysrjk", "Andhra Pradesh", YSRJK)
    corpus.add_scheme("fx-nfbs", eligibility_text=" ".join(NFBS),
                      constraints={"bpl_household": True, "residual_conditions": NFBS})
    return corpus


# -- the pipeline around the matcher -----------------------------------------------

class Pipeline:
    """understand(), retrieval, explain() and phrase_question() stubbed; the
    rest of POST /match is real. explain() answers each scheme as `explained`
    says: "llm" (an answer that validated, the status unchanged), "pair" (an
    answer that validated with a relevant_unverified pair: path 5),
    "fallback" (no answer validated: generate.py's template) or "uncovered"
    (past the five explain() covers: no entry)."""

    def __init__(self, monkeypatch, slugs, explained="llm", pair=None, facts=(), **profile):
        self.slugs, self.mode, self.pair = slugs, explained, pair
        full = {**dict.fromkeys(PROFILE_KEYS), **profile, "other_facts": [{"original": f, "en": f} for f in facts]}
        self.understood = {"search_query_en": "query", "profile": full,
                           "confidence": {k: "high" for k in profile},
                           "evidence": {k: str(v) for k, v in profile.items()},
                           "clarifying_question": None, "status": "ok"}
        monkeypatch.setattr(main, "understand", lambda text, language: self.understood)
        monkeypatch.setattr(main, "default_retriever", lambda: self)
        monkeypatch.setattr(main, "explain", self.explain)
        monkeypatch.setattr(main, "phrase_question", lambda field, language, refine=False: f"About {field}?")

    def search(self, query, k=10, mode="hybrid"):
        return [{"slug": slug, "evidence": {"text": "overview"}} for slug in self.slugs]

    def explain(self, profile, facts, matched, language):
        entries = []
        for m in matched:
            mode = self.mode if isinstance(self.mode, str) else self.mode.get(m["slug"], "llm")
            if mode == "uncovered" or m["status"] == "not_eligible":
                continue
            if mode == "fallback":
                reason, citations = fallback_reason(m, language)
                entries.append({"slug": m["slug"], "status": m["status"], "reason": reason, "citations": citations,
                                "relevant_unverified": [], "source": "fallback"})
            elif mode == "pair" and m["status"] == "eligible":
                entries.append({"slug": m["slug"], "status": "needs_checking", "reason": "It must be confirmed.",
                                "citations": [], "relevant_unverified": [self.pair], "source": "llm"})
            else:
                entries.append({"slug": m["slug"], "status": m["status"], "reason": "The rules checked are met.",
                                "citations": [], "relevant_unverified": [], "source": "llm"})
        return {"language": language, "schemes": entries, "_meta": None}


def ask(language="en"):
    return match_schemes(MatchRequest(query="Tell me about schemes for me.", language=language))


def result_for(response, slug):
    [result] = [r for r in response.results if r.slug == slug]
    assert status_unexplained(result.status, [c.model_dump() for c in result.checks]) is None
    return result


def pair_row(fact, condition):
    """explain()'s relevant_unverified row (main.status_check), the row path 5 gives."""
    return Check(field="other_condition", outcome="unknown", your_value=fact, rule_text=condition,
                 rule_verbatim=True, decisive=True)


def other_condition_rows(result):
    return [c for c in result.checks if c.field == "other_condition"]


@pytest.fixture
def pairing_on(monkeypatch):
    monkeypatch.setenv("FACT_PAIRING", "1")


# ---------------------------------------------------------------------------
# The flag
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value, on", [(None, False), ("1", True), (" 1 ", True), ("0", False), ("true", False),
                                       ("yes", False), ("", False)])
def test_on_only_for_exactly_one(monkeypatch, value, on):
    if value is None:
        monkeypatch.delenv("FACT_PAIRING", raising=False)
    else:
        monkeypatch.setenv("FACT_PAIRING", value)
    assert fact_pairing.enabled() is on


def test_listed_with_the_other_flags():
    assert main.FEATURE_FLAGS[fact_pairing.FLAG] is fact_pairing.enabled
    assert main.flag_states()["FACT_PAIRING"] is False                     # off by default


# ---------------------------------------------------------------------------
# The seven cached results it changes, and nfbs, which it must not
# ---------------------------------------------------------------------------

SEVEN = [
    # (label of the cached search, scheme, language, what explain() returned, profile, fact, condition)
    ("cache:53f462a6af3e", "fx-rythu-bima", "en", "fallback", dict(state="Telangana", age=45, land_acres=2),
     "land acres: 2", RYTHU_LAND),
    ("cache:5f088c3fa27e", "fx-rythu-bima", "te", "fallback", dict(state="Telangana", age=45, land_acres=2),
     "land acres: 2", RYTHU_LAND),
    ("gold_012", "fx-afag", "en", "llm", dict(state="West Bengal", age=65, land_acres=1.2),
     "land acres: 1.2", AFAG_LAND),
    ("cache:4b9f7a90259f", "fx-ysrjk", "en", "llm", dict(state="Andhra Pradesh", land_acres=2),
     "land acres: 2", YSRJK_VILLAGES),
    ("cache:855a3fb04bb9", "fx-ysrjk", "en", "llm", dict(state="Andhra Pradesh", land_acres=2),
     "land acres: 2", YSRJK_VILLAGES),
    ("cache:c012eb79ce94", "fx-ysrjk", "hi", "fallback", dict(state="Andhra Pradesh", land_acres=2),
     "land acres: 2", YSRJK_VILLAGES),
    ("gold_001", "fx-ysrjk", "en", "llm", dict(state="Andhra Pradesh", land_acres=2),
     "land acres: 2", YSRJK_VILLAGES),
]


@pytest.mark.parametrize("label, slug, language, explained, profile, fact, condition", SEVEN,
                         ids=[f"{case[0]}-{case[1]}-{case[2]}" for case in SEVEN])
def test_the_seven_cached_results_need_checking(schemes, monkeypatch, label, slug, language, explained, profile,
                                                fact, condition):
    Pipeline(monkeypatch, [slug], explained, occupation="farmer", **profile)
    before = result_for(ask(language), slug)
    assert before.status == "eligible"
    assert other_condition_rows(before) == []

    monkeypatch.setenv("FACT_PAIRING", "1")
    after = result_for(ask(language), slug)
    assert after.status == "needs_checking"
    assert after.checks == [*before.checks, pair_row(fact, condition)]       # one row added, last
    assert not claims_eligibility(after.reason, language)
    for field in ("unverified_conditions", "caveats", "documents", "apply_url"):
        assert getattr(after, field) == getattr(before, field)


def test_the_reason_is_the_needs_checking_template(schemes, monkeypatch, pairing_on):
    Pipeline(monkeypatch, ["fx-ysrjk"], "llm", occupation="farmer", state="Andhra Pradesh", land_acres=2)
    result = result_for(ask(), "fx-ysrjk")
    assert result.reason == ("Needs checking: state (Andhra Pradesh) and occupation (farmer) checked out, but the "
                             "scheme's other conditions must still be confirmed. 2 conditions of this scheme still "
                             "to confirm.")
    assert "Every condition we could check is met" not in result.reason


@pytest.mark.parametrize("profile", [
    dict(age=50, disability_percent=82),            # gold_053
    dict(age=58), dict(age=75), dict(age=65), dict(age=85), dict(age=30, disability_percent=85),
    dict(age=50, annual_income_inr=90000, land_acres=2, caste_category="SC"),   # every field, none in the text
])
def test_nfbs_deceased_breadwinner_is_unchanged(schemes, monkeypatch, profile):
    # The age in "The age of the deceased breadwinner must have been more
    # than 18 years…" is someone else's: no age pairing.
    Pipeline(monkeypatch, ["fx-nfbs"], "llm", bpl_household=True, **profile)
    before = ask().model_dump()
    monkeypatch.setenv("FACT_PAIRING", "1")
    after = ask().model_dump()
    assert after == before
    assert after["results"][0]["status"] == "eligible"


# ---------------------------------------------------------------------------
# rythu-bima reads the same in every language
# ---------------------------------------------------------------------------

RYTHU_PERSON = dict(occupation="farmer", state="Telangana", age=45, land_acres=2)
RYTHU_PAIR = {"condition": RYTHU_LAND, "fact": "land acres: 2", "fact_field": "land_acres"}
# As cached: Hindi's answer validated with the land pair (path 5); English's
# and Telugu's failed validation (the fallback template).
CACHED = {"en": "fallback", "hi": "pair", "te": "fallback"}


def rythu(monkeypatch, language, explained):
    Pipeline(monkeypatch, ["fx-rythu-bima"], explained, pair=RYTHU_PAIR, **RYTHU_PERSON)
    return result_for(ask(language), "fx-rythu-bima")


def test_rythu_bima_depended_on_the_answer_validating_without_the_flag(schemes, monkeypatch):
    statuses = {language: rythu(monkeypatch, language, explained).status for language, explained in CACHED.items()}
    assert statuses == {"en": "eligible", "hi": "needs_checking", "te": "eligible"}


@pytest.mark.parametrize("explained", [CACHED, {"en": "uncovered", "hi": "pair", "te": "llm"},
                                       {"en": "pair", "hi": "fallback", "te": "uncovered"}])
def test_rythu_bima_is_the_same_in_en_hi_and_te(schemes, monkeypatch, pairing_on, explained):
    results = {language: rythu(monkeypatch, language, how) for language, how in explained.items()}
    assert {r.status for r in results.values()} == {"needs_checking"}
    rows = {language: other_condition_rows(r) for language, r in results.items()}
    assert rows["en"] == rows["hi"] == rows["te"] == [pair_row("land acres: 2", RYTHU_LAND)]   # one row, never two
    assert len({tuple(c.model_dump_json() for c in r.checks) for r in results.values()}) == 1


def test_a_path_5_pair_is_left_as_explain_gave_it(schemes, monkeypatch):
    # Path 5 already set needs_checking: the flag changes nothing, not even the reason.
    off = rythu(monkeypatch, "hi", "pair")
    monkeypatch.setenv("FACT_PAIRING", "1")
    assert rythu(monkeypatch, "hi", "pair") == off


# ---------------------------------------------------------------------------
# What pairs (pairs() on the real matcher's results)
# ---------------------------------------------------------------------------

def matched(slug, evidence=None, **fields):
    """(the matcher's result, the profile, the confidence), every field given
    with high confidence."""
    profile = {**dict.fromkeys(PROFILE_KEYS), **fields, "other_facts": []}
    confidence = {k: "high" for k in fields}
    [result] = matcher.match(profile, [], [slug], confidence, {**{k: str(v) for k, v in fields.items()},
                                                               **(evidence or {})})
    return result, profile, confidence


@pytest.mark.parametrize("slug, fields, found", [
    ("fx-rythu-bima", dict(occupation="farmer", state="Telangana", age=45, land_acres=2), [(RYTHU_LAND, "land_acres")]),
    ("fx-afag", dict(occupation="farmer", state="West Bengal", age=65, land_acres=1.2), [(AFAG_LAND, "land_acres")]),
    ("fx-ysrjk", dict(occupation="farmer", state="Andhra Pradesh", land_acres=2), [(YSRJK_VILLAGES, "land_acres")]),
    # afag also names income: it pairs once the person gives one
    ("fx-afag", dict(occupation="farmer", state="West Bengal", land_acres=1.2, annual_income_inr=60000),
     [(AFAG_LAND, "land_acres"), (AFAG[5], "annual_income_inr")]),
    # nothing the person gave: no land, so no pair
    ("fx-ysrjk", dict(occupation="farmer", state="Andhra Pradesh"), []),
    ("fx-rythu-bima", dict(occupation="farmer", state="Telangana", age=45), []),
    ("fx-nfbs", dict(bpl_household=True, age=50, disability_percent=82), []),
])
def test_pairs(schemes, slug, fields, found):
    result, profile, confidence = matched(slug, **fields)
    assert fact_pairing.pairs(result, profile, confidence) == found


@pytest.mark.parametrize("condition, field, value, pairs", [
    # land
    ("The applicant must own agricultural land.", "land_acres", 2, True),
    ("The applicant must hold at least 1 hectare.", "land_acres", 2, True),
    ("Only pattadars can apply.", "land_acres", 2, True),
    ("The landholding must be registered.", "land_acres", 2, False),       # a word that only starts with "land"
    ("The applicant must be a resident of the island.", "land_acres", 2, False),
    # income
    ("The annual family income must be below Rs. 1,00,000.", "annual_income_inr", 90000, True),
    ("Salaried employees cannot apply.", "annual_income_inr", 90000, False),
    ("The applicant must have no other source of earning.", "annual_income_inr", 90000, True),
    ("The applicant's salary must not exceed Rs. 15,000 a month.", "annual_income_inr", 90000, True),
    # disability
    ("The applicant must have a disability.", "disability_percent", 45, True),
    ("PwD applicants get priority.", "disability_percent", 45, True),
    ("At least 40% of the seats are reserved.", "disability_percent", 45, True),
    # category: SC, ST, OBC in capitals only; "caste" in any case
    ("Applicants from SC/ST communities get priority.", "caste_category", "SC", True),
    ("The applicant must belong to an OBC.", "caste_category", "OBC", True),
    ("A Caste certificate is required.", "caste_category", "ST", True),
    ("The scheme describes the first step.", "caste_category", "ST", False),
    ("The applicant must be a student.", "caste_category", "SC", False),
    # age is never paired
    ("The applicant must be 18 years of age.", "age", 30, False),
])
def test_keywords(corpus, condition, field, value, pairs):
    corpus.add_scheme("fx-one", eligibility_text=condition, constraints={"residual_conditions": [condition]})
    result, profile, confidence = matched("fx-one", **{field: value})
    assert fact_pairing.pairs(result, profile, confidence) == ([(condition, field)] if pairs else [])


@pytest.mark.parametrize("constraints, field, value, evidence", [
    ({"land": {"max_acres": 5.0, "min_acres": None}}, "land_acres", 2, "I own 2 acres"),
    ({"income": {"max_annual_inr": 200000, "basis": "family"}}, "annual_income_inr", 90000,
     "our family income is 90000"),
    ({"category": ["SC"]}, "caste_category", "SC", "SC"),
    ({"category": ["PwD"]}, "disability_percent", 45, "45%"),
])
def test_a_field_a_passed_check_covers_is_skipped(corpus, constraints, field, value, evidence):
    # As path 5's validator skips a fact that was checked and passed.
    text = "Land, income, disability, SC/ST and caste are all assessed again by the district office."
    corpus.add_scheme("fx-covered", eligibility_text=text, constraints={**constraints, "residual_conditions": [text]})
    result, profile, confidence = matched("fx-covered", evidence={field: evidence}, **{field: value})
    assert result["status"] == "eligible"
    assert [c["field"] for c in result["conditions"] if c["decisive"] and c["field"] != "state"] == \
           [next(iter(constraints))]
    assert all(c["result"] == "pass" for c in result["conditions"] if c["decisive"])
    assert fact_pairing.pairs(result, profile, confidence) == []
    # The same condition with nothing checking the field pairs.
    corpus.add_scheme("fx-uncovered", eligibility_text=text, constraints={"residual_conditions": [text]})
    result, profile, confidence = matched("fx-uncovered", evidence={field: evidence}, **{field: value})
    assert fact_pairing.pairs(result, profile, confidence) == [(text, field)]


def test_a_result_finalize_downgrades_keeps_its_own_row(corpus, monkeypatch, pairing_on):
    # Age 60 passes the 18-60 check, but the text also says 18-59: finalize()
    # downgrades with a stricter_limit row. Fact pairing leaves it to finalize.
    stricter = "Applicants must be between 18 and 59 years of age at the time of enrolment."
    land = "The applicant must own agricultural land."
    farm_scheme(corpus, "fx-stricter", "Andhra Pradesh", [stricter, land], age={"min": 18, "max": 60})
    result, profile, confidence = matched("fx-stricter", occupation="farmer", state="Andhra Pradesh", age=60,
                                          land_acres=2)
    assert fact_pairing.pairs(result, profile, confidence) == []
    # Without the stricter limit, the land condition pairs.
    farm_scheme(corpus, "fx-not-stricter", "Andhra Pradesh", [land], age={"min": 18, "max": 60})
    result, profile, confidence = matched("fx-not-stricter", occupation="farmer", state="Andhra Pradesh", age=60,
                                          land_acres=2)
    assert fact_pairing.pairs(result, profile, confidence) == [(land, "land_acres")]

    Pipeline(monkeypatch, ["fx-stricter"], "llm", occupation="farmer", state="Andhra Pradesh", age=60, land_acres=2)
    on = result_for(ask(), "fx-stricter")
    assert on.status == "needs_checking" and on.checks[-1].field == "stricter_limit"
    monkeypatch.delenv("FACT_PAIRING")
    assert result_for(ask(), "fx-stricter") == on


# ---------------------------------------------------------------------------
# Downgrade-only: a property test
# ---------------------------------------------------------------------------

POOL = [RYTHU_LAND, AFAG_LAND, YSRJK_VILLAGES, *NFBS, AFAG[5],
        "The applicant must have a disability of at least 40%.",
        "SC and ST applicants get priority.", "A caste certificate is required.",
        "The farmer should have a bank account in their name.",
        "The applicant must have a ration card.", "The annual income limit is decided by the district.",
        "Applicants must be between 18 and 59 years of age at the time of enrolment."]
CHECKS = [{}, {"land": {"max_acres": 5.0, "min_acres": None}}, {"income": {"max_annual_inr": 200000, "basis": "family"}},
          {"category": ["SC"]}, {"category": ["PwD"]}, {"age": {"min": 18, "max": 60}}, {"bpl_household": True}]
VALUES = {"land_acres": [0.5, 2, 8], "annual_income_inr": [50000, 300000], "disability_percent": [20, 45, 90],
          "caste_category": ["SC", "ST", "OBC", "General"], "age": [17, 30, 60, 70], "bpl_household": [True, False],
          "occupation": ["farmer", "student"], "state": ["Andhra Pradesh", "Telangana"]}


def random_corpus(corpus, rng, n=12):
    slugs = []
    for i in range(n):
        residuals = rng.sample(POOL, rng.randint(0, 4))
        state = rng.choice([None, "Andhra Pradesh", "Telangana"])
        constraints = {**rng.choice(CHECKS), **rng.choice(CHECKS), "residual_conditions": residuals}
        if state:
            constraints["state"] = state
        if rng.random() < 0.5:
            constraints["occupation"] = ["farmer"]
        slugs.append(corpus.add_scheme(f"fx-random-{i}", level="state" if state else "central", state=state,
                                       eligibility_text=" ".join(residuals), constraints=constraints))
    return slugs


def random_profile(rng):
    return {k: rng.choice(v) for k, v in VALUES.items() if rng.random() < 0.6}


def test_it_only_ever_moves_eligible_to_needs_checking(corpus):
    changed = 0
    for seed in range(8):
        changed += downgrade_only(corpus, random.Random(seed))
    assert changed >= 10, f"the generated cases paired only {changed} results"


def downgrade_only(corpus, rng):
    """Checks one generated corpus; returns how many results changed."""
    slugs = random_corpus(corpus, rng)
    changed = 0
    for _ in range(25):
        fields = random_profile(rng)
        profile = {**dict.fromkeys(PROFILE_KEYS), **fields, "other_facts": []}
        confidence = {k: "high" for k in fields}
        results = matcher.match(profile, [], rng.sample(slugs, 6), confidence, {k: str(v) for k, v in fields.items()})
        language = rng.choice(["en", "hi", "te"])
        explained = {"schemes": [{"slug": m["slug"], "status": m["status"], "reason": "From the model.",
                                  "citations": [], "relevant_unverified": []}
                                 for m in results if rng.random() < 0.5]}
        items = collect(results, explained, language)
        items_copy = copy.deepcopy(items)
        profile_copy = copy.deepcopy(profile)

        out = fact_pairing.apply(items, profile, confidence, language)

        assert items == items_copy and profile == profile_copy                     # inputs never change
        assert len(out) == len(items)
        for before, after in zip(items, out):
            assert after["match"] is before["match"]
            if after is before:
                continue
            changed += 1
            assert (before["status"], after["status"]) == ("eligible", "needs_checking")
            pair = after["fact_pair"]
            assert pair["condition"] in before["match"]["unverified_conditions"]
            assert fields.get(pair["fact_field"]) is not None and pair["fact_field"] != "age"
            assert pair["fact"] == generate._fact_value(pair["fact_field"], fields[pair["fact_field"]])
            assert not claims_eligibility(after["reason"], language)
            assert {k: v for k, v in after.items() if k not in ("status", "reason", "citations", "fact_pair")} == \
                   {k: v for k, v in before.items() if k not in ("status", "reason", "citations")}
        # After finalize(): never an upgrade, never a new not_eligible.
        statuses = {e["match"]["slug"]: e["status"] for e in finalize(items, profile, confidence=confidence,
                                                                      language=language)}
        for e in finalize(out, profile, confidence=confidence, language=language):
            was, now = statuses[e["match"]["slug"]], e["status"]
            assert now == was or (was, now) == ("eligible", "needs_checking")
    return changed


def test_the_checks_invariant_holds_through_match(corpus, monkeypatch, pairing_on):
    # conftest's checks_invariant fails the test if a needs_checking card has no
    # decisive row that didn't pass; here also every changed card has the row.
    changed = 0
    for seed in range(4):
        changed += invariant_through_match(corpus, monkeypatch, random.Random(100 + seed))
    assert changed >= 3, f"the generated searches changed only {changed} results"


def invariant_through_match(corpus, monkeypatch, rng):
    slugs = random_corpus(corpus, rng)
    changed = 0
    for _ in range(10):
        fields = random_profile(rng)
        Pipeline(monkeypatch, rng.sample(slugs, 6), {s: rng.choice(["llm", "fallback", "uncovered"]) for s in slugs},
                 **fields)
        language = rng.choice(["en", "hi", "te"])
        on = {r.slug: r for r in ask(language).results}
        monkeypatch.delenv("FACT_PAIRING")
        off = {r.slug: r for r in ask(language).results}
        monkeypatch.setenv("FACT_PAIRING", "1")
        assert on.keys() == off.keys()
        for slug, r in on.items():
            assert r.status == off[slug].status or (off[slug].status, r.status) == ("eligible", "needs_checking")
            if r.status != off[slug].status:
                changed += 1
                assert r.checks[:-1] == off[slug].checks and r.checks[-1].field == "other_condition"
    return changed


@pytest.mark.parametrize("state, status", [("Telangana", "not_eligible"), (None, "needs_checking")])
def test_a_result_that_is_not_eligible_is_returned_as_it_is(schemes, state, status):
    fields = dict(occupation="farmer", land_acres=2, **({"state": state} if state else {}))
    result, profile, confidence = matched("fx-ysrjk", **fields)
    assert result["status"] == status
    assert fact_pairing.pairs(result, profile, confidence)                   # it would pair, were it eligible
    items = collect([result], {"schemes": []}, "en")
    assert fact_pairing.apply(items, profile, confidence, "en")[0] is items[0]
