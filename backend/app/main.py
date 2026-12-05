"""HTTP API over the frozen pipeline: understand -> retrieval -> match -> explain.

    uvicorn app.main:app --app-dir backend --port 8000

POST /match takes {"query", "language", "answers", "corrections"} (and the
older "clarification", which counts as one answer with no field) and returns
the shape the frontend expects: profile_confidence, clarifying_question,
clarifying_field, notice and results.

Follow-ups: up to three questions per search, never the same field twice
(app/answers.py). A reply for age, income, land or disability that holds
exactly one number is read in code as that field, and becomes a correction
with the reply as its evidence. Every other reply is appended to the query,
and the whole pipeline runs again on the combined text. When the matcher's
pick was already asked, the next field is picked from a copy of the matches
with the asked fields taken out of each scheme's blocking_fields (see
unasked_matches); the 0.5 minimum score still applies.

GET /health returns {"status": "ok"}. Only a request whose X-Health-Token
header matches HEALTH_TOKEN also gets the feature flags, as {"flags":
{"UNIT_GUARD": true, "DOB_AGE": false, "FACT_PAIRING": false}}
(FEATURE_FLAGS), and each LLM provider's key state (keys available, cooling
down, retired; last failure), without calling any model.

Limits for a public URL (app/limits.py; every number from the environment):
POST /match runs at most MAX_CONCURRENT_MATCH pipelines at once (503 "busy"
beyond), takes RATE_LIMIT_PER_MINUTE and RATE_LIMIT_PER_DAY requests per
client IP (429), and lets at most GLOBAL_DAILY_CAP requests a UTC day make
LLM calls (429; an answer entirely from the caches never counts). Each
refusal is {"detail": message in the request's language, "reason": "busy" |
"minute" | "day" | "cap"} with a Retry-After header. The client IP is the
connection's, or X-Forwarded-For's last entry when the connection comes from
a proxy in TRUSTED_PROXY_IPS. A request under the limits gets exactly the
response it got before: the limits sit in match_endpoint, around
match_schemes, and read nothing the pipeline returns. An unknown language is
a 422 (it used to run in English).

Logging: the provider pool's lines (every failed attempt, every answer, key
cooldowns) and failures this module swallows go to the "yojanamitra" loggers,
written in uvicorn's format once the server starts (see lifespan). At start-up,
one line names every feature flag and whether it is on ("flags: UNIT_GUARD=off
DOB_AGE=on"): names and on/off only.

Everything this module adds sits outside the frozen components
(understand.py, retrieval.py, matcher.py, generate.py), which it only calls:

- results carry the scheme record's documents (documents_text split into
  items), apply_url (its myScheme page), last_updated and source_url, and are
  sorted eligible, then needs_checking, then not_eligible, each group by how
  certain the verdict is (see sort_key)
- an eligible scheme that still has unverified conditions says so in its
  reason and lists them in "caveats"; when one of them states a stricter
  bound than the matcher checked and the person's answers do not settle it,
  the status drops to needs_checking (see app/postprocess.py)
- notice: when the person names a scheme ("... Yojana", "... Card") that no
  scheme name in the corpus matches, the answer says so instead of silently
  showing other schemes
- matched_clause: the clause the explanation cites, or the chunk retrieval
  matched on
- checks: each typed condition the matcher checked (fails, then passes,
  then unknowns) with the person's value and the scheme's own rule text,
  flagged rule_verbatim like the other verbatim flags. A needs_checking
  scheme that no typed condition explains gets one more decisive "unknown"
  row naming why (no_checkable_rules, nothing_about_you, registration_gate,
  other_condition or stricter_limit), so a card never shows "needs checking"
  over rows that all passed. Display only: built after the status, read by
  nothing (see scheme_checks and status_check)
- results beyond the five explain() covers get generate.py's code-written
  template, so every result has a reason (app/postprocess.collect)
- caveats_verbatim / unverified_verbatim flag, entry by entry, whether a
  condition appears verbatim in the scheme's eligibility_text (extraction
  asks for verbatim residuals but does not enforce it). The matcher's fixed
  "requires a dependent" line is not scheme text: it is left out of
  unverified_conditions and reported as requires_dependent_note instead
- unit guard (app/unit_guard.py, off unless UNIT_GUARD=1): right after
  understand(), on a copy, it drops a number that ignored a unit its own
  evidence states (a monthly income not x12, "2 lakh" kept as 2, hectares
  kept as acres). Drop-only: it can move a status to needs_checking, never
  to eligible or not_eligible
- corrections (app/corrections.py): the request's optional {field: value}
  fixes, applied after the unit guard, on a copy, before retrieval and
  matching. A set value enters at high confidence, with evidence that is
  never more decisive than the same number typed in the description; null
  removes a field. A changed or removed state or occupation adds a line to
  the retrieval query. With no corrections, nothing here changes
- date of birth (app/dob.py, off unless DOB_AGE=1): after the unit guard,
  an empty age is worked out from a date of birth in the description (with
  a birth cue in its sentence and no relative named there), and a date
  replying to the age question counts as an age (app/answers.py). An
  ambiguous day/month order that changes the age gives confidence "low",
  which the matcher never uses. Before the corrections, so an explicit one
  wins
- profile_confidence carries, per field, the words it came from (evidence,
  when they occur in what the person wrote) and whether the person corrected
  it or code worked it out (source)
- fact pairing (app/fact_pairing.py, off unless FACT_PAIRING=1): between
  collect() and finalize(), an eligible scheme with an unchecked condition
  clearly about a field the person gave (land, income, disability, caste)
  becomes needs_checking, with the same "other_condition" row explain()'s
  pairs give. Downgrade-only, and the same in every language
- quoted clauses (clean_clause): matched_clause, and the clause a template
  reason quotes, lose leading punctuation the parser left (": Farmers in the
  state…"). Display only
- single flight (match_schemes): identical requests running at the same
  time share one pipeline run; a repeat waits for the first (at most
  SINGLE_FLIGHT_WAIT_S) and then answers from the caches it wrote, so a
  "Try again" after a timeout makes no new LLM call

CORS: the browser calls POST /match directly, so the frontend's origin must be
listed in ALLOWED_ORIGINS (see .env.example).

Degraded mode: if no LLM provider answers, understand() and explain() fail
over to an empty profile and the code-written templates, so /match still
returns the matched schemes with reasons.
"""
import copy
import hashlib
import inspect
import json
import logging
import os
import re
import threading
from contextlib import asynccontextmanager
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from uvicorn.logging import DefaultFormatter

