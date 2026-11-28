"""Rebuild tests/fixtures/chunks.jsonl from the fixture scheme records with the
real chunker, scripts/build_chunks.build(), so the fixture chunks have exactly
the shape data/processed/chunks.jsonl has. Run it after editing a fixture
scheme:

    python tests/fixtures/make_chunks.py

tests/backend/test_fixtures.py fails if the committed file and the chunker's
output drift apart.
"""
import json
import sys
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent
sys.path.insert(0, str(FIXTURES.parents[1] / "scripts"))
import build_chunks  # noqa: E402


def fixture_chunks():
    schemes = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((FIXTURES / "schemes").glob("*.json"))]
    categories = json.loads((FIXTURES / "categories.json").read_text(encoding="utf-8"))
    return build_chunks.build(schemes, categories)


def render(chunks):
    return "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in chunks)


if __name__ == "__main__":
    chunks = fixture_chunks()
    (FIXTURES / "chunks.jsonl").write_text(render(chunks), encoding="utf-8")
    print(f"wrote {len(chunks)} chunks to {FIXTURES / 'chunks.jsonl'}")
