"""The demo cache: the part of data/cache a public server may start with.

    python scripts/demo_cache.py --keys-out ~/yojanamitra-archives/demo_keys.json

data/cache holds what was typed into the app, including test descriptions
that may be personal. A deployed server gets only entries made from the gold
set's own descriptions (data/gold/gold_set.jsonl, written for the project),
so the gold queries answer at once and without LLM quota on the demo:

- understand.jsonl: understand-v4.1 entries whose (text, language) is
  exactly a gold row's (description, stripped, as /match reads it; language).
  An entry for a gold description with a follow-up answer added is left
  out: the answer was typed by someone.
- understand.jsonl: phrase-understand-v4.1 entries, the wording of a
  follow-up question about a field (text "field:<name>"), which hold nothing
  anyone typed.
- generate.jsonl: entries whose key the gold queries themselves compute.
  generate.py keys an explanation by a hash of its whole prompt (the facts
  understood, the schemes, the language), so the keys are found by running
  every gold query through POST /match's handler, as check_match_unchanged.py
  does, with UNIT_GUARD, DOB_AGE and FACT_PAIRING all off and then all on,
  and recording every key generate.cache_key computes.

The recomputation never spends quota and never writes to data/cache: the
.env is not loaded, every LLM call raises instead (a query that would need
one is counted as refused), and the app reads copies of the two cache files
in a temporary folder, which are checked unchanged afterwards. It runs the
gold queries of every split, dev and test: nothing is scored. bge-m3 and the
index are loaded (HF_HUB_OFFLINE=1), so it takes a few minutes.

--keys-out writes the keys (hashes only, no text) for make_data_archive.py
--demo-keys. Reports give counts only, never a text.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from data_archive import CACHE_FILES, DEMO_KEYS_NAME, sha256_file  # noqa: E402

GOLD_PATH = ROOT / "data" / "gold" / "gold_set.jsonl"
CACHE_DIR = ROOT / "data" / "cache"
UNDERSTAND_VERSION = "understand-v4.1"
PHRASE_VERSION = "phrase-understand-v4.1"
FLAGS = ("UNIT_GUARD", "DOB_AGE", "FACT_PAIRING")


class NotCached(BaseException):
    """Raised instead of an LLM call. A BaseException, so the pipeline can't
    catch it and fall back to a template."""


def gold_ids(gold_path=GOLD_PATH):
    """{(description stripped, language): gold id} for every gold row."""
    ids = {}
    for line in Path(gold_path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            ids.setdefault((row["description"].strip(), row["language"]), row["id"])
    return ids


def gold_pairs(gold_path=GOLD_PATH):
    """{(description stripped, language)} for every gold row."""
    return set(gold_ids(gold_path))


def read_entries(path):
    """A cache file's entries as the app reads them: one per key, the last
    line for a key winning."""
    entries = {}
    path = Path(path)
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                entry = json.loads(line)
                entries[entry["key"]] = entry
    return list(entries.values())


def is_phrase(entry):
    return entry.get("prompt_version") == PHRASE_VERSION and str(entry.get("text", "")).startswith("field:")


def select(understand_entries, generate_entries, pairs, generate_keys):
    """(understand entries, generate entries) of the demo cache."""
    understand_kept = [e for e in understand_entries
                       if (e.get("prompt_version") == UNDERSTAND_VERSION
                           and (e.get("text"), e.get("language")) in pairs)
                       or is_phrase(e)]
    generate_kept = [e for e in generate_entries if e.get("key") in generate_keys]
    return understand_kept, generate_kept


def write_demo_cache(src_dir, dest_dir, pairs, generate_keys):
    """Writes the demo cache's two files and demo_keys.json into dest_dir;
    returns {"understand": n, "phrase": n, "generate": n}."""
    understand_kept, generate_kept = select(read_entries(Path(src_dir) / "understand.jsonl"),
                                            read_entries(Path(src_dir) / "generate.jsonl"), pairs, generate_keys)
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    for name, entries in (("understand.jsonl", understand_kept), ("generate.jsonl", generate_kept)):
        with open(dest_dir / name, "w", encoding="utf-8") as f:
            for entry in sorted(entries, key=lambda e: e["key"]):
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    keys = {"made_from": "data/gold/gold_set.jsonl",
            "understand": sorted(e["key"] for e in understand_kept),
            "generate": sorted(e["key"] for e in generate_kept)}
    (dest_dir / DEMO_KEYS_NAME).write_text(json.dumps(keys, indent=1) + "\n", encoding="utf-8")
    return {"understand": sum(not is_phrase(e) for e in understand_kept),
            "phrase": sum(is_phrase(e) for e in understand_kept), "generate": len(generate_kept)}


def collect_generate_keys(queries, run_query, generate_module, refused=NotCached):
    """Every key generate_module.cache_key computes while run_query(text,
    language) runs each query; also the queries that ran to the end, and how
    many were refused."""
    seen, answered, refused_count = set(), [], 0
    original = generate_module.cache_key

    def recording(prompt):
        key = original(prompt)
        seen.add(key)
        return key

    generate_module.cache_key = recording
    try:
        for text, language in queries:
            try:
                run_query(text, language)
                answered.append((text, language))
            except refused:
                refused_count += 1
    finally:
        generate_module.cache_key = original
    return seen, answered, refused_count


def recompute(gold_path=GOLD_PATH, cache_dir=CACHE_DIR):
    """The generate keys the gold queries use, flags off and all on, from
    copies of the caches, with every LLM call refused."""
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    sys.path.insert(0, str(ROOT / "backend"))
    import dotenv
    dotenv.load_dotenv = lambda *a, **k: False          # no .env, so no API keys in this process

    from app import generate, understand
    from app import main as api
    import label_categories as lc

    def refuse(*_args, **_kwargs):
        raise NotCached("this query needs an LLM call; refused")

    understand._generate = refuse
    understand._pools = refuse
    lc.pool_generate = refuse

    ids = gold_ids(gold_path)
    pairs = set(ids)
    report = {}
    with tempfile.TemporaryDirectory(prefix="ym-demo-cache-") as tmp:
        tmp = Path(tmp)
        before = {}
        for name in CACHE_FILES:
            shutil.copy2(Path(cache_dir) / name, tmp / name)
            before[name] = sha256_file(tmp / name)
        understand.CACHE_PATH = tmp / "understand.jsonl"
        generate.CACHE_PATH = tmp / "generate.jsonl"
        understand._cache.cache_clear()
        generate._cache.cache_clear()

        cached = understand._cache()
        queries = sorted((t, lang) for t, lang in pairs
                         if lang in api.LANGUAGES and 0 < len(t) <= api.MAX_QUERY_CHARS
                         and understand.cache_key(t, lang) in cached)
        report["gold_rows"], report["understanding_cached"] = len(pairs), len(queries)

        def run_query(text, language):
            api.match_schemes(api.MatchRequest(query=text, language=language))

        keys, answered_in = set(), {}
        for setting in ("off", "on"):
            for flag in FLAGS:
                os.environ[flag] = "1" if setting == "on" else "0"
            seen, answered, refused_count = collect_generate_keys(queries, run_query, generate)
            keys |= seen
            answered_in[setting] = set(answered)
            report[f"flags_{setting}"] = {"answered": len(answered), "refused": refused_count}
            print(f"flags {setting}: {len(answered)} gold queries answered from the cache, {refused_count} refused "
                  f"(would need an LLM call)")
        # Gold ids (never texts) that need no LLM call either way: for the smoke test.
        report["answered_in_both"] = sorted(ids[q] for q in answered_in["off"] & answered_in["on"])

        changed = [name for name in CACHE_FILES if sha256_file(tmp / name) != before[name]]
        if changed:
            raise SystemExit(f"error: the cache copies changed during the run ({changed}); something called a provider")
        in_cache = generate._cache()
    found = sorted(k for k in keys if k in in_cache)
    report["generate_keys"] = len(found)
    return found, report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keys-out", type=Path, required=True, help="where to write the generate keys (JSON)")
    args = ap.parse_args(argv)
    keys, report = recompute()
    args.keys_out.parent.mkdir(parents=True, exist_ok=True)
    args.keys_out.write_text(json.dumps({"generate": keys, "report": report}, indent=1) + "\n", encoding="utf-8")
    print(f"{report['gold_rows']} gold rows, {report['understanding_cached']} with a cached understanding; "
          f"{len(keys)} explanation keys found in the cache; written to {args.keys_out}")


if __name__ == "__main__":
    main()