from app import answers as answers_module
from app import corrections as corrections_module
from app import dob
from app import fact_pairing
from app import generate
from app import limits
from app import matcher as matcher_module
from app import unit_guard
from app.understand import _norm as normalise_span
from app.generate import explain
from app.postprocess import caveats_for, collect, finalize, is_grounded
from app.matcher import match, select_clarifying_field
from app.retrieval import default_retriever
from app import understand as understand_module
from app.understand import PROFILE_KEYS, UnderstandError, phrase_question, provider_status, understand

ROOT = Path(__file__).resolve().parents[2]
SCHEMES_DIR = ROOT / "data" / "interim" / "schemes"
TOP_K = 10
MAX_QUERY_CHARS = 2000
LANGUAGES = ("en", "hi", "te", "ta", "bn")
log = logging.getLogger("yojanamitra.api")

# ALLOWED_ORIGINS may be set in the environment or in the repo-root .env; a
# variable already set in the environment wins.
load_dotenv(ROOT / ".env")
# CORS: exact origins only, comma-separated in ALLOWED_ORIGINS. The default is
# the Lovable dev server on this machine. At deploy time, add the deployed
# frontend's origin, e.g.
#   ALLOWED_ORIGINS=http://localhost:8080,https://<deployed-frontend-domain>   # <-- fill in at deploy time
DEFAULT_ORIGINS = "http://localhost:8080"


def allowed_origins(raw):
    """The exact origins in an ALLOWED_ORIGINS value. Unset or blank means
    DEFAULT_ORIGINS, as for every other setting (deploy/backend.env lists
    each variable with no value)."""
    origins = [o.strip().rstrip("/") for o in (raw or "").split(",") if o.strip()] or [DEFAULT_ORIGINS]
    if any("*" in o for o in origins):
        raise ValueError("ALLOWED_ORIGINS must list exact origins; wildcards are not allowed")
    return origins


ALLOWED_ORIGINS = allowed_origins(os.getenv("ALLOWED_ORIGINS"))

# The limits for a public URL (app/limits.py), read once at start-up from the
# environment (or .env); blank or unset means the default.
LIMITS = limits.Guard(limits.Settings.from_env())


def install_call_gate(module=understand_module):
    """Every LLM call in the app goes through understand._generate
    (understand, explain and phrase_question look it up when they call it).
    Wrapped at run time, so the global daily cap counts a /match request at
    its first LLM call; understand.py itself is unchanged. Outside
    match_endpoint the wrapper passes every call straight through. Installing
    twice wraps once."""
    module._generate = limits.call_gate(module._generate)


install_call_gate()

# matcher.py adds this fixed sentence to unverified_conditions when a scheme
# requires a dependent. It is not scheme text, so it is reported as a flag
# instead. Fail at startup if matcher.py's wording ever drifts from this copy.
DEPENDENT_NOTE = "the scheme requires a dependent (see the scheme text)"
assert DEPENDENT_NOTE in inspect.getsource(matcher_module.evaluate_scheme), "matcher.py's dependent note changed"

# bge-m3 and the FAISS index are shared mutable state; retrieval and matching
# (which embeds occupations and other_facts) run one at a time.
_EMBED_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# Scheme records
# ---------------------------------------------------------------------------

@lru_cache(maxsize=None)
def scheme_record(slug):
    path = SCHEMES_DIR / f"{slug}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


# "Aadhaar CardLandholding papers" (items run together), "Claim Form1. Death
# Certificate2. Aadhar Card" (numbered) and "Aadhar card.Address proof." (one
# sentence each) all occur in the corpus.
_DOC_NUMBER = re.compile(r"(?:(?<=[a-z.)])|(?<=^))\s*\d{1,2}[.)]\s*(?=[A-Z])")
_DOC_SENTENCE = re.compile(r"(?<!\bi\.e)(?<!\be\.g)(?<!\betc)(?<!\bviz)(?<!\bNo)(?<!\bMr)(?<!\bMrs)(?<!\bDr)"
                           r"(?<!\bSmt)(?<!\bRs)\.\s+(?=[A-Z0-9])")
