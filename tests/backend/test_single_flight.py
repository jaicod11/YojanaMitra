"""POST /match's single flight (main.match_schemes, #27): identical requests
share one pipeline run. A repeat that arrives while the first is running
waits for it, then answers from the caches it wrote, with no LLM call of its
own; a waiter gives up after SINGLE_FLIGHT_WAIT_S and runs on its own.

understand() and explain() run for real against a thread-safe stub of
understand._generate that blocks when told to, so a test controls who is
where. The retriever is a stub over the fixture schemes. No LLM, no model,
nothing under data/ (the caches are conftest's, in tmp_path).
"""
import json
import logging
import threading

import pytest

from app import main
from app.main import MatchRequest, match_schemes, request_key
from app.understand import PROFILE_KEYS

TIMEOUT = 10                                         # seconds; no wait in these tests is unbounded

TEXT = "I am a farmer in Andhra Pradesh. I am 40 years old and I own 2 acres."
OTHER_TEXT = "I am a farmer in Andhra Pradesh. I am 41 years old and I own 2 acres."
UNDERSTOOD = {
    "profile": {**dict.fromkeys(PROFILE_KEYS), "other_facts": [],
                "occupation": "farmer", "state": "Andhra Pradesh", "age": 40, "land_acres": 2},
    "confidence": {"occupation": "high", "state": "high", "age": "high", "land_acres": "high"},
    "evidence": {"occupation": "I am a farmer", "state": "Andhra Pradesh", "age": "I am 40 years old",
                 "land_acres": "I own 2 acres"},
    "clarifying_question": None,
}
EXPLAINED = {"schemes": [{"id": "S1", "relevant_unverified": [], "status": "eligible",
                          "reason": "Your age, land and state meet this scheme's rules.",
                          "citations": [{"chunk_id": "fx-farmer-support::eligibility::001",
                                         "quote": "The applicant must be between 18 and 60 years of age."}]}]}
EXPLAIN_PROMPT = "You explain welfare scheme results"


class Retriever:
    """The fixture schemes old-age pension and farmer support, which with
    UNDERSTOOD take exactly one understand() and one explain() call."""
    slugs = ["fx-old-age-pension", "fx-farmer-support"]

    def __init__(self, corpus):
        self.corpus = corpus

    def search(self, query, k=10, mode="hybrid"):
        return [{"slug": slug, "scheme_name": self.corpus.scheme(slug)["scheme_name"], "score": 1.0,
                 "state": self.corpus.scheme(slug)["state"], "level": self.corpus.scheme(slug)["level"],
                 "category": None, "evidence": {"chunk_id": f"{slug}::overview", "section": "overview",
                                                "text": f"overview of {slug}"}}
                for slug in self.slugs]


class LLM:
    """understand._generate, safe to call from several threads. Records each
    call as "understand" or "explain" (explain()'s prompt has its own first
    line). A call can be held at the gate until the test opens it, and can
    raise instead of answering."""

    def __init__(self):
        self.calls = []
        self.lock = threading.Lock()
        self.entered = threading.Event()            # some call reached the gate
        self.gate = threading.Event()
        self.gate.set()                              # open unless a test closes it
        self.hold = None                             # f(kind, n) -> hold this call at the gate?
        self.fail = None                             # f(kind, n) -> an exception to raise, or None

    def generate(self, prompt):
        kind = "explain" if prompt.startswith(EXPLAIN_PROMPT) else "understand"
        with self.lock:
            n = len(self.calls)
            self.calls.append(kind)
        if self.hold and self.hold(kind, n):
            self.entered.set()
            assert self.gate.wait(TIMEOUT), "the test never opened the gate"
        if self.fail and (error := self.fail(kind, n)):
            raise error
        answer = EXPLAINED if kind == "explain" else UNDERSTOOD
        return json.dumps(answer), "fake", "fake-model"


@pytest.fixture
def llm(monkeypatch, corpus):
    from app import understand
    fake = LLM()
    monkeypatch.setattr(understand, "_generate", fake.generate)
    monkeypatch.setattr(main, "default_retriever", lambda: Retriever(corpus))
    yield fake
    fake.gate.set()                                  # never leave a thread blocked


