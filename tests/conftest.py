"""Setup shared by every backend test.

Tests never call an LLM, never load bge-m3, never touch the network, and never
read or write data/cache (CLAUDE.md, rule 5). This file enforces that rather
than trusting it:

- Before any app module is imported, dotenv's load_dotenv becomes a no-op
  (app/main.py loads the repo-root .env when it is imported), and importing
  sentence_transformers or faiss is refused.
- `guard` (autouse) makes each forbidden call raise ForbiddenCall and records
  it, then fails the test at teardown even if the code under test caught the
  exception. Forbidden: opening any path under data/ (CI has no data, so a
  test that reads it would pass only on this laptop) or a .env file; the LLM
  provider path (understand._generate and _pools, and the provider pool's
  clients and calls in scripts/label_categories.py); loading bge-m3 or the
  index (retrieval.load_embedding_model, default_retriever); and any socket
  connection or DNS lookup.
- `corpus` (autouse) copies tests/fixtures into tmp_path and points every
  module's data paths at that copy. The understand and generate caches live
  in tmp_path too.
- `encoder` (autouse) replaces matcher.embed_many, the matcher's only route to
  bge-m3, with FakeEncoder: deterministic vectors whose cosine similarities a
  test sets.
- `fake_llm` (on request) replaces understand._generate, which generate.py
  also calls, with a queue of canned model answers.
- `generous_limits` (autouse) gives main.LIMITS limits no test reaches, so
  tests that post to /match many times are never refused; the tests of the
  limits (test_limits.py) build their own.

None of this changes a file under backend/app/: every stub is a monkeypatch
that pytest undoes after each test.
"""
import builtins
import copy
import importlib.abc
import io
import json
import math
import os
import shutil
import socket
import sys
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pydantic
import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
DATA = ROOT / "data"
CACHE = DATA / "cache"
ENV_FILES = (ROOT / ".env", ROOT / "frontend" / ".env", ROOT / "frontend" / ".env.local")

# extract_constraints (the constraint schema) and build_chunks live in scripts/.
# understand.py puts scripts/ on sys.path as well, for label_categories.
sys.path.insert(0, str(ROOT / "scripts"))


class ForbiddenCall(BaseException):
    """Raised by a guarded call. A BaseException, so an `except Exception` in
    the code under test cannot swallow it; the guard also records every
    violation and fails the test at teardown."""


_VIOLATIONS = []


def _forbid(rule, detail):
    _VIOLATIONS.append(f"{rule}: {detail}")
    raise ForbiddenCall(f"tests must not {rule} ({detail})")


# -- before any app module is imported ---------------------------------------

import dotenv  # noqa: E402

dotenv.load_dotenv = lambda *args, **kwargs: False


class _RefuseModelImports(importlib.abc.MetaPathFinder):
    """bge-m3 comes through sentence_transformers and the index through faiss;
    the app imports both lazily, so neither should ever be imported here."""
    BLOCKED = ("sentence_transformers", "faiss")

    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in self.BLOCKED:
            _forbid("load bge-m3 or the FAISS index", f"import {name}")
        return None


sys.meta_path.insert(0, _RefuseModelImports())

from app import generate, limits, main, matcher, retrieval, understand  # noqa: E402
# understand._generate as importing main left it (wrapped by limits.call_gate),
# before `guard` replaces it in every test.
GENERATE_AS_IMPORTED = understand._generate
import extract_constraints  # noqa: E402
import label_categories as lc  # noqa: E402  the same module object understand.py imported


# -- guard ---------------------------------------------------------------------

def _guarded_path(file):
    """The resolved path if opening `file` is forbidden, else None."""
    if isinstance(file, int):
        return None                                  # an already-open file descriptor
    try:
        path = Path(os.path.realpath(os.fsdecode(file)))
    except TypeError:
        return None
    if path == DATA or DATA in path.parents or path in ENV_FILES:
        return path
    return None


