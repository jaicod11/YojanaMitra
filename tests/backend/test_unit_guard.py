"""app/unit_guard.py: drops a number that ignored a unit its evidence states.

The last tests are property-style. Over generated profiles, the guard only
ever removes information, so a matcher status can only stay the same or
become needs_checking. It never becomes eligible or not_eligible.
"""
import copy
import logging
import random

import pytest

from app import unit_guard
from app.matcher import RULES, _Context, evaluate_scheme
from app.postprocess import collect, finalize
from app.understand import PROFILE_KEYS


def understood(value_field=None, value=None, evidence=None, **more):
    """An understand() result with one numeric field and its evidence."""
    profile = {**dict.fromkeys(PROFILE_KEYS), "other_facts": [], **more}
    confidence, ev = {k: "high" for k in more}, {k: k for k in more}
    if value_field:
        profile[value_field] = value
        confidence[value_field] = "high"
        ev[value_field] = evidence
    return {"search_query_en": "x", "profile": profile, "confidence": confidence, "evidence": ev,
            "clarifying_question": None, "status": "ok"}


@pytest.mark.parametrize("field, value, evidence, rule", [
    ("annual_income_inr", 8000, "I earn 8,000 a month", "monthly"),
    ("annual_income_inr", 8000, "I earn 8,000 per month", "monthly"),
    ("annual_income_inr", 8000, "my monthly salary is 8,000", "monthly"),
    ("annual_income_inr", 8000, "salary Rs 8,000 p.m.", "monthly"),
    ("annual_income_inr", 8000, "earn 8 thousand a month", "monthly"),
    ("annual_income_inr", 100000, "earn 1 lakh a month", "monthly"),
    ("annual_income_inr", 8000, "महीने के 8 हज़ार कमाता हूँ", "monthly"),
    ("annual_income_inr", 8000, "8000 रुपये माह", "monthly"),
    ("annual_income_inr", 8000, "నెలకు 8000 రూపాయలు", "monthly"),
    ("annual_income_inr", 2, "we earn 2 lakh a year", "lakh_crore"),
    ("annual_income_inr", 3, "income is 3 crore", "lakh_crore"),
    ("annual_income_inr", 2, "2 लाख सालाना", "lakh_crore"),
    ("annual_income_inr", 2, "సంవత్సరానికి 2 లక్షలు", "lakh_crore"),
    ("land_acres", 2, "I own 2 hectares", "hectare"),
    ("land_acres", 2.5, "own 2.5 hectares of land", "hectare"),
    ("land_acres", 2, "मेरे पास 2 हेक्टेयर ज़मीन है", "hectare"),
    ("land_acres", 2, "నాకు 2 హెక్టార్ల భూమి ఉంది", "hectare"),
])
def test_a_number_that_ignored_its_unit_is_dropped(field, value, evidence, rule):
    guarded, drops = unit_guard.apply(understood(field, value, evidence))
    assert drops == [{"field": field, "rule": rule, "reason": unit_guard.REASONS[rule]}]
    assert guarded["profile"][field] is None
    assert field not in guarded["confidence"] and field not in guarded["evidence"]


@pytest.mark.parametrize("field, value, evidence", [
    ("annual_income_inr", 96000, "I earn 8,000 a month"),                 # x12, as it should be
    ("annual_income_inr", 96000, "earn 8 thousand a month"),
    ("annual_income_inr", 96000, "earn 8,000 a month, about 96,000 a year"),
    ("annual_income_inr", 200000, "we earn 2 lakh a year"),
    ("annual_income_inr", 180000, "earns about 1.8 lakh a year"),
    ("annual_income_inr", 96000, "I earn 96,000 a year"),                 # no unit to ignore
    ("annual_income_inr", 500, "I earn 500 a day"),                       # a unit the guard doesn't read
    ("land_acres", 4.942, "I own 2 hectares"),                            # x2.471
    ("land_acres", 2, "I own 2 acres"),
    ("land_acres", 5, "2 hectares, about 5 acres"),                       # within 2% of 2 x 2.471
])
def test_a_number_that_kept_its_unit_is_kept(field, value, evidence):
    original = understood(field, value, evidence)
    guarded, drops = unit_guard.apply(original)
    assert drops == []
    assert guarded == original


def test_only_income_and_land_are_guarded():
    """An age next to "lakh" in its evidence is not an income."""
    u = understood("age", 45, "I am 45 and earn 2 lakh")
    assert unit_guard.apply(u)[1] == []


def test_the_input_is_never_changed():
    """understand() hands out dicts its cache still holds."""
    original = understood("annual_income_inr", 8000, "I earn 8,000 a month", state="Bihar")
    original["evidence_en"] = {"annual_income_inr": "I earn 8,000 a month"}
    snapshot = copy.deepcopy(original)
    guarded, _ = unit_guard.apply(original)
    assert original == snapshot
    assert "annual_income_inr" not in guarded["evidence_en"]
    assert guarded["profile"]["state"] == "Bihar" and guarded["confidence"]["state"] == "high"


