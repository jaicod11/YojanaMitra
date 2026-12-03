"""Quoted clauses without leading punctuation (main.clean_clause and
main.clean_reason, #28). Display only: matched_clause, and the clause a code
template quotes in a reason, lose the spaces and punctuation before their
first word (the ": " the parser left at an inline "Eligibility:" label, a
stray quote mark or dash). Brackets stay. What is left is still word for word
the scheme's text, and no status or check changes.

The scheme is written into the test corpus; understand(), retrieval,
explain() and phrase_question() are stubbed. No LLM, no model, nothing under
data/.
"""
import json

import pytest

from app import generate, main
from app.main import MatchRequest, clean_clause, clean_reason, match_schemes
from app.understand import PROFILE_KEYS

# The shape of the cached cases: the scheme's first eligibility chunk starts
# where the parser split at "Eligibility:".
RAW = ": Farmers in the state of Telangana who own agricultural land can apply."
CLEAN = "Farmers in the state of Telangana who own agricultural land can apply."


# ---------------------------------------------------------------------------
# clean_clause
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, cleaned", [
    (RAW, CLEAN),
    ('": Farmers in', "Farmers in"),
    ("  ; , . Farmers", "Farmers"),
    ("– The applicant", "The applicant"),
    ("— The applicant", "The applicant"),
    ("- The applicant", "The applicant"),
    ("' The applicant", "The applicant"),
    ("“The applicant”", "The applicant”"),           # only what comes before the first word
    ("‘The applicant’", "The applicant’"),
    ("\n\t: The applicant", "The applicant"),
    # left alone
    ("(a) AICTE-approved institutes", "(a) AICTE-approved institutes"),
    ("[1] The applicant", "[1] The applicant"),
    ("The applicant: a farmer, aged 18-60.", "The applicant: a farmer, aged 18-60."),
    ("1. The applicant", "1. The applicant"),
    (":", ":"),                                        # nothing would be left: unchanged
    ("“:”", "“:”"),
    ("", ""),
    (None, None),
])
def test_clean_clause(text, cleaned):
    assert clean_clause(text) == cleaned


@pytest.mark.parametrize("text", [RAW, '": x', "– y", "(a) z", "“w”", "x"])
def test_a_cleaned_clause_is_still_the_end_of_the_text(text):
    assert text.endswith(clean_clause(text))


# ---------------------------------------------------------------------------
# clean_reason: the clause a template quotes, in each language
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("language", ["en", "hi", "te"])
@pytest.mark.parametrize("raw, cleaned", [(RAW, CLEAN), ('": x y', "x y"), ("(a) x", "(a) x"), (CLEAN, CLEAN)])
def test_clean_reason_cleans_the_templates_quoted_clause(language, raw, cleaned):
    t = generate.FALLBACK[language]
    head = t["eligible"].format(passed="state (Telangana)")
    assert clean_reason(head + t["clause"].format(clause=raw)) == head + t["clause"].format(clause=cleaned)


@pytest.mark.parametrize("reason", [
    "Your age and state meet this scheme's rules: “: this stays”.",     # the model's words, not the template's
    "Needs checking: state (Telangana) checked out.",                   # a template with no clause
    "Every condition we could check is met: state. The scheme's first condition: “:”",   # nothing to keep
    "",
])
def test_clean_reason_leaves_everything_else(reason):
    assert clean_reason(reason) == reason


# ---------------------------------------------------------------------------
# Through POST /match
# ---------------------------------------------------------------------------

@pytest.fixture
def scheme(corpus):
    """A Telangana farmers' scheme whose first eligibility chunk starts ": "."""
    slug = corpus.add_scheme("fx-colon", level="state", state="Telangana", eligibility_text=f"Eligibility{RAW}",
                             constraints={"state": "Telangana", "occupation": ["farmer"]})
    chunk = {"chunk_id": f"{slug}::eligibility::000", "slug": slug, "scheme_name": "Fx Colon",
             "section": "eligibility", "text": f"Fx Colon — eligibility{RAW}", "raw_text": RAW,
             "state": "Telangana", "level": "state", "category": None}
    with open(corpus.chunks_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(chunk) + "\n")
    generate._chunks_by_slug.cache_clear()
    return slug