class Guard:
    @contextmanager
    def expect(self, rule):
        """For tests of the guard itself: the block must raise ForbiddenCall
        and record a violation of `rule`, which is then cleared."""
        before = len(_VIOLATIONS)
        with pytest.raises(ForbiddenCall):
            yield
        new = _VIOLATIONS[before:]
        assert any(rule in v for v in new), new
        del _VIOLATIONS[before:]


@pytest.fixture(autouse=True)
def guard(monkeypatch):
    _VIOLATIONS.clear()
    # Feature flags start off, as in production, whatever the shell has set:
    # every flag main.FEATURE_FLAGS lists (#24; before, only UNIT_GUARD was).
    for flag in main.FEATURE_FLAGS:
        monkeypatch.delenv(flag, raising=False)

    def checked(opener):
        def open_checked(file, *args, **kwargs):
            path = _guarded_path(file)
            if path is not None:
                rule = ("read or write data/cache" if path == CACHE or CACHE in path.parents else
                        "read a .env file" if path in ENV_FILES else
                        "read the real data/ folder (CI has none; use tests/fixtures)")
                _forbid(rule, str(path))
            return opener(file, *args, **kwargs)
        return open_checked

    monkeypatch.setattr(builtins, "open", checked(builtins.open))
    monkeypatch.setattr(io, "open", checked(io.open))
    monkeypatch.setattr(os, "open", checked(os.open))

    def network(what):
        def refuse(*args, **kwargs):
            _forbid("touch the network", f"{what} {args[-1]!r}"[:160] if args else what)
        return refuse

    monkeypatch.setattr(socket.socket, "connect", network("socket.connect"))
    monkeypatch.setattr(socket.socket, "connect_ex", network("socket.connect_ex"))
    monkeypatch.setattr(socket, "create_connection", network("socket.create_connection"))
    monkeypatch.setattr(socket, "getaddrinfo", network("socket.getaddrinfo"))

    def refuse(rule, what):
        def call(*args, **kwargs):
            _forbid(rule, what)
        return call

    monkeypatch.setattr(understand, "_generate", refuse("call an LLM provider", "understand._generate"))
    monkeypatch.setattr(understand, "_pools", refuse("call an LLM provider", "understand._pools"))
    for name in ("pool_generate", "call_gemini", "call_groq", "make_gemini_client", "make_groq_client"):
        monkeypatch.setattr(lc, name, refuse("call an LLM provider", f"label_categories.{name}"))

    monkeypatch.setattr(retrieval, "load_embedding_model", refuse("load bge-m3", "retrieval.load_embedding_model"))
    monkeypatch.setattr(retrieval, "default_retriever",
                        refuse("load bge-m3 or the FAISS index", "retrieval.default_retriever"))
    monkeypatch.setattr(main, "default_retriever", refuse("load bge-m3 or the FAISS index", "main.default_retriever"))

    yield Guard()

    if _VIOLATIONS:
        found = list(_VIOLATIONS)
        _VIOLATIONS.clear()
        pytest.fail("forbidden calls in this test:\n  " + "\n  ".join(found), pytrace=False)


@pytest.fixture
def generate_as_imported():
    return GENERATE_AS_IMPORTED


@pytest.fixture(autouse=True)
def generous_limits(monkeypatch):
    big = 1_000_000
    guard = limits.Guard(limits.Settings(max_concurrent=64, per_minute=big, per_day=big, global_daily=big))
    monkeypatch.setattr(main, "LIMITS", guard)
    return guard


# -- fixture data ----------------------------------------------------------------

def clear_caches():
    """Every lru_cache that holds data read from disk."""
    for fn in (matcher.load_record, matcher.scheme_meta, understand._scheme_acronyms, understand._cache,
               generate._chunks_by_slug, generate._cache, main.scheme_record, main._corpus_name_tokens):
        fn.cache_clear()


def _merged(base, overrides):
    out = copy.deepcopy(base)
    for key, value in (overrides or {}).items():
        if isinstance(out.get(key), dict) and isinstance(value, dict):
            out[key].update(value)
        else:
            out[key] = value
    return out