# A period between two items ("...NDMC.Group photo"), but not inside initials
# such as "M.Sc"; or no period at all ("Aadhaar CardLandholding papers").
_DOC_RUN_ON = re.compile(r"(?<!\b[A-Z])(?<=[A-Za-z0-9)])\.(?=[A-Z][a-z]|[A-Z]{2,}[\s/])"
                         r"|(?<=[a-z)])(?=[A-Z][a-z]|[A-Z]{2,}[\s/])")
_DOC_BULLET = re.compile(r"[\r\n•▪●]+")
_DOC_HEADER = re.compile(r"^(?:indicative\s+|required\s+|necessary\s+)?documents?(?:\s+required|\s+needed|\s+list)?$"
                         r"|^list of documents$|documents required$", re.I)
# "TS Rythu Bheema Pathakam Documents Required Claim Form" -> "Claim Form"
_DOC_LEAD_IN = re.compile(r"^.{0,60}?documents?\s+(?:required|needed|list)\s*(?=[A-Z])", re.I)
# A number after a word that names a numbered thing belongs to the item:
# "Passing certificate of class 12.Date of Birth Certificate", "Form 14. B.",
# "as per Annexure 1.Along with", "No. 5. Bank passbook". The items still split
# there, but the number stays with the item before it. That holds when a space
# separates word and number, unless the number continues the list's own
# numbering ("1. Aadhaar 2. Mobile No 3. Photo"). Glued to the word ("Claim
# Form1. Death Certificate2.") it is list numbering, as before.
_NAMES_A_NUMBER = re.compile(r"\b(?:class|standard|std|form|annexure|annex|appendix|schedule|section|rule|article|"
                             r"chapter|clause|para|paragraph|grade|semester|no)\.?$", re.I)


def _split_list_numbers(text):
    """_DOC_NUMBER.split(text), except that a number belonging to the item
    before it stays on that item."""
    pieces, start, last = [], 0, None
    for m in _DOC_NUMBER.finditer(text):
        number = re.search(r"\d+", m.group()).group()
        piece = text[start:m.start()]
        spaced = m.group()[:1].isspace()
        if spaced and _NAMES_A_NUMBER.search(piece) and not (last is not None and int(number) == last + 1):
            # "class 12": the number is part of this item; keep a ")" that closes a "(" in it.
            closes = m.group().rstrip().endswith(")") and piece.count("(") > piece.count(")")
            pieces.append(f"{piece} {number}{')' if closes else ''}")
        else:
            pieces.append(piece)
            last = int(number)
        start = m.end()
    pieces.append(text[start:])
    return pieces


def split_documents(text):
    """documents_text as a list of items."""
    if not text or not text.strip():
        return []
    parts = [text]
    for split in (_DOC_BULLET.split, _split_list_numbers, _DOC_SENTENCE.split, _DOC_RUN_ON.split):
        parts = [piece for part in parts for piece in split(part)]
    items = []
    for i, p in enumerate(parts):
        p = re.sub(r"\s+", " ", p or "").strip(" .;:,-–—")
        if i == 0:
            p = _DOC_LEAD_IN.sub("", p).strip(" .;:,-–—")
        if len(p) < 3 or _DOC_HEADER.search(p) or p.lower() in {"documents", "document"}:
            continue
        if p not in items:
            items.append(p)
    return items


# ---------------------------------------------------------------------------
# "We couldn't find a scheme called ..."
# ---------------------------------------------------------------------------

_SCHEME_WORD = r"Yojanas?|Yojnas?|Yojane|Schemes?|Cards?|Nidhi|Bima|Bheema|Beema"
_NAMED_SCHEME = re.compile(rf"((?:[A-Z][\w'’\-]*\s+){{1,6}}(?:{_SCHEME_WORD}))\b")
# Words too common to identify a scheme by.
_WEAK_TOKENS = {"scheme", "schemes", "yojana", "yojna", "yojanas", "yojane", "card", "cards", "nidhi", "bima",
                "bheema", "beema", "the", "of", "for", "and", "a", "an", "to", "in", "state", "government",
                "govt", "national", "pradhan", "mantri", "mukhya", "chief", "minister", "new", "india", "indian"}


def _name_tokens(name):
    return [t for t in re.findall(r"[\w’']+", (name or "").lower()) if t not in _WEAK_TOKENS and len(t) > 2]


@lru_cache(maxsize=1)
def _corpus_name_tokens():
    return [set(_name_tokens(scheme_record(p.stem).get("scheme_name"))) for p in SCHEMES_DIR.glob("*.json")]


def _matches_corpus(candidate):
    """True when some scheme name covers every distinctive word of candidate."""
    tokens = _name_tokens(candidate)
    if not tokens:
        return True                       # nothing distinctive to look up
    for name in _corpus_name_tokens():
        if all(any(t == n or SequenceMatcher(None, t, n).ratio() >= 0.82 for n in name) for t in tokens):
            return True
    return False


def unknown_scheme_name(*texts):
    """A scheme the person named that no scheme name in the corpus matches."""
    seen = []
    for text in texts:
        for m in _NAMED_SCHEME.finditer(text or ""):
            name = re.sub(r"\s+", " ", m.group(1)).strip()
            if name.lower() not in [s.lower() for s in seen]:
                seen.append(name)
    return next((name for name in seen if not _matches_corpus(name)), None)