@pytest.fixture
def waiting(monkeypatch):
    """main._wait_for_first, counting the requests that wait (as .count) and
    signalling each arrival (.arrived), then waiting as it does."""
    original = main._wait_for_first
    state = threading.Condition()
    seen = {"count": 0, "gave_up": 0}

    def wait(done):
        with state:
            seen["count"] += 1
            state.notify_all()
        finished = original(done)
        if not finished:
            with state:
                seen["gave_up"] += 1
        return finished

    def until(n):
        with state:
            assert state.wait_for(lambda: seen["count"] >= n, TIMEOUT), f"only {seen['count']} request(s) waited"

    monkeypatch.setattr(main, "_wait_for_first", wait)
    wait.seen, wait.until = seen, until
    return wait


@pytest.fixture(autouse=True)
def nothing_left_in_flight():
    assert main._IN_FLIGHT == {}
    yield
    assert main._IN_FLIGHT == {}, "a finished request left its entry in the lock map"


class Call(threading.Thread):
    """match_schemes in a thread; .response or .error once joined."""

    def __init__(self, request):
        super().__init__(daemon=True)
        self.request, self.response, self.error = request, None, None

    def run(self):
        try:
            self.response = match_schemes(self.request).model_dump()
        except BaseException as e:                   # noqa: BLE001 the test inspects it
            self.error = e

    def finish(self):
        self.join(TIMEOUT)
        assert not self.is_alive(), "a /match request hung"
        return self


def request(text=TEXT, **kw):
    return MatchRequest(query=text, **kw)


# ---------------------------------------------------------------------------
# Identical requests share one run
# ---------------------------------------------------------------------------

def test_two_identical_requests_make_one_understand_and_one_explain_call(llm, waiting):
    llm.gate.clear()
    llm.hold = lambda kind, n: n == 0                 # the first understand() call waits at the gate
    first = Call(request())
    first.start()
    assert llm.entered.wait(TIMEOUT)
    repeat = Call(request())
    repeat.start()
    waiting.until(1)                                 # the repeat is waiting for the first
    llm.gate.set()
    first.finish(), repeat.finish()

    assert first.error is None and repeat.error is None
    assert llm.calls == ["understand", "explain"]
    assert repeat.response == first.response
    assert [r["status"] for r in first.response["results"]] == ["eligible", "not_eligible"]
    assert waiting.seen == {"count": 1, "gave_up": 0}


def test_many_identical_requests_share_one_run(llm, waiting):
    llm.gate.clear()
    llm.hold = lambda kind, n: n == 0
    first = Call(request())
    first.start()
    assert llm.entered.wait(TIMEOUT)
    repeats = [Call(request()) for _ in range(7)]
    for call in repeats:
        call.start()
    waiting.until(7)
    llm.gate.set()
    for call in [first, *repeats]:
        call.finish()
        assert call.error is None and call.response == first.response
    assert llm.calls == ["understand", "explain"]


def test_a_request_after_the_first_has_ended_runs_from_the_caches(llm, waiting):
    first = match_schemes(request()).model_dump()
    again = match_schemes(request()).model_dump()
    assert again == first
    assert llm.calls == ["understand", "explain"]
    assert waiting.seen["count"] == 0               # nothing was running, so nothing waited


# ---------------------------------------------------------------------------
# An exception in the first releases the waiter
# ---------------------------------------------------------------------------

def test_an_exception_in_the_first_releases_the_waiter(llm, waiting):
    llm.gate.clear()
    llm.hold = lambda kind, n: n == 0
    llm.fail = lambda kind, n: RuntimeError("the first run broke") if n == 0 else None
    first = Call(request())
    first.start()
    assert llm.entered.wait(TIMEOUT)
    repeat = Call(request())
    repeat.start()
    waiting.until(1)
    llm.gate.set()
    first.finish(), repeat.finish()

    assert isinstance(first.error, RuntimeError)
    assert repeat.error is None                      # it ran on its own, normally
    assert [r["status"] for r in repeat.response["results"]] == ["eligible", "not_eligible"]
    assert llm.calls == ["understand", "understand", "explain"]   # the first's call never reached the cache
    assert waiting.seen == {"count": 1, "gave_up": 0}


