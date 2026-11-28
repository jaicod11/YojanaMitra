"""The fixtures in tests/fixtures have the shapes the real data has.

The real data is gitignored and CI has none, so the fixtures are synthetic.
These tests keep them honest: the constraint records pass the extraction
pipeline's own validators, and the chunks are exactly what the real chunker
makes from the fixture schemes."""
import importlib.util
import json
from pathlib import Path

import pytest

import extract_constraints

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SLUGS = sorted(p.stem for p in (FIXTURES / "schemes").glob("*.json"))
SCHEME_KEYS = {"slug", "scheme_name", "state", "level", "tags", "description", "benefits_text", "eligibility_text",
               "application_process_text", "documents_text", "faq_text", "last_updated", "source_url", "parse_flags"}


def load(kind, slug):
    return json.loads((FIXTURES / kind / f"{slug}.json").read_text(encoding="utf-8"))


def test_there_are_six_fixture_schemes_each_with_a_constraint_record():
    assert len(SLUGS) == 6
    assert sorted(p.stem for p in (FIXTURES / "constraints").glob("*.json")) == SLUGS


@pytest.mark.parametrize("slug", SLUGS)
def test_scheme_record_has_the_parser_fields(slug):
    scheme = load("schemes", slug)
    assert set(scheme) == SCHEME_KEYS
    assert scheme["slug"] == slug
    assert scheme["level"] in ("central", "state")
    assert (scheme["state"] is None) == (scheme["level"] == "central")


@pytest.mark.parametrize("slug", [s for s in SLUGS if not load("constraints", s).get("extraction_failed")])
def test_constraint_record_passes_the_extraction_validators(slug):
    record = load("constraints", slug)
    scheme = load("schemes", slug)
    assert extract_constraints.validate_constraints(record["constraints"]) is None
    assert set(record["constraints"]) == set(extract_constraints.EMPTY_CONSTRAINTS)
    assert extract_constraints.validate_provenance(record["provenance"], record["constraints"],
                                                   scheme["eligibility_text"]) is None


def test_the_failed_record_is_shaped_like_the_real_stand_ins():
    record = load("constraints", "fx-failed")
    assert record["extraction_failed"] is True
    assert record["failure_reason"]
    assert record["provenance"] == {}


def test_chunks_are_what_the_real_chunker_makes():
    spec = importlib.util.spec_from_file_location("make_chunks", FIXTURES / "make_chunks.py")
    make_chunks = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(make_chunks)
    expected = make_chunks.render(make_chunks.fixture_chunks())
    assert (FIXTURES / "chunks.jsonl").read_text(encoding="utf-8") == expected, \
        "tests/fixtures/chunks.jsonl is stale: run python tests/fixtures/make_chunks.py"