def test_a_drop_is_logged_with_field_and_reason_never_the_text_or_value(caplog):
    text = "I earn 8,000 a month from my tea stall"
    with caplog.at_level(logging.INFO, logger="yojanamitra.unit_guard"):
        unit_guard.apply(understood("annual_income_inr", 8000, text))
    assert caplog.messages == ["unit guard dropped annual_income_inr: a monthly figure not multiplied by 12"]
    assert all(t not in caplog.text for t in (text, "tea stall", "8,000", "8000"))


@pytest.mark.parametrize("value, on", [("1", True), (" 1 ", True), ("0", False), ("true", False), ("", False)])
def test_the_flag_is_on_only_for_1(monkeypatch, value, on):
    monkeypatch.setenv("UNIT_GUARD", value)
    assert unit_guard.enabled() is on


def test_the_flag_is_off_by_default():
    assert unit_guard.enabled() is False


# ---------------------------------------------------------------------------
# Property: the guard only removes information
# ---------------------------------------------------------------------------

EVIDENCE = [
    ("annual_income_inr", "I earn {n:,} a month", lambda n: [n, n * 12]),
    ("annual_income_inr", "we earn {k} lakh a year", lambda k: [k, k * 100000]),
    ("annual_income_inr", "our family income is {n:,} a year", lambda n: [n]),
    ("annual_income_inr", "I earn {n:,}", lambda n: [n]),
    ("land_acres", "I own {k} hectares", lambda k: [k, round(k * 2.471, 3)]),
    ("land_acres", "I own {k} acres", lambda k: [k]),
    ("land_acres", "we farm {k} acres on lease", lambda k: [k]),
]


@pytest.fixture
def schemes(corpus):
    """Income and land conditions of every kind the matcher has."""
    corpus.add_scheme("fx-income-individual", constraints={"income": {"max_annual_inr": 200000, "basis": "individual"},
                                                           "age": {"min": 18, "max": 60}})
    corpus.add_scheme("fx-land-range", constraints={"land": {"min_acres": 1.0, "max_acres": 10.0},
                                                    "occupation": ["farmer"]})
    return ["fx-farmer-support", "fx-old-age-pension", "fx-income-individual", "fx-land-range",
            "fx-disability-pension", "fx-bocw-education"]


def random_understanding(rng):
    more = {k: v for k, v in (("age", rng.randint(16, 90)), ("state", rng.choice(["Andhra Pradesh", "Kerala"])),
                              ("occupation", rng.choice(["farmer", "tailor"])), ("bpl_household", True))
            if rng.random() < 0.7}
    u = understood(**more)
    for field in ("annual_income_inr", "land_acres"):
        if rng.random() < 0.8:
            f, template, values = rng.choice([e for e in EVIDENCE if e[0] == field])
            base = rng.choice([1, 2, 3, 5, 8]) if "lakh" in template or "acres" in template or "hectares" in template \
                else rng.choice([4000, 8000, 12000, 50000, 150000])
            u["profile"][f] = rng.choice(values(base))
            u["confidence"][f] = rng.choice(["high", "medium", "low"])
            u["evidence"][f] = template.format(n=base, k=base)
    return u


def statuses(u, slugs):
    ctx = _Context(u["profile"], [], u["confidence"], u["evidence"], frozenset(RULES))
    return [{"rank": i, **evaluate_scheme(slug, ctx)} for i, slug in enumerate(slugs, 1)]


def test_the_guard_never_produces_eligible_or_not_eligible(schemes):
    rng = random.Random(20261128)
    moved = {}
    for _ in range(1500):
        u = random_understanding(rng)
        guarded, drops = unit_guard.apply(u)

        # Only removes: every guarded value is the original or null.
        for key, value in guarded["profile"].items():
            assert value == u["profile"][key] or value is None
        assert set(guarded["confidence"]) <= set(u["confidence"])
        assert set(guarded["evidence"]) <= set(u["evidence"])

        before, after = statuses(u, schemes), statuses(guarded, schemes)
        for b, a in zip(before, after):
            assert a["status"] in (b["status"], "needs_checking"), (b["status"], a["status"], drops)
            # Condition by condition, a result can only become unknown.
            for cb, ca in zip(b["conditions"], a["conditions"]):
                assert ca["result"] in (cb["result"], "unknown")
            if a["status"] != b["status"]:
                moved[(b["status"], a["status"])] = moved.get((b["status"], a["status"]), 0) + 1

        # And through post-processing, as /match returns it (templates stand in for the LLM).
        final_before = finalize(collect(before, {"schemes": []}, "en"), u["profile"], confidence=u["confidence"])
        final_after = finalize(collect(after, {"schemes": []}, "en"), guarded["profile"],
                               confidence=guarded["confidence"])
        by_slug = {e["match"]["slug"]: e["status"] for e in final_before}
        for e in final_after:
            assert e["status"] in (by_slug[e["match"]["slug"]], "needs_checking")

    # The generator reaches both moves the guard can cause.
    assert moved.get(("eligible", "needs_checking"), 0) > 0
    assert moved.get(("not_eligible", "needs_checking"), 0) > 0
    assert set(moved) <= {("eligible", "needs_checking"), ("not_eligible", "needs_checking")}