# The notice in the search's language. ta and bn get English, as they do for
# the code-written reasons (generate.TEMPLATE_LANGUAGES). The English text is
# the one this notice always had; the hi and te texts are listed for review in
# docs/TRANSLATIONS_REVIEW.md. Text only: nothing reads it to decide a status.
NOTICE = {
    "en": "We couldn't find a scheme called {name}. Here are schemes that may fit your situation.",
    "hi": "{name} नाम की कोई योजना हमें नहीं मिली। नीचे कुछ योजनाएँ दी गई हैं जो आपकी स्थिति में काम आ सकती हैं।",
    "te": "{name} అనే పథకం మాకు దొరకలేదు. మీ పరిస్థితికి సరిపోయే కొన్ని పథకాలు కింద ఇచ్చాం.",
}


def scheme_notice(name, language):
    """The notice for a scheme the person named that the corpus doesn't have,
    in their language, or in English for any other language."""
    return NOTICE.get(language, NOTICE["en"]).replace("{name}", name)


# ---------------------------------------------------------------------------
# "From your words": the evidence shown next to each understood field
# ---------------------------------------------------------------------------

def shown_evidence(evidence, text):
    """understand()'s evidence for one field, if every span occurs in what the
    person wrote (compared as understand.validate compares: case and edge
    punctuation ignored); several spans are joined with " … ". None when a
    span comes from the English translation of non-English input instead, so
    a translation is never presented as the person's own words."""
    spans = evidence if isinstance(evidence, list) else [evidence]
    spans = [s.strip() for s in spans if isinstance(s, str) and s.strip()]
    written = normalise_span(text)
    if not spans or not all(normalise_span(s) in written for s in spans):
        return None
    return " … ".join(spans)


def unasked_matches(matched, asked):
    """A copy of match()'s results with the fields already asked taken out of
    every scheme's blocking_fields, for picking the next follow-up question.
    matched itself is left as it is: the results, their reasons and the
    response are built from it. select_clarifying_field() on the copy keeps
    its own rules (top 10, weight 1/rank, 0.5 minimum score)."""
    unasked = copy.deepcopy(matched)
    for r in unasked:
        r["blocking_fields"] = {f: kind for f, kind in r["blocking_fields"].items() if f not in asked}
    return unasked


# matcher.evaluate_scheme joins a rule's list of provenance spans with this.
RULE_SPAN_SEPARATOR = " | "
CHECK_ORDER = {"fail": 0, "pass": 1, "unknown": 2}


def rule_quote(span, scheme_text):
    """(the rule's text to quote, whether it is word for word in scheme_text),
    from a condition's source_span. A span the matcher joined from several
    (" | ") is checked part by part and shown joined with " … ", since the
    joined string itself never occurs in the scheme's text. (None, False)
    when there is no span."""
    if not isinstance(span, str) or not span.strip():
        return None, False
    if is_grounded(span, scheme_text):
        return span, True
    parts = [p.strip() for p in span.split(RULE_SPAN_SEPARATOR) if p.strip()]
    if len(parts) < 2:
        return span, False
    return " … ".join(parts), all(is_grounded(p, scheme_text) for p in parts)


def scheme_checks(conditions, scheme_text):
    """The card's "How we checked this": one Check per typed condition match()
    evaluated, fails first, then passes, then unknowns, each group in the
    matcher's order. Display only: it reads the conditions and changes
    nothing."""
    checks = []
    for c in conditions:
        text, verbatim = rule_quote(c.get("source_span"), scheme_text)
        checks.append(Check(field=c["field"], outcome=c["result"], your_value=c.get("profile_value"),
                            rule_text=text, rule_verbatim=verbatim, decisive=c.get("decisive", True) is not False))
    return sorted(checks, key=lambda check: CHECK_ORDER[check.outcome])


def status_check(entry, profile, confidence, scheme_text):
    """The row that says why a scheme needs checking when none of its typed
    conditions does, or None. Without it the card would show "needs checking"
    over rows that all say "Passed". One row, for the path that set the
    status:

    - no_checkable_rules: the scheme has no constraint record, or its
      extraction failed, so the matcher checked nothing
    - nothing_about_you: no decisive pass but the state (person_level_pass)
    - registration_gate: board registration is the only check about the
      person, and the scheme has conditions of its own (bocw_gate); rule_text
      is the first of them listed in caveats, else the first
    - other_condition: something the person said bears on a condition that
      isn't checked: the matcher's residual_touch (its closest pair),
      explain()'s relevant_unverified (its first pair), or fact_pairing's
      pair (FACT_PAIRING=1), which has relevant_unverified's shape, so a
      scheme reads the same whether explain() or fact_pairing paired it
    - stricter_limit: an unchecked condition states a stricter bound than a
      passed check and the person's answers don't settle it (finalize's
      downgrade; caveats_for recomputes its trigger from the same inputs)

    Outcome "unknown", decisive. your_value is what the person said, as
    generate.py words a fact (e.g. "annual income ₹1,50,000"), or None.
    Display only: read after the status is set, and it changes nothing."""
    m = entry["match"]
    if entry["status"] != "needs_checking" or any(
            c.get("decisive", True) is not False and c["result"] != "pass" for c in m.get("conditions") or []):
        return None
    field, said, rule = None, None, None
    if m["status"] == "needs_checking":
        if m.get("note"):                            # set only when there is no record to check
            field = "no_checkable_rules"
        elif m["reason"] == matcher_module.NOTHING_ABOUT_YOU:
            field = "nothing_about_you"
        elif m["reason"] == matcher_module.GATE_ONLY_REASON:
            own = m.get("own_conditions") or []
            field, rule = "registration_gate", next((x for x in own if x in entry["caveats"]), own[0] if own else None)
        elif m.get("residual_touches"):
            touch = max(m["residual_touches"], key=lambda t: t["similarity"])
            field, said, rule = "other_condition", touch["other_fact"], touch["residual"]
    elif m["status"] == "eligible":
        explanation = entry.get("explanation") or {}
        if explanation.get("status") == "needs_checking" and explanation.get("relevant_unverified"):
            pair = explanation["relevant_unverified"][0]
            field, said, rule = "other_condition", pair["fact"], pair["condition"]
        elif pair := entry.get("fact_pair"):         # fact_pairing: only ever on a result still eligible
            field, said, rule = "other_condition", pair["fact"], pair["condition"]
        elif trigger := caveats_for(m, profile, confidence)[1]:
            value = profile.get(trigger["key"])
            field, rule = "stricter_limit", trigger["residual"]
            said = None if value is None else generate._fact_value(trigger["key"], value)
    if field is None:
        return None                                  # an unknown path: check_match_unchanged reports it
    text, verbatim = rule_quote(rule, scheme_text)
    return Check(field=field, outcome="unknown", your_value=said, rule_text=text, rule_verbatim=verbatim)


