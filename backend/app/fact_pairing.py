"""Fact pairing: an eligible scheme whose unchecked conditions are clearly
about something the person told us becomes needs_checking.

Why. explain()'s relevance check (path 5, generate.py) pairs a fact with an
unchecked condition, and turns an eligible scheme into needs_checking, only
when the LLM's answer for that scheme passes validation. When it doesn't (the
fallback template) or the scheme is past the five explain() covers, nothing
pairs them. So a status depended on whether an answer validated: one
cached search, made in three languages, gave rythu-bima as needs_checking in
Hindi (the model paired "land acres: 2" with "The applicant must own some
piece of agricultural land under his/her name.") and eligible in English and
Telugu, where both answers failed validation (CHANGES_SINCE_FREEZE.md #26).
This module makes that pairing in code, the same in every language.

The rule, for each result that is eligible after explain():
- the conditions read are its unverified conditions, the ones "Conditions
  to check" lists (postprocess.caveats_for) first;
- a condition pairs with a profile field when it contains one of that
  field's words (KEYWORDS) and the person gave the field;
- a field a passed condition of this scheme already covers is skipped, as
  path 5's validator skips a fact that was checked and passed
  (generate._CHECKED_KEYS);
- a result finalize() will downgrade anyway (a stricter limit among its
  caveats) is left to finalize(), with its own reason and row;
- no age: in the cached queries every age pair was a condition about
  someone else ("The age of the deceased breadwinner must have been more
  than 18 years…"), and a scheme with an age rule already checks the
  person's age.

A paired result becomes needs_checking. Its reason becomes generate.py's
needs-checking template, so it no longer says every condition was met, and
its citations are that template's. The pair goes in "fact_pair", the same
{condition, fact, fact_field} shape as explain()'s relevant_unverified, and
main.status_check shows it as the same "other_condition" row path 5 gives.
Scheme conditions are English, so the result is the same whatever the
search's language.

Downgrade-only: eligible -> needs_checking, nothing else. A result that is
not eligible is returned as it is, and nothing here produces not_eligible.
Inputs are never changed.

Off by default. app/main.py applies it, between postprocess.collect() and
finalize(), only when the environment variable FACT_PAIRING is "1"
(CLAUDE.md rule 2).
"""
import os
import re

from app.generate import _CHECKED_KEYS, _fact_value, _passed, fallback_reason
from app.postprocess import caveats_for

FLAG = "FACT_PAIRING"

# The words that make a condition clearly about a profile field. Matched in
# the scheme's condition text, which is English. SC, ST and OBC only in
# capitals, so "st" and "sc" inside other words never count.
KEYWORDS = {
    "land_acres": re.compile(r"\b(?:agricultural land|lands?|acres?|hectares?|pattadars?)\b", re.I),
    "annual_income_inr": re.compile(r"\b(?:incomes?|salary|salaries|earnings?)\b", re.I),
    "disability_percent": re.compile(r"\b(?:disability|disabilities|PwDs?)\b|%", re.I),
    "caste_category": re.compile(r"\b(?:SCs?|STs?|OBCs?)\b|\b(?i:castes?)\b"),
}


def enabled():
    """True only when FACT_PAIRING is exactly "1"."""
    return os.getenv(FLAG, "").strip() == "1"


def _given(value):
    return value is not None and value != [] and value != ""


def pairs(result, profile, confidence=None):
    """[(condition, field)] for each unverified condition of a matcher result
    that is clearly about a field the person gave and no passed condition
    covers. Conditions in caveats_for's order first, then the rest, each
    once; within a condition, fields in KEYWORDS order.

    Empty when finalize() will downgrade the result anyway (a stricter limit
    in its caveats): that path has its own reason and row, and they stay."""
    covered = {key for c in _passed(result) for key in _CHECKED_KEYS.get(c["field"], ())}
    fields = [key for key in KEYWORDS if key not in covered and _given(profile.get(key))]
    if not fields:
        return []
    shown, trigger = caveats_for(result, profile, confidence)
    if trigger:
        return []
    conditions = list(dict.fromkeys([*shown, *(result.get("unverified_conditions") or [])]))
    return [(condition, key) for condition in conditions for key in fields if KEYWORDS[key].search(condition)]


def apply(items, profile, confidence, language):
    """postprocess.collect()'s items, with each eligible one that pairs
    turned into needs_checking. New dicts; the items given are not changed."""
    out = []
    for item in items:
        found = pairs(item["match"], profile, confidence) if item["status"] == "eligible" else []
        if not found:
            out.append(item)
            continue
        condition, key = found[0]
        reason, citations = fallback_reason({**item["match"], "status": "needs_checking"}, language)
        out.append({**item, "status": "needs_checking", "reason": reason, "citations": citations,
                    "fact_pair": {"condition": condition, "fact": _fact_value(key, profile[key]), "fact_field": key}})
    return out
