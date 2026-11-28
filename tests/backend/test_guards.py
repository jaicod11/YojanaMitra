"""The guards in tests/conftest.py fire: a test that reaches data/cache, the
real data folder, an LLM provider, bge-m3 or the network is stopped."""
import io
import os
import socket
from pathlib import Path

from app import generate, main, matcher, retrieval, understand
import label_categories as lc

ROOT = Path(__file__).resolve().parents[2]


def test_opening_data_cache_is_refused(guard):
    with guard.expect("data/cache"):
        open(ROOT / "data" / "cache" / "understand.jsonl", encoding="utf-8")
    with guard.expect("data/cache"):
        (ROOT / "data" / "cache" / "generate.jsonl").read_text(encoding="utf-8")
    with guard.expect("data/cache"):
        io.open(str(ROOT / "data" / "cache" / "new.jsonl"), "w")
    with guard.expect("data/cache"):
        os.open(str(ROOT / "data" / "cache" / "new.jsonl"), os.O_RDONLY)


def test_opening_real_data_or_env_is_refused(guard):
    with guard.expect("real data/ folder"):
        (ROOT / "data" / "interim" / "schemes" / "pm-kisan.json").read_text(encoding="utf-8")
    with guard.expect("real data/ folder"):
        open(ROOT / "data" / "gold" / "gold_set.jsonl", encoding="utf-8")
    with guard.expect(".env"):
        open(ROOT / ".env", encoding="utf-8")


def test_a_swallowed_violation_still_fails_the_test(guard):
    """ForbiddenCall is a BaseException, so `except Exception` doesn't catch it."""
    def careless():
        try:
            understand._generate("prompt")
        except Exception:  # noqa: BLE001
            return "swallowed"
    with guard.expect("LLM provider"):
        careless()


def test_llm_provider_calls_are_refused(guard):
    with guard.expect("LLM provider"):
        understand._generate("prompt")
    with guard.expect("LLM provider"):
        understand._pools()
    with guard.expect("LLM provider"):
        understand.provider_status()
    for name in ("pool_generate", "call_gemini", "call_groq", "make_gemini_client", "make_groq_client"):
        with guard.expect("LLM provider"):
            getattr(lc, name)(None, "prompt", "model")


def test_understand_and_explain_cannot_reach_a_provider(guard, make_profile):
    with guard.expect("LLM provider"):
        understand.understand("I am a farmer in Telangana.", "en")
    matched = matcher.match(make_profile(), [], ["fx-farmer-support"])
    with guard.expect("LLM provider"):
        generate.explain(make_profile(), [], matched, "en")


def test_loading_bge_m3_or_the_index_is_refused(guard):
    with guard.expect("bge-m3"):
        retrieval.load_embedding_model("cpu", 512)
    with guard.expect("bge-m3"):
        retrieval.default_retriever()
    with guard.expect("bge-m3"):
        main.default_retriever()
    with guard.expect("bge-m3"):
        import sentence_transformers  # noqa: F401
    with guard.expect("FAISS"):
        import faiss  # noqa: F401


def test_network_is_refused(guard):
    with guard.expect("network"):
        socket.create_connection(("example.com", 443), timeout=1)
    with guard.expect("network"):
        socket.getaddrinfo("example.com", 443)
    with socket.socket() as s:
        with guard.expect("network"):
            s.connect(("127.0.0.1", 9))


def test_caches_point_at_tmp_not_data(corpus):
    for path in (understand.CACHE_PATH, generate.CACHE_PATH):
        assert corpus.cache_dir in path.parents
    for path in (matcher.CONSTRAINTS_DIR, matcher.SCHEMES_DIR, understand.SCHEMES_DIR, main.SCHEMES_DIR,
                 generate.CHUNKS_PATH):
        assert corpus.root in (path, *path.parents)


def test_matcher_uses_the_fake_encoder(encoder, make_profile):
    matcher.match(make_profile(occupation="farmer"), [], ["fx-farmer-support"], {"occupation": "high"})
    assert encoder.calls, "occupation similarity should go through the fake encoder"