def status_unexplained(status, checks):
    """What a result's checks fail to show about its status, or None: every
    not_eligible result needs a "Doesn't match" row, and every needs_checking
    result a decisive row that didn't pass. checks are dicts, as in the JSON
    response. Read by the tests and scripts/check_match_unchanged.py."""
    if status == "not_eligible" and not any(c["outcome"] == "fail" for c in checks):
        return "not_eligible with no fail row"
    if status == "needs_checking" and not any(c["decisive"] and c["outcome"] != "pass" for c in checks):
        return "needs_checking with no decisive row that didn't pass"
    return None


# ---------------------------------------------------------------------------
# Quoted clauses: no leading punctuation (display only, #28)
# ---------------------------------------------------------------------------

# What a quoted clause may not start with: the colon the PDF parser left when
# it split at an inline "Eligibility:" label (": Farmers in the state of
# Telangana…"), a stray quote mark or dash, and spaces: the set
# postprocess.quotable strips from a caveat it quotes (_LEADING_JUNK). Unlike
# quotable, numbering stays, and so do brackets: "(a) AICTE-approved
# institutes…" is how a clause is numbered.
_CLAUSE_LEAD = "\\s:;,.\\-–—'\"“”‘’"
_LEADING_PUNCTUATION = re.compile(f"^[{_CLAUSE_LEAD}]+")
# The clause a template reason quotes (generate.FALLBACK's "clause"), in each
# template language: the text before the clause, then the characters to drop,
# then a character that stays, so a clause that is nothing but punctuation is
# left as it is.
_TEMPLATE_CLAUSE = [
    (re.compile(re.escape(prefix) + f"[{_CLAUSE_LEAD}]+(?=[^{_CLAUSE_LEAD}])"), prefix)
    for prefix in (t["clause"].split("{clause}")[0] for t in generate.FALLBACK.values())]


def clean_clause(text):
    """A quoted clause without leading punctuation and spaces; the text as it
    is when nothing would be left. What remains is still word for word the
    scheme's text: only characters before the first word go."""
    if not text:
        return text
    return _LEADING_PUNCTUATION.sub("", text) or text


def clean_reason(reason):
    """A reason with the clause a code template quotes cleaned as
    clean_clause cleans matched_clause. Only the template's own quoting is
    touched ("The scheme's first condition: “…"); every other word of the
    reason, and any reason the LLM wrote, stays as it is."""
    for pattern, prefix in _TEMPLATE_CLAUSE:
        reason = pattern.sub(lambda _m, prefix=prefix: prefix, reason)
    return reason


# ---------------------------------------------------------------------------
# Request and response
# ---------------------------------------------------------------------------

class Answer(BaseModel):
    """One reply to a follow-up question: the field it asked about (null for
    understand()'s own question) and what the person typed."""
    field: str | None = None
    text: str = Field(min_length=1, max_length=MAX_QUERY_CHARS)

    @field_validator("field")
    @classmethod
    def _known_field(cls, value):
        if value is not None and value not in PROFILE_KEYS:
            raise ValueError(f"{value!r} is not a profile field")
        return value

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value):
        if not value.strip():
            raise ValueError("an answer must not be blank")
        return value


class MatchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=MAX_QUERY_CHARS)
    language: str = "en"
    # The older single answer. It still works: it counts as one answer with
    # no field (see answer_list).
    clarification: str | None = Field(default=None, max_length=MAX_QUERY_CHARS)
    # Every reply to the follow-up questions so far, in order; at most
    # answers.MAX_ANSWERS, together with a clarification.
    answers: list[Answer] | None = None
    # {field: value}, the person's fixes to what was understood; null removes
    # a field. Only the fields in app/corrections.EDITABLE; anything else is
    # a 422.
    corrections: dict[str, Any] | None = None

    @field_validator("language")
    @classmethod
    def _known_language(cls, value):
        # A 422, rather than quietly running in English as it used to.
        if value not in LANGUAGES:
            raise ValueError(f"language must be one of: {', '.join(LANGUAGES)}")
        return value

    @field_validator("corrections")
    @classmethod
    def _valid_corrections(cls, value):
        return corrections_module.validate(value)

    @model_validator(mode="after")
    def _at_most_three_answers(self):
        if len(self.answer_list()) > answers_module.MAX_ANSWERS:
            raise ValueError(f"at most {answers_module.MAX_ANSWERS} answers, counting a clarification")
        return self

    def answer_list(self):
        """The answers as [{"field", "text"}], with a clarification as a last
        answer with no field. A blank clarification is ignored, as it always was."""
        out = [{"field": a.field, "text": a.text} for a in self.answers or []]
        if self.clarification and self.clarification.strip():
            out.append({"field": None, "text": self.clarification})
        return out


