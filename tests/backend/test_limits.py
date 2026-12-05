"""The limits for a public /match (app/limits.py, main.match_endpoint):
concurrency, per-client and global daily limits, the client address, the
health token and the language check. A clock the test moves stands in for
time; no test sleeps.

None of this may change what /match returns: under the limits a request gets
exactly what match_schemes gives (the last section)."""
import threading
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import limits, main, understand
from app.understand import PROFILE_KEYS

# 2026-12-03 10:00:00 UTC
NOON_ISH = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc).timestamp()


class Clock:
    def __init__(self, now=NOON_ISH):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def next_utc_midnight(now):
    return (int(now) // 86_400 + 1) * 86_400


def settings(**kw):
    big = 1_000_000
    base = dict(max_concurrent=64, per_minute=big, per_day=big, global_daily=big)
    return limits.Settings(**{**base, **kw})


# ---------------------------------------------------------------------------
# Settings from the environment
# ---------------------------------------------------------------------------

def test_defaults_when_nothing_is_set():
    s = limits.Settings.from_env({})
    assert (s.max_concurrent, s.per_minute, s.per_day, s.global_daily) == (2, 5, 30, 40)
    assert s.trusted_proxies == frozenset() and s.health_token == ""


def test_blank_means_default_and_values_are_read():
    env = {"MAX_CONCURRENT_MATCH": "", "RATE_LIMIT_PER_MINUTE": " 7 ", "RATE_LIMIT_PER_DAY": "50",
           "GLOBAL_DAILY_CAP": "0", "TRUSTED_PROXY_IPS": "172.30.0.10, ::1,", "HEALTH_TOKEN": " tok "}
    s = limits.Settings.from_env(env)
    assert (s.max_concurrent, s.per_minute, s.per_day, s.global_daily) == (2, 7, 50, 0)
    assert s.trusted_proxies == frozenset({"172.30.0.10", "::1"})
    assert s.health_token == "tok"


@pytest.mark.parametrize("name, raw", [("MAX_CONCURRENT_MATCH", "0"), ("MAX_CONCURRENT_MATCH", "two"),
                                       ("RATE_LIMIT_PER_MINUTE", "-1"), ("RATE_LIMIT_PER_DAY", "1.5"),
                                       ("GLOBAL_DAILY_CAP", "-3")])
def test_a_bad_value_falls_back_to_the_default(name, raw, caplog):
    defaults = limits.Settings.from_env({})
    assert limits.Settings.from_env({name: raw}) == defaults
    assert name in caplog.text and raw not in caplog.text.replace(name, "")


def test_a_trusted_proxy_entry_that_is_not_an_address_is_ignored(caplog):
    s = limits.Settings.from_env({"TRUSTED_PROXY_IPS": "caddy, 10.0.0.2"})
    assert s.trusted_proxies == frozenset({"10.0.0.2"})
    assert "caddy" not in caplog.text


def test_the_start_up_line_never_shows_the_token():
    line = limits.Settings.from_env({"HEALTH_TOKEN": "s3cret-value"}).describe()
    assert "s3cret-value" not in line and "health_token=set" in line
    assert "global_cap=40/day" in line and "per_ip=5/min,30/day" in line
    assert "health_token=unset" in limits.Settings.from_env({}).describe()


# ---------------------------------------------------------------------------
# RateLimiter, DailyCap, Slots
# ---------------------------------------------------------------------------

def test_per_minute_limit_is_a_sliding_window():
    clock = Clock()
    rl = limits.RateLimiter(per_minute=2, per_day=100, clock=clock)
    assert rl.take("a") is None
    clock.advance(30)
    assert rl.take("a") is None
    assert rl.take("a") == "minute"
    assert rl.retry_after("a", "minute") == 31            # the first request leaves the window in 30 s
    assert rl.take("b") is None                            # another client has its own count
    clock.advance(30)                                      # the first is now 60 s old
    assert rl.take("a") is None
    assert rl.take("a") == "minute"


def test_per_day_limit_resets_at_utc_midnight():
    clock = Clock()
    rl = limits.RateLimiter(per_minute=100, per_day=2, clock=clock)
    assert rl.take("a") is None and rl.take("a") is None
    assert rl.take("a") == "day"
    assert rl.retry_after("a", "day") == next_utc_midnight(clock.now) - clock.now
    clock.now = next_utc_midnight(clock.now) + 1
    assert rl.take("a") is None


def test_a_refused_request_is_not_counted_and_give_back_uncounts():
    clock = Clock()
    rl = limits.RateLimiter(per_minute=1, per_day=100, clock=clock)
    assert rl.take("a") is None
    assert rl.take("a") == "minute"                        # refused: still one counted
    rl.give_back("a")
    assert rl.take("a") is None


def test_idle_clients_are_forgotten(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(limits.RateLimiter, "MAX_CLIENTS", 3)
    rl = limits.RateLimiter(per_minute=5, per_day=5, clock=clock)
    for c in "abcd":
        rl.take(c)
    clock.now = next_utc_midnight(clock.now) + 61
    rl.take("e")
    assert set(rl._recent) == {"e"} and set(rl._daily) == {"e"}


def test_daily_cap_counts_per_utc_day():
    clock = Clock()
    cap = limits.DailyCap(2, clock)
    assert cap.take() and cap.take() and not cap.take()
    assert cap.used_today() == 2
    clock.now = next_utc_midnight(clock.now)
    assert cap.used_today() == 0
    assert cap.take()


def test_a_zero_cap_never_takes():
    assert not limits.DailyCap(0).take()


def test_slots_never_wait():
    slots = limits.Slots(1)
    assert slots.try_acquire()
    assert not slots.try_acquire()
    slots.release()
    assert slots.try_acquire()


# ---------------------------------------------------------------------------
# The client's address, and the health token
# ---------------------------------------------------------------------------

TRUSTED = frozenset({"172.30.0.10"})


@pytest.mark.parametrize("peer, xff, expected", [
    ("172.30.0.10", "203.0.113.5", "203.0.113.5"),                     # from the proxy: the client it names
    ("172.30.0.10", "1.2.3.4, 203.0.113.5", "203.0.113.5"),            # only the entry the proxy added
    ("172.30.0.10", " 2001:db8::1 ", "2001:db8::1"),
    ("172.30.0.10", "not-an-ip", "172.30.0.10"),
    ("172.30.0.10", None, "172.30.0.10"),
    ("198.51.100.9", "203.0.113.5", "198.51.100.9"),                   # anyone else: the header is ignored
    (None, "203.0.113.5", "unknown"),
])
def test_client_ip(peer, xff, expected):
    assert limits.client_ip(peer, xff, TRUSTED) == expected


@pytest.mark.parametrize("sent, expected, ok", [
    ("tok", "tok", True), ("tok", "", False), ("", "", False), (None, "tok", False), ("tok2", "tok", False),
])
def test_health_token_ok(sent, expected, ok):
    assert limits.health_token_ok(sent, expected) is ok


# ---------------------------------------------------------------------------
# call_gate: the global cap counts a request at its first LLM call
# ---------------------------------------------------------------------------

def test_the_gate_passes_calls_through_outside_a_request():
    calls = []
    gated = limits.call_gate(lambda prompt: calls.append(prompt) or ("raw", "p", "m"))
    assert gated("x") == ("raw", "p", "m") and calls == ["x"]


def test_the_gate_counts_a_request_once_and_refuses_before_calling():
    calls = []
    gated = limits.call_gate(lambda prompt: calls.append(prompt) or "ok")
    cap = limits.DailyCap(1)
    with limits.counting(cap) as budget:
        assert not budget.counted
        gated("understand")
        gated("explain")                                   # the same request: not counted again
        assert budget.counted
    assert cap.used_today() == 1
    with limits.counting(cap) as budget:
        with pytest.raises(limits.CapReached):
            gated("another request")
        assert not budget.counted
    assert calls == ["understand", "explain"]              # the refused call was never made


def test_cap_reached_is_not_an_understand_error():
    # The pipeline catches UnderstandError and answers without a profile; the
    # cap must end the request instead.
    assert not issubclass(limits.CapReached, understand.UnderstandError)


def test_wrapping_twice_wraps_once():
    gated = limits.call_gate(lambda prompt: prompt)
    assert limits.call_gate(gated) is gated


def test_main_wraps_understands_generate_at_import(generate_as_imported):
    assert getattr(generate_as_imported, "_counts_daily_cap", False)
    assert generate_as_imported.__wrapped__.__module__ == "app.understand"
    assert generate_as_imported.__wrapped__.__name__ == "_generate"
    module = SimpleNamespace(_generate=generate_as_imported)
    main.install_call_gate(module)
    assert module._generate is generate_as_imported         # not wrapped a second time


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("reason", ["busy", "minute", "day", "cap"])
def test_every_message_has_english_hindi_and_telugu(reason):
    texts = limits.MESSAGES[reason]
    assert set(texts) == {"en", "hi", "te"} and all(t.strip() for t in texts.values())
    assert limits.message(reason, "ta") == texts["en"] == limits.message(reason, "bn")


# ---------------------------------------------------------------------------
# Over HTTP
# ---------------------------------------------------------------------------

def empty_response():
    return main.MatchResponse(profile_confidence=[], clarifying_question=None, notice=None, results=[])


@pytest.fixture
def stub_pipeline(monkeypatch):
    """match_schemes answers at once with an empty response; .calls counts it."""
    calls = []

    def stub(request):
        calls.append(request.language)
        return empty_response()
    monkeypatch.setattr(main, "match_schemes", stub)
    return calls


def install(monkeypatch, clock=None, **kw):
    guard = limits.Guard(settings(**kw), clock or Clock())
    monkeypatch.setattr(main, "LIMITS", guard)
    return guard


def post(client, language="en", query="I am a farmer.", **headers):
    return client.post("/match", json={"query": query, "language": language}, headers=headers)


def test_per_ip_minute_limit_over_http(monkeypatch, stub_pipeline):
    clock = Clock()
    install(monkeypatch, clock, per_minute=5)
    client = TestClient(main.app)
    assert [post(client).status_code for _ in range(5)] == [200] * 5
    refused = post(client, "te")
    assert refused.status_code == 429
    assert refused.json() == {"detail": limits.MESSAGES["minute"]["te"], "reason": "minute"}
    assert 1 <= int(refused.headers["Retry-After"]) <= 61
    assert len(stub_pipeline) == 5                          # the refused one never ran
    clock.advance(60)
    assert post(client).status_code == 200


def test_per_ip_day_limit_over_http(monkeypatch, stub_pipeline):
    clock = Clock()
    install(monkeypatch, clock, per_day=3)
    client = TestClient(main.app)
    assert [post(client).status_code for _ in range(3)] == [200] * 3
    refused = post(client, "hi")
    assert refused.status_code == 429
    assert refused.json() == {"detail": limits.MESSAGES["day"]["hi"], "reason": "day"}
    assert int(refused.headers["Retry-After"]) == next_utc_midnight(clock.now) - clock.now
    clock.now = next_utc_midnight(clock.now)
    assert post(client).status_code == 200


def test_forwarded_for_counts_per_client_only_from_a_trusted_proxy(monkeypatch, stub_pipeline):
    client = TestClient(main.app)                           # its connections come from "testclient"
    install(monkeypatch, per_minute=1, trusted_proxies=frozenset({"testclient"}))
    assert post(client, **{"X-Forwarded-For": "203.0.113.5"}).status_code == 200
    assert post(client, **{"X-Forwarded-For": "203.0.113.6"}).status_code == 200
    assert post(client, **{"X-Forwarded-For": "203.0.113.6"}).status_code == 429
    # A client can't pick a new address by sending its own header first.
    assert post(client, **{"X-Forwarded-For": "9.9.9.9, 203.0.113.6"}).status_code == 429

    install(monkeypatch, per_minute=1)                     # no trusted proxy: the header is ignored
    assert post(client, **{"X-Forwarded-For": "203.0.113.5"}).status_code == 200
    assert post(client, **{"X-Forwarded-For": "203.0.113.7"}).status_code == 429


def test_busy_beyond_max_concurrent_and_not_counted(monkeypatch):
    install(monkeypatch, max_concurrent=1, per_minute=2)
    entered, release = threading.Event(), threading.Event()

    def slow(request):
        entered.set()
        assert release.wait(10)
        return empty_response()
    monkeypatch.setattr(main, "match_schemes", slow)

    first = {}
    worker = threading.Thread(target=lambda: first.setdefault("r", post(TestClient(main.app))))
    worker.start()
    try:
        assert entered.wait(10)
        busy = post(TestClient(main.app), "hi")
        assert busy.status_code == 503
        assert busy.json() == {"detail": limits.MESSAGES["busy"]["hi"], "reason": "busy"}
        assert busy.headers["Retry-After"] == "60"
    finally:
        release.set()
        worker.join(10)
    assert first["r"].status_code == 200
    # The busy request gave its per-minute place back: one more fits (2 in all) ...
    assert post(TestClient(main.app)).status_code == 200
    # ... and then the minute is full.
    assert post(TestClient(main.app)).json()["reason"] == "minute"


def test_a_failing_pipeline_gives_its_place_back(monkeypatch):
    install(monkeypatch, max_concurrent=1)

    def boom(request):
        raise RuntimeError("pipeline failed")
    monkeypatch.setattr(main, "match_schemes", boom)
    client = TestClient(main.app, raise_server_exceptions=False)
    assert post(client).status_code == 500
    monkeypatch.setattr(main, "match_schemes", lambda request: empty_response())
    assert post(client).status_code == 200


def test_unknown_language_is_a_422_and_not_counted(monkeypatch, stub_pipeline):
    install(monkeypatch, per_minute=1)
    client = TestClient(main.app)
    for language in ("fr", "EN", ""):
        response = post(client, language)
        assert response.status_code == 422
        assert "language must be one of" in response.text
    assert post(client, "en").status_code == 200           # the 422s took no place
    assert stub_pipeline == ["en"]


def test_a_missing_language_is_still_english(monkeypatch, stub_pipeline):
    install(monkeypatch)
    assert TestClient(main.app).post("/match", json={"query": "I am a farmer."}).status_code == 200
    assert stub_pipeline == ["en"]


# -- the global cap, through the real pipeline (fake provider, fake retriever) --

TEXT = "I am a farmer in Andhra Pradesh. I am 40 years old and I own 2 acres."
OTHER = "I am a widow in Telangana."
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


class OneSchemeRetriever:
    def __init__(self, corpus, slug):
        self.corpus, self.slug = corpus, slug

    def search(self, query, k=10, mode="hybrid"):
        scheme = self.corpus.scheme(self.slug)
        return [{"slug": self.slug, "scheme_name": scheme["scheme_name"], "score": 1.0, "state": scheme["state"],
                 "level": scheme["level"], "category": None,
                 "evidence": {"chunk_id": f"{self.slug}::overview", "section": "overview",
                              "text": f"overview of {self.slug}"}}]


@pytest.fixture
def gated_llm(fake_llm, corpus, monkeypatch):
    """The fake provider behind the gate, as main installs it on the real one."""
    monkeypatch.setattr(understand, "_generate", limits.call_gate(fake_llm.generate))
    monkeypatch.setattr(main, "default_retriever", lambda: OneSchemeRetriever(corpus, "fx-farmer-support"))
    return fake_llm


def understood_other():
    return {**UNDERSTOOD, "profile": {**UNDERSTOOD["profile"], "occupation": None, "land_acres": None, "age": None,
                                      "state": "Telangana"},
            "confidence": {"state": "high"}, "evidence": {"state": "Telangana"}}


def test_the_global_cap_counts_new_searches_not_cached_ones(monkeypatch, gated_llm):
    clock = Clock()
    guard = install(monkeypatch, clock, global_daily=1, max_concurrent=1)
    client = TestClient(main.app)

    gated_llm.answer(UNDERSTOOD, EXPLAINED)
    first = post(client, query=TEXT)
    assert first.status_code == 200 and len(gated_llm.prompts) == 2     # understand and explain: one search
    assert guard.cap.used_today() == 1

    again = post(client, query=TEXT)                        # all from the caches: never counted
    assert again.status_code == 200 and again.json() == first.json()
    assert len(gated_llm.prompts) == 2 and guard.cap.used_today() == 1

    refused = post(client, "te", query=OTHER)               # would need an LLM call
    assert refused.status_code == 429
    assert refused.json() == {"detail": limits.MESSAGES["cap"]["te"], "reason": "cap"}
    assert int(refused.headers["Retry-After"]) == next_utc_midnight(clock.now) - clock.now
    assert len(gated_llm.prompts) == 2                      # refused before the call was made

    assert post(client, query=TEXT).status_code == 200      # cached, and the slot was given back

    clock.now = next_utc_midnight(clock.now)                # a new UTC day
    gated_llm.answer(understood_other())                   # another state: no explain() call
    assert post(client, query=OTHER).status_code == 200
    assert guard.cap.used_today() == 1


def test_a_zero_cap_serves_only_cached_answers(monkeypatch, gated_llm):
    install(monkeypatch, global_daily=1)
    client = TestClient(main.app)
    gated_llm.answer(UNDERSTOOD, EXPLAINED)
    cached = post(client, query=TEXT).json()

    install(monkeypatch, global_daily=0)
    assert post(client, query=TEXT).json() == cached
    assert post(client, query=OTHER).json()["reason"] == "cap"


def test_outside_a_request_the_gate_never_refuses(monkeypatch, gated_llm):
    # Scripts and check_match_unchanged.py call match_schemes directly.
    install(monkeypatch, global_daily=0)
    gated_llm.answer(UNDERSTOOD, EXPLAINED)
    assert main.match_schemes(main.MatchRequest(query=TEXT, language="en")).results


# ---------------------------------------------------------------------------
# Under the limits nothing changes
# ---------------------------------------------------------------------------

def test_under_the_limits_the_response_is_match_schemes_own(monkeypatch, fake_llm, corpus):
    monkeypatch.setattr(main, "default_retriever", lambda: OneSchemeRetriever(corpus, "fx-farmer-support"))
    fake_llm.answer(UNDERSTOOD, EXPLAINED)
    direct = main.match_schemes(main.MatchRequest(query=TEXT, language="en")).model_dump(mode="json")
    install(monkeypatch, max_concurrent=1, per_minute=1, per_day=1, global_daily=1)
    over_http = TestClient(main.app).post("/match", json={"query": TEXT, "language": "en"})
    assert over_http.status_code == 200 and over_http.json() == direct


# ---------------------------------------------------------------------------
# /health
# ---------------------------------------------------------------------------

@pytest.fixture
def health_client(monkeypatch):
    monkeypatch.setattr(main, "provider_status", lambda: [{"provider": "gemini", "keys": 1}])
    return TestClient(main.app)


def test_health_without_a_configured_token_is_status_only(monkeypatch, health_client):
    install(monkeypatch)
    assert health_client.get("/health").json() == {"status": "ok"}
    assert health_client.get("/health", headers={"X-Health-Token": ""}).json() == {"status": "ok"}
    assert health_client.get("/health", headers={"X-Health-Token": "anything"}).json() == {"status": "ok"}


def test_health_shows_flags_and_providers_only_with_the_token(monkeypatch, health_client):
    install(monkeypatch, health_token="right-token")
    assert health_client.get("/health").json() == {"status": "ok"}
    assert health_client.get("/health", headers={"X-Health-Token": "wrong"}).json() == {"status": "ok"}
    full = health_client.get("/health", headers={"X-Health-Token": "right-token"}).json()
    assert full == {"status": "ok", "flags": main.flag_states(), "providers": [{"provider": "gemini", "keys": 1}]}
    assert "right-token" not in health_client.get("/health", headers={"X-Health-Token": "right-token"}).text


def test_the_browser_may_ask_health(monkeypatch, health_client):
    install(monkeypatch)
    origin = main.ALLOWED_ORIGINS[0]
    response = health_client.get("/health", headers={"Origin": origin})
    assert response.headers["access-control-allow-origin"] == origin


@pytest.mark.parametrize("raw", [None, "", "  ", " , "])
def test_a_blank_allowed_origins_means_the_default(raw):
    # deploy/backend.env lists ALLOWED_ORIGINS with no value; blank must not
    # mean "no origin at all".
    assert main.allowed_origins(raw) == [main.DEFAULT_ORIGINS]


def test_allowed_origins_are_exact_and_without_a_trailing_slash():
    assert main.allowed_origins(" https://a.example/ ,http://localhost:8080") == \
        ["https://a.example", "http://localhost:8080"]
    with pytest.raises(ValueError):
        main.allowed_origins("https://*.workers.dev")


def test_the_messages_are_listed_for_review():
    review = (Path(__file__).resolve().parents[2] / "docs" / "TRANSLATIONS_REVIEW.md").read_text(encoding="utf-8")
    for reason, texts in limits.MESSAGES.items():
        row = f"| `backend.limits.{reason}` | {texts['en']} | {texts['hi']} | {texts['te']} |"
        assert row in review, reason