class Corpus:
    """A copy of tests/fixtures under tmp_path, laid out like data/: six
    scheme records, their constraint records (one an extraction-failed
    stand-in) and their chunks."""

    def __init__(self, root):
        self.root = root
        self.schemes_dir = root / "interim" / "schemes"
        self.constraints_dir = root / "interim" / "constraints"
        self.chunks_path = root / "processed" / "chunks.jsonl"
        self.cache_dir = root / "cache"
        shutil.copytree(FIXTURES / "schemes", self.schemes_dir)
        shutil.copytree(FIXTURES / "constraints", self.constraints_dir)
        self.chunks_path.parent.mkdir(parents=True)
        shutil.copy(FIXTURES / "chunks.jsonl", self.chunks_path)
        self.cache_dir.mkdir()

    def scheme(self, slug):
        return json.loads((self.schemes_dir / f"{slug}.json").read_text(encoding="utf-8"))

    def record(self, slug):
        return json.loads((self.constraints_dir / f"{slug}.json").read_text(encoding="utf-8"))

    def add_scheme(self, slug, *, name=None, level="central", state=None, eligibility_text="", documents_text="",
                   constraints=None, provenance=None, parse_flags=(), with_record=True):
        """Write a scheme record and, unless with_record is False, its
        constraint record. `constraints` holds only what differs from an empty
        record (extract_constraints.EMPTY_CONSTRAINTS); nested objects such as
        age are merged. The result must pass the extraction validator."""
        scheme = {"slug": slug, "scheme_name": name or slug.replace("-", " ").title(), "state": state,
                  "level": level, "tags": [], "description": "", "benefits_text": "",
                  "eligibility_text": eligibility_text, "application_process_text": "",
                  "documents_text": documents_text, "faq_text": "", "last_updated": "2024-03-28",
                  "source_url": f"https://www.myscheme.gov.in/schemes/{slug}", "parse_flags": []}
        (self.schemes_dir / f"{slug}.json").write_text(json.dumps(scheme), encoding="utf-8")
        if with_record:
            c = _merged(extract_constraints.EMPTY_CONSTRAINTS, constraints)
            error = extract_constraints.validate_constraints(c)
            assert error is None, f"invalid test constraint record for {slug}: {error}"
            record = {"slug": slug, "constraints": c, "provenance": provenance or {}, "parse_flags": list(parse_flags)}
            (self.constraints_dir / f"{slug}.json").write_text(json.dumps(record), encoding="utf-8")
        clear_caches()
        return slug


@pytest.fixture(autouse=True)
def corpus(guard, tmp_path, monkeypatch):
    c = Corpus(tmp_path / "data")
    monkeypatch.setattr(matcher, "CONSTRAINTS_DIR", c.constraints_dir)
    monkeypatch.setattr(matcher, "SCHEMES_DIR", c.schemes_dir)
    monkeypatch.setattr(understand, "SCHEMES_DIR", c.schemes_dir)
    monkeypatch.setattr(understand, "CACHE_PATH", c.cache_dir / "understand.jsonl")
    monkeypatch.setattr(generate, "CHUNKS_PATH", c.chunks_path)
    monkeypatch.setattr(generate, "CACHE_PATH", c.cache_dir / "generate.jsonl")
    monkeypatch.setattr(main, "SCHEMES_DIR", c.schemes_dir)
    monkeypatch.setattr(retrieval, "CHUNKS_PATH", c.chunks_path)
    monkeypatch.setattr(retrieval, "INDEX_DIR", c.root / "index")
    monkeypatch.setattr(matcher, "_EMBEDDINGS", {})
    clear_caches()
    yield c
    clear_caches()


# -- bge-m3 stand-in -------------------------------------------------------------