class ProfileField(BaseModel):
    field: str
    value: Any
    confidence: str | None
    # The words this field came from, when they occur in what the person
    # wrote (several spans joined with " … "). Null for a corrected field,
    # and for a span taken from the English translation of non-English input,
    # so a translation is never shown as the person's own words.
    evidence: str | None = None
    # "corrected" when the person set or removed it (a removed field has a
    # null value); "derived" when code worked it out from their words (an age
    # from a date of birth, app/dob.py, with the date as evidence);
    # "extracted" otherwise.
    source: Literal["extracted", "corrected", "derived"] = "extracted"


class Check(BaseModel):
    """One typed condition the matcher checked, for the card's "How we
    checked this". Display only: built from match()'s conditions after the
    status is set, and read by nothing else."""
    # The matcher's condition name: age, income, land, education_class,
    # education_stage, gender, category, residence, marital_status, state,
    # bpl_household, registered_construction_worker, occupation,
    # not_availing_other_scheme. Or, for the one row status_check adds to a
    # needs_checking scheme no typed condition explains: no_checkable_rules,
    # nothing_about_you, registration_gate, other_condition, stricter_limit.
    field: str
    outcome: Literal["pass", "fail", "unknown"]
    # The profile value the matcher compared; null when not given. For
    # category, an object of whichever of caste_category, is_minority and
    # disability_percent are known. In a status_check row, the person's fact
    # as text, or null.
    your_value: Any = None
    # The scheme's own words for this rule (the constraint record's
    # provenance); null when the record has none (mostly the state check,
    # which comes from the scheme's level and state). In a status_check row,
    # the unchecked condition that caused it, when there is one.
    rule_text: str | None = None
    rule_verbatim: bool = False
    # False for a condition that can't decide the status on its own.
    decisive: bool = True


class Result(BaseModel):
    slug: str
    scheme_name: str | None
    level: str | None
    status: str
    reason: str
    matched_clause: str | None
    unverified_conditions: list[str]
    unverified_verbatim: list[bool]
    caveats: list[str]
    caveats_verbatim: list[bool]
    requires_dependent_note: bool
    documents: list[str]
    apply_url: str | None
    last_updated: str | None
    source_url: str | None
    checks: list[Check] = []


class MatchResponse(BaseModel):
    profile_confidence: list[ProfileField]
    clarifying_question: str | None
    notice: str | None
    # The field clarifying_question asks about; null for understand()'s own
    # question, and when there is no question. The frontend sends it back
    # with the answer, so the field is never asked twice.
    clarifying_field: str | None = None
    results: list[Result]


EMPTY_UNDERSTANDING = {"search_query_en": None, "profile": {**dict.fromkeys(PROFILE_KEYS), "other_facts": []},
                       "confidence": {}, "evidence": {}, "clarifying_question": None, "status": "unavailable"}


def configure_server_logging():
    """Send the app's log lines (this module's and the provider pool's) to the
    server log in uvicorn's format. The pool's default handler is for the
    batch scripts' progress bars (scripts/label_categories.py), so it is
    removed here. Done at startup, not import, so scripts that import this
    module keep their own output."""
    handler = logging.StreamHandler()
    handler.setFormatter(DefaultFormatter("%(levelprefix)s %(message)s"))
    app_log = logging.getLogger("yojanamitra")
    app_log.handlers[:] = [handler]
    app_log.setLevel(logging.INFO)
    app_log.propagate = False
    providers_log = logging.getLogger("yojanamitra.providers")
    providers_log.handlers.clear()
    providers_log.propagate = True


# Every feature flag: its name and the function that reads it. Each is on only
# when its environment variable is exactly "1", and is read on every request.
FEATURE_FLAGS = {unit_guard.FLAG: unit_guard.enabled, dob.FLAG: dob.enabled,
                 fact_pairing.FLAG: fact_pairing.enabled}


def flag_states():
    """{flag name: True or False} for every feature flag, as requests read
    them now. Names and booleans only: never a variable's value."""
    return {name: enabled() for name, enabled in FEATURE_FLAGS.items()}


def flags_line():
    """'flags: UNIT_GUARD=on DOB_AGE=off', the start-up log line."""
    return "flags: " + " ".join(f"{name}={'on' if on else 'off'}" for name, on in flag_states().items())


@asynccontextmanager
async def lifespan(app):
    """Log which feature flags are on, then load the index, bge-m3 and the
    chunk texts once, before the first request. The flags line comes first, so
    it is in the log even if the warm-up fails."""
    configure_server_logging()
    log.info(flags_line())
    log.info(LIMITS.settings.describe())
    default_retriever().search("government scheme for farmers", k=1, mode="hybrid")
    generate.scheme_chunks("pm-kisan")
    yield