class Pipeline:
    """understand(), retrieval, explain() and phrase_question() stubbed.
    explain() answers with generate.py's template (as when no answer
    validates), or with an answer whose citation quotes the chunk."""

    def __init__(self, monkeypatch, slugs, explained):
        self.slugs, self.explained = slugs, explained
        profile = {**dict.fromkeys(PROFILE_KEYS), "other_facts": [], "occupation": "farmer", "state": "Telangana"}
        self.understood = {"search_query_en": "query", "profile": profile,
                           "confidence": {"occupation": "high", "state": "high"},
                           "evidence": {"occupation": "farmer", "state": "Telangana"},
                           "clarifying_question": None, "status": "ok"}
        monkeypatch.setattr(main, "understand", lambda text, language: self.understood)
        monkeypatch.setattr(main, "default_retriever", lambda: self)
        monkeypatch.setattr(main, "explain", self.explain)
        monkeypatch.setattr(main, "phrase_question", lambda field, language, refine=False: f"About {field}?")

    def search(self, query, k=10, mode="hybrid"):
        return [{"slug": slug, "evidence": {"text": f"{RAW} (overview)"}} for slug in self.slugs]

    def explain(self, profile, facts, matched, language):
        entries = []
        for m in matched:
            if self.explained == "uncovered":
                continue
            if self.explained == "fallback":
                reason, citations = generate.fallback_reason(m, language)
            else:
                reason = "Your state and occupation meet this scheme's rules."
                citations = [{"chunk_id": f"{m['slug']}::eligibility::000", "quote": RAW}]
            entries.append({"slug": m["slug"], "status": m["status"], "reason": reason, "citations": citations,
                            "relevant_unverified": [], "source": self.explained})
        return {"language": language, "schemes": entries, "_meta": None}


def ask(language):
    return match_schemes(MatchRequest(query="Tell me about schemes for me.", language=language)).model_dump()


@pytest.mark.parametrize("language", ["en", "hi", "te"])
@pytest.mark.parametrize("explained", ["fallback", "uncovered", "llm"])
def test_match_shows_the_clause_without_its_leading_colon(scheme, corpus, monkeypatch, language, explained):
    Pipeline(monkeypatch, [scheme], explained)
    [result] = ask(language)["results"]
    assert result["matched_clause"] == CLEAN
    record = corpus.scheme(scheme)
    assert result["matched_clause"] in RAW and result["matched_clause"] in record["eligibility_text"]
    if explained != "llm":                              # the template's reason quotes it too
        quoted = result["reason"].split("“", 1)[1].rstrip("”")
        assert quoted == CLEAN and quoted in record["eligibility_text"]


@pytest.mark.parametrize("language", ["en", "hi", "te"])
@pytest.mark.parametrize("explained", ["fallback", "uncovered", "llm"])
def test_only_the_quoted_text_changes(scheme, monkeypatch, language, explained):
    Pipeline(monkeypatch, [scheme, "fx-farmer-support", "fx-old-age-pension"], explained)
    cleaned = ask(language)
    with monkeypatch.context() as m:
        m.setattr(main, "clean_clause", lambda text: text)
        m.setattr(main, "clean_reason", lambda reason: reason)
        raw = ask(language)
    assert [r["status"] for r in cleaned["results"]] == [r["status"] for r in raw["results"]]
    for after, before in zip(cleaned["results"], raw["results"]):
        assert after["checks"] == before["checks"]
        assert {k: v for k, v in after.items() if k not in ("reason", "matched_clause")} == \
               {k: v for k, v in before.items() if k not in ("reason", "matched_clause")}
        assert before["matched_clause"].endswith(after["matched_clause"])
    colon = next(r for r, b in zip(cleaned["results"], raw["results"]) if r["slug"] == scheme)
    assert colon["matched_clause"] == CLEAN
    assert next(b for b in raw["results"] if b["slug"] == scheme)["matched_clause"] == RAW
    assert {k: v for k, v in cleaned.items() if k != "results"} == {k: v for k, v in raw.items() if k != "results"}
