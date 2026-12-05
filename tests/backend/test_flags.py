"""Which feature flags are on: the startup log line and GET /health (#24).

Observability only: neither changes what /match returns. The lifespan runs
with the retriever and the chunk texts stubbed, so no model or index loads;
/health runs with provider_status stubbed, so no provider pool is built. The
flags and providers are shown only with the health token (test_limits.py
tests the token itself).
"""
import asyncio
import logging
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import dob, fact_pairing, generate, limits, main, unit_guard

ROOT = Path(__file__).resolve().parents[2]
# Stand-ins for what must never appear: another variable's value, a key.
SECRETS = {"GROQ_API_KEY": "gsk_test_not_a_real_key", "YM_SOMETHING_ELSE": "a value that is not a flag"}


@pytest.fixture
def server_logging():
    """Undo configure_server_logging() after the test: it changes the
    "yojanamitra" loggers for the whole process."""
    loggers = [logging.getLogger("yojanamitra"), logging.getLogger("yojanamitra.providers")]
    saved = [(lg, list(lg.handlers), lg.level, lg.propagate) for lg in loggers]
    yield
    for lg, handlers, level, propagate in saved:
        lg.handlers[:] = handlers
        lg.setLevel(level)
        lg.propagate = propagate


@pytest.fixture
def no_warm_up(monkeypatch):
    """The lifespan's warm-up without bge-m3, the index or the chunk files."""
    class Retriever:
        def search(self, *args, **kwargs):
            return []
    monkeypatch.setattr(main, "default_retriever", Retriever)
    monkeypatch.setattr(generate, "scheme_chunks", lambda slug: [])


def set_flags(monkeypatch, **values):
    for name, value in values.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)


def start_server():
    async def run():
        async with main.lifespan(main.app):
            pass
    asyncio.run(run())


# ---------------------------------------------------------------------------
# The registry
# ---------------------------------------------------------------------------

def test_every_flag_a_module_defines_is_listed():
    defined = set()
    for path in (ROOT / "backend" / "app").glob("*.py"):
        defined |= set(re.findall(r'^FLAG = "([A-Z_]+)"', path.read_text(encoding="utf-8"), re.M))
    assert defined == set(main.FEATURE_FLAGS) == {"UNIT_GUARD", "DOB_AGE", "FACT_PAIRING"}
    assert main.FEATURE_FLAGS == {unit_guard.FLAG: unit_guard.enabled, dob.FLAG: dob.enabled,
                                  fact_pairing.FLAG: fact_pairing.enabled}


def test_the_tests_start_with_every_flag_off():
    # conftest clears every listed flag, whatever the shell has set.
    assert main.flag_states() == {"UNIT_GUARD": False, "DOB_AGE": False, "FACT_PAIRING": False}


# ---------------------------------------------------------------------------
# The startup log line
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("guard, dob_age, pairing, line", [
    (None, None, None, "flags: UNIT_GUARD=off DOB_AGE=off FACT_PAIRING=off"),
    ("1", None, None, "flags: UNIT_GUARD=on DOB_AGE=off FACT_PAIRING=off"),
    (None, "1", None, "flags: UNIT_GUARD=off DOB_AGE=on FACT_PAIRING=off"),
    (None, None, "1", "flags: UNIT_GUARD=off DOB_AGE=off FACT_PAIRING=on"),
    ("1", "1", "1", "flags: UNIT_GUARD=on DOB_AGE=on FACT_PAIRING=on"),
    ("true", "0", "yes", "flags: UNIT_GUARD=off DOB_AGE=off FACT_PAIRING=off"),   # on only for exactly "1"
])
def test_startup_logs_one_line_with_every_flag_and_its_state(monkeypatch, capsys, server_logging, no_warm_up,
                                                             guard, dob_age, pairing, line):
    set_flags(monkeypatch, UNIT_GUARD=guard, DOB_AGE=dob_age, FACT_PAIRING=pairing)
    start_server()
    err = capsys.readouterr().err
    lines = [x for x in err.splitlines() if "flags:" in x]
    assert len(lines) == 1 and lines[0].endswith(line), err
    assert lines[0].split("flags:")[0].strip() == "INFO:"                   # uvicorn's format, nothing else


def test_the_startup_line_holds_names_and_on_off_only(monkeypatch, capsys, server_logging, no_warm_up):
    set_flags(monkeypatch, UNIT_GUARD="yes please", DOB_AGE="1", FACT_PAIRING="1")
    start_server()
    err = capsys.readouterr().err
    line = next(x for x in err.splitlines() if "flags:" in x)
    assert re.fullmatch(r"INFO:\s+flags:( [A-Z_]+=(on|off))+", line), line
    for value in [*SECRETS.values(), "yes please"]:
        assert value not in err


def test_the_line_comes_before_the_warm_up(monkeypatch, capsys, server_logging):
    # If loading the index fails, the flags are already in the log.
    class Broken:
        def search(self, *args, **kwargs):
            raise RuntimeError("no index")
    monkeypatch.setattr(main, "default_retriever", Broken)
    set_flags(monkeypatch, UNIT_GUARD="1", DOB_AGE=None)
    with pytest.raises(RuntimeError, match="no index"):
        start_server()
    assert "flags: UNIT_GUARD=on DOB_AGE=off FACT_PAIRING=off" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# GET /health
# ---------------------------------------------------------------------------

HEALTH_TOKEN = "health-token-for-tests"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "provider_status", lambda: [])
    monkeypatch.setattr(main, "LIMITS", limits.Guard(limits.Settings(health_token=HEALTH_TOKEN)))
    # no `with`: the lifespan doesn't run
    return TestClient(main.app, headers={"X-Health-Token": HEALTH_TOKEN})


@pytest.mark.parametrize("guard, dob_age, pairing, flags", [
    (None, None, None, {"UNIT_GUARD": False, "DOB_AGE": False, "FACT_PAIRING": False}),
    ("1", None, None, {"UNIT_GUARD": True, "DOB_AGE": False, "FACT_PAIRING": False}),
    (None, "1", None, {"UNIT_GUARD": False, "DOB_AGE": True, "FACT_PAIRING": False}),
    (None, None, "1", {"UNIT_GUARD": False, "DOB_AGE": False, "FACT_PAIRING": True}),
    ("1", "1", "1", {"UNIT_GUARD": True, "DOB_AGE": True, "FACT_PAIRING": True}),
    ("on", "true", "yes", {"UNIT_GUARD": False, "DOB_AGE": False, "FACT_PAIRING": False}),
])
def test_health_lists_every_flag_as_true_or_false(monkeypatch, client, guard, dob_age, pairing, flags):
    set_flags(monkeypatch, UNIT_GUARD=guard, DOB_AGE=dob_age, FACT_PAIRING=pairing)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "flags": flags, "providers": []}
    assert all(type(v) is bool for v in response.json()["flags"].values())     # never the raw value
    assert not any(value in response.text for value in SECRETS.values())


def test_health_reads_the_flags_on_every_request(monkeypatch, client):
    # As /match does: the flags come from the environment at each request.
    assert client.get("/health").json()["flags"]["DOB_AGE"] is False
    monkeypatch.setenv("DOB_AGE", "1")
    assert client.get("/health").json()["flags"]["DOB_AGE"] is True