app = FastAPI(title="YojanaMitra API", version="1.0", lifespan=lifespan)
# GET is for /health, which the page asks before its first search (is the
# server up yet?).
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST", "OPTIONS"],
                   allow_headers=["Content-Type"], allow_credentials=False)


@app.get("/health")
def health(x_health_token: str | None = Header(default=None)):
    """Liveness: {"status": "ok"} once the server is up (uvicorn takes no
    request until the lifespan's warm-up is done). With an X-Health-Token
    header matching HEALTH_TOKEN, also which feature flags are on (true or
    false) and each provider's key state. Reads counters and the flags only;
    no model or provider is called."""
    if not limits.health_token_ok(x_health_token, LIMITS.settings.health_token):
        return {"status": "ok"}
    return {"status": "ok", "flags": flag_states(), "providers": provider_status()}


# ---------------------------------------------------------------------------
# Single flight: identical requests running at the same time share one run (#27)
# ---------------------------------------------------------------------------

# How long a repeat waits for the identical request already running. The
# frontend gives up after VITE_REQUEST_TIMEOUT_MS (default 120 s), and "Try
# again" then sends the same request while the server is still working on the
# first: the repeat waits, and answers from the caches the first wrote, with
# no LLM call of its own. At least the frontend's timeout, so that case never
# runs twice; bounded, so a stuck run can't hold a repeat for ever (it then
# runs on its own). SINGLE_FLIGHT_WAIT_S in the environment, in seconds;
# keep it at least VITE_REQUEST_TIMEOUT_MS / 1000.
SINGLE_FLIGHT_WAIT_S = limits.env_int("SINGLE_FLIGHT_WAIT_S", 120, 1)
_IN_FLIGHT = {}                                      # request_key -> threading.Event, set when that run ends
_IN_FLIGHT_LOCK = threading.Lock()


def request_key(request):
    """A hash of everything the response depends on: the description as the
    pipeline reads it (stripped), the language it runs in, the answers (with
    a clarification), the corrections and which feature flags are on."""
    body = {"query": request.query.strip(), "language": request.language if request.language in LANGUAGES else "en",
            "answers": request.answer_list(), "corrections": request.corrections, "flags": flag_states()}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _wait_for_first(done):
    """True when the identical request already running has ended; False when
    SINGLE_FLIGHT_WAIT_S passed first."""
    return done.wait(SINGLE_FLIGHT_WAIT_S)


@app.post("/match", response_model=MatchResponse,
          responses={429: {"description": "over a per-client limit or today's cap"},
                     503: {"description": "busy: MAX_CONCURRENT_MATCH requests are running"}})
def match_endpoint(body: MatchRequest, http: Request):
    """POST /match: match_schemes under the limits (app/limits.py). Refused
    with 429 or 503, {"detail", "reason"} and Retry-After; otherwise the
    response match_schemes gives, unchanged. A request waiting for an
    identical one (single flight) holds one of the MAX_CONCURRENT_MATCH
    places while it waits."""
    peer = http.client.host if http.client else None
    client = LIMITS.client(peer, http.headers.get("x-forwarded-for"))
    try:
        return LIMITS.run(client, body.language, lambda: match_schemes(body))
    except limits.Refused as refused:
        log.info("/match refused: %s", refused.reason)       # the reason only: no address, no text
        return JSONResponse(refused.body(), status_code=refused.status,
                            headers={"Retry-After": str(refused.retry_after)})


def match_schemes(request: MatchRequest):
    """The handler behind POST /match (match_endpoint adds the limits). The
    first of several identical requests runs the pipeline (run_match); each
    repeat that arrives while it runs waits for it to end, however it ends,
    and then runs run_match itself, which now finds
    understand()'s, explain()'s and the question's answers in their caches.
    Requests that differ in anything request_key covers never wait for each
    other. Nothing here can change a response: the repeat computes its own,
    from the same inputs."""
    key = request_key(request)
    with _IN_FLIGHT_LOCK:
        running = _IN_FLIGHT.get(key)
        if running is None:
            done = _IN_FLIGHT[key] = threading.Event()
    if running is not None:
        if not _wait_for_first(running):
            log.warning("an identical /match request is still running after %s s; answering this one on its own",
                        SINGLE_FLIGHT_WAIT_S)
        return run_match(request)
    try:
        return run_match(request)
    finally:
        with _IN_FLIGHT_LOCK:
            del _IN_FLIGHT[key]
        done.set()