def test_an_exception_with_no_waiter_leaves_nothing_behind(llm):
    llm.fail = lambda kind, n: RuntimeError("broke") if n == 0 else None
    with pytest.raises(RuntimeError):
        match_schemes(request())
    assert main._IN_FLIGHT == {}
    assert match_schemes(request()).results                  # the next one runs


def test_an_http_error_in_the_first_releases_the_waiter(llm, waiting, monkeypatch):
    # A 422 (a correction that conflicts) also ends the first run.
    from fastapi import HTTPException
    llm.gate.clear()
    llm.hold = lambda kind, n: n == 0
    original = main.run_match
    runs = []

    def run_match(req):
        runs.append(req)
        if len(runs) == 1:
            original(req)                            # waits at the gate, then succeeds
            raise HTTPException(status_code=422, detail="conflict")
        return original(req)

    monkeypatch.setattr(main, "run_match", run_match)
    first = Call(request())
    first.start()
    assert llm.entered.wait(TIMEOUT)
    repeat = Call(request())
    repeat.start()
    waiting.until(1)
    llm.gate.set()
    first.finish(), repeat.finish()
    assert isinstance(first.error, HTTPException) and repeat.error is None


# ---------------------------------------------------------------------------
# Different requests don't block each other
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("other", [
    dict(text=OTHER_TEXT),
    dict(language="hi"),
    dict(clarification="I also own a cow."),
    dict(corrections={"age": 41}),
])
def test_different_requests_dont_block_each_other(llm, waiting, other):
    llm.gate.clear()
    llm.hold = lambda kind, n: n == 0                 # the first request's understand() waits at the gate
    first = Call(request())
    first.start()
    assert llm.entered.wait(TIMEOUT)

    text = other.pop("text", TEXT)
    second = Call(request(text, **other))
    second.start()
    second.finish()                                  # done while the first is still at the gate
    assert second.error is None
    assert first.is_alive()
    llm.gate.set()
    first.finish()
    assert first.error is None
    assert waiting.seen["count"] == 0


def test_a_waiter_gives_up_after_the_bounded_wait(llm, waiting, monkeypatch, caplog):
    monkeypatch.setattr(main, "SINGLE_FLIGHT_WAIT_S", 0.2)
    llm.gate.clear()
    llm.hold = lambda kind, n: n == 0
    first = Call(request())
    first.start()
    assert llm.entered.wait(TIMEOUT)
    with caplog.at_level(logging.WARNING, logger="yojanamitra.api"):
        repeat = Call(request())
        repeat.start()
        repeat.finish()                              # it answered on its own while the first was stuck
    assert repeat.error is None
    assert [r["status"] for r in repeat.response["results"]] == ["eligible", "not_eligible"]
    assert waiting.seen == {"count": 1, "gave_up": 1}
    assert first.is_alive()
    assert any("still running after 0.2 s" in r.getMessage() for r in caplog.records)
    llm.gate.set()
    first.finish()
    assert first.error is None and first.response == repeat.response


# ---------------------------------------------------------------------------
# request_key
# ---------------------------------------------------------------------------

def test_request_key_covers_everything_the_response_depends_on(monkeypatch):
    base = request_key(request())
    assert request_key(request()) == base
    assert request_key(request(f"  {TEXT}\n")) == base                  # read stripped, as the pipeline does
    assert request_key(request(language="xx")) == base                  # an unknown language runs in English
    for other in (request(OTHER_TEXT), request(language="hi"), request(clarification="I also own a cow."),
                  request(answers=[{"field": "age", "text": "41"}]), request(corrections={"age": 41})):
        assert request_key(other) != base
    assert request_key(request(clarification="   ")) == base            # ignored, as answer_list ignores it
    monkeypatch.setenv("FACT_PAIRING", "1")
    assert request_key(request()) != base                               # a flag changes what /match returns


def test_the_key_holds_no_request_text():
    key = request_key(request())
    assert len(key) == 64 and "farmer" not in key