class FakeEncoder:
    """Stands in for bge-m3 behind matcher.embed_many.

    Each distinct text (compared stripped and lowercased, as
    matcher._similarity does) gets its own unit vector, orthogonal to every
    other, so unrelated texts score 0.0 and identical ones 1.0.
    similar(a, b, s) gives b a vector at cosine s to a's."""
    DIM = 256

    def __init__(self):
        self.vectors = {}
        self.calls = []
        self._next = 0

    @staticmethod
    def _key(text):
        return text.strip().lower()

    def _fresh(self):
        if self._next >= self.DIM:
            raise RuntimeError("FakeEncoder ran out of dimensions")
        v = np.zeros(self.DIM, dtype="float32")
        v[self._next] = 1.0
        self._next += 1
        return v

    def vector(self, text):
        key = self._key(text)
        if key not in self.vectors:
            self.vectors[key] = self._fresh()
        return self.vectors[key]

    def similar(self, a, b, similarity):
        key = self._key(b)
        assert key not in self.vectors, f"{b!r} already has a vector"
        self.vectors[key] = (similarity * self.vector(a)
                             + math.sqrt(1.0 - similarity ** 2) * self._fresh()).astype("float32")

    def embed_many(self, texts):
        texts = list(texts)
        self.calls.append(texts)
        if not texts:
            return np.zeros((0, self.DIM), dtype="float32")
        return np.stack([self.vector(t) for t in texts])


@pytest.fixture(autouse=True)
def encoder(guard, monkeypatch):
    enc = FakeEncoder()
    monkeypatch.setattr(matcher, "embed_many", enc.embed_many)
    return enc


# -- LLM stand-in ----------------------------------------------------------------

class FakeLLM:
    """understand._generate replaced by a queue of canned answers. An answer is
    a string (the raw model text), an object (sent as JSON), or an exception
    to raise, such as understand.UnderstandError for "no provider answered".
    Every prompt is kept in .prompts."""

    def __init__(self):
        self.answers = []
        self.prompts = []

    def answer(self, *answers):
        self.answers.extend(answers)
        return self

    def generate(self, prompt):
        self.prompts.append(prompt)
        if not self.answers:
            raise AssertionError("the code made an LLM call the test did not queue an answer for")
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        text = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
        return text, "fake", "fake-model"


@pytest.fixture
def fake_llm(guard, monkeypatch):
    llm = FakeLLM()
    monkeypatch.setattr(understand, "_generate", llm.generate)
    yield llm
    assert not llm.answers, f"{len(llm.answers)} queued answer(s) were never used"


# -- profiles --------------------------------------------------------------------

@pytest.fixture
def make_profile():
    """A profile shaped like understand()'s: every typed field null unless given."""
    def make(**fields):
        profile = {**dict.fromkeys(understand.PROFILE_KEYS), "other_facts": []}
        unknown = set(fields) - set(profile)
        assert not unknown, f"not profile fields: {sorted(unknown)}"
        profile.update(fields)
        return profile
    return make


# -- the checks invariant --------------------------------------------------------

INVARIANT_SEEN = {"responses": 0, "results": 0}


@pytest.fixture(autouse=True)
def checks_invariant(request, monkeypatch):
    """Every /match response any test produces: each needs_checking result has
    a decisive check that didn't pass, and each not_eligible result a failed
    one (main.status_unexplained), so no card shows a status its own "How we
    checked this" contradicts. Recorded as main builds the response and
    failed at teardown, so a test can't miss it. Only a test that switches
    the checks (or main.status_check) off on purpose opts out, with
    @pytest.mark.synthetic_matches. A stubbed matcher must return results
    shaped as the real one's (see test_followups.Pipeline.match)."""
    if request.node.get_closest_marker("synthetic_matches"):
        yield
        return
    broken = []

    class Checked(main.MatchResponse):
        @pydantic.model_validator(mode="after")
        def _checks_explain_each_status(self):
            INVARIANT_SEEN["responses"] += 1
            for i, r in enumerate(self.results):
                INVARIANT_SEEN["results"] += 1
                if why := main.status_unexplained(r.status, [c.model_dump() for c in r.checks]):
                    broken.append(f"results[{i}] {r.slug}: {why}")
            return self

    monkeypatch.setattr(main, "MatchResponse", Checked)
    yield
    assert not broken, f"the checks contradict the status: {broken}"


def pytest_terminal_summary(terminalreporter):
    if INVARIANT_SEEN["responses"]:
        terminalreporter.write_line(f"checks invariant checked on {INVARIANT_SEEN['results']} results in "
                                    f"{INVARIANT_SEEN['responses']} /match responses")