def run_match(request):
    """The pipeline for one /match request."""
    language = request.language if request.language in LANGUAGES else "en"
    # Follow-up answers (app/answers.py): a numeric field's reply that parses
    # becomes a correction with the reply as its evidence; with DOB_AGE on, so
    # does a date of birth replying to the age question. Every other reply is
    # appended to the description, as the clarification always was.
    answer_list = request.answer_list()
    from_answers, answer_evidence, answer_texts, answer_derived = answers_module.split(
        answer_list, dates=dob.enabled())
    text = request.query.strip()
    if answer_texts:
        text = f"{text} {' '.join(answer_texts)}"

    try:
        u = understand(text, language)
    except UnderstandError as e:
        log.warning("understand() failed, continuing without a profile: %s", e)
        u = EMPTY_UNDERSTANDING                      # no provider: keep going without a profile
    if unit_guard.enabled():
        # Drop-only, on a copy; off unless UNIT_GUARD=1 (app/unit_guard.py).
        u, _drops = unit_guard.apply(u)
    # The fields worked out in code rather than extracted or corrected
    # (profile_confidence source "derived").
    derived = set()
    if dob.enabled():
        # An empty age from a date of birth in the description, on a copy;
        # off unless DOB_AGE=1, and before the corrections, so an explicit
        # one always wins (app/dob.py).
        u, reading = dob.apply(u, text)
        if reading:
            derived.add("age")
    # The person's corrections, after the guard, so a correction can restore a
    # field the guard dropped. On a copy; only when the request carries some
    # (app/corrections.py). Parsed answers are corrections too, applied in the
    # same overlay with their reply as evidence; an explicit correction wins.
    corrected = {}
    explicit = request.corrections or {}
    merged = {**from_answers, **explicit}
    if merged:
        evidence_for = {f: answer_evidence[f] for f in from_answers if f not in explicit}
        confidence_for = {f: c for f, c in answer_derived.items() if f not in explicit}
        try:
            u, corrected = corrections_module.apply(u, merged, evidence_for, confidence_for)
        except corrections_module.CorrectionConflict as e:
            raise HTTPException(status_code=422, detail=str(e)) from None
        derived = (derived - set(corrected)) | set(confidence_for)
    profile = u["profile"]
    facts = profile.get("other_facts") or []
    query_en = u["search_query_en"] or text
    if line := corrections_module.retrieval_line(corrected, profile):
        query_en = f"{query_en} {line}"              # retrieval only; nothing else reads it

    with _EMBED_LOCK:
        hits = default_retriever().search(query_en, k=TOP_K, mode="hybrid")
        matched = match(profile, facts, hits, u["confidence"], u["evidence"])
        selection = select_clarifying_field(matched, top=TOP_K)
    explained = explain(profile, facts, matched, language)

    # -- follow-up question: up to answers.MAX_ANSWERS rounds, and never the
    # same field twice. understand()'s own question (no field, for a nearly
    # empty profile) only on the first round; otherwise the field the matcher
    # picks. If that field was already asked (its answer didn't settle it),
    # the matcher picks again with the asked fields left out, so the next
    # field that still blocks is asked instead.
    question, question_field = None, None
    asked = {a["field"] for a in answer_list if a["field"]}
    if len(answer_list) < answers_module.MAX_ANSWERS:
        if not answer_list:
            question = u.get("clarifying_question")
        if selection and selection.get("field") in asked:
            selection = select_clarifying_field(unasked_matches(matched, asked), top=TOP_K)
        field = selection.get("field") if selection else None
        if not question and field and field not in asked:
            try:
                question = phrase_question(field, language, refine=selection["kind"] == "refine")
                question_field = field
            except (UnderstandError, ValueError) as e:
                log.warning("phrase_question() failed, no clarifying question: %s", e)
                question = None

    evidence = {h["slug"]: h["evidence"]["text"] for h in hits}
    items = collect(matched, explained, language, lambda slug: scheme_record(slug).get("eligibility_text"))
    if fact_pairing.enabled():
        # Downgrade-only, on copies; off unless FACT_PAIRING=1 (app/fact_pairing.py).
        items = fact_pairing.apply(items, profile, u["confidence"], language)
    results = []
    for entry in finalize(items, profile, facts, confidence=u["confidence"], language=language):
        m, record = entry["match"], scheme_record(entry["match"]["slug"])
        scheme_text = [record.get("eligibility_text") or ""]
        unverified = [x for x in m["unverified_conditions"] if x != DEPENDENT_NOTE]
        checks = scheme_checks(m.get("conditions") or [], scheme_text)
        if row := status_check(entry, profile, u["confidence"], scheme_text):
            checks.append(row)                       # last, after every typed condition
        results.append(Result(
            slug=m["slug"], scheme_name=m["scheme_name"] or record.get("scheme_name"), level=m["level"],
            status=entry["status"], reason=clean_reason(entry["reason"]),
            matched_clause=clean_clause(entry["citations"][0]["quote"] if entry["citations"]
                                        else evidence.get(m["slug"])),
            unverified_conditions=unverified,
            unverified_verbatim=[is_grounded(x, scheme_text) for x in unverified],
            caveats=entry["caveats"],
            caveats_verbatim=[is_grounded(x, scheme_text) for x in entry["caveats"]],
            requires_dependent_note=DEPENDENT_NOTE in m["unverified_conditions"],
            documents=split_documents(record.get("documents_text")),
            apply_url=record.get("source_url"), last_updated=record.get("last_updated"),
            source_url=record.get("source_url"),
            checks=checks,
        ))

    # A derived field's evidence may be in a reply, so it is checked against
    # everything the person wrote.
    written = " ".join([request.query.strip(), *(a["text"].strip() for a in answer_list)])
    return MatchResponse(
        profile_confidence=[
            ProfileField(field=k, value=profile[k], confidence=u["confidence"].get(k),
                         evidence=(shown_evidence(u["evidence"].get(k), written) if k in derived
                                   else None if k in corrected else shown_evidence(u["evidence"].get(k), text)),
                         source="derived" if k in derived else "corrected" if k in corrected else "extracted")
            for k in PROFILE_KEYS if profile.get(k) not in (None, []) or corrected.get(k) == "removed"],
        clarifying_question=question,
        clarifying_field=question_field,
        notice=(scheme_notice(name, language)
                if (name := unknown_scheme_name(text, u["search_query_en"])) else None),
        results=results,
    )
