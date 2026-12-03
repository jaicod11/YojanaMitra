"""Check that POST /match's handler still answers as it did, on cached queries only.

    python scripts/check_match_unchanged.py --save        # save a baseline
    python scripts/check_match_unchanged.py               # compare with it
    python scripts/check_match_unchanged.py --limit 20    # only the first 20 cached queries

Runs app.main.match_schemes in-process on queries that already have an
understand-v4.1 result in data/cache/understand.jsonl, and diffs each JSON
response against the saved baseline, path by path.

It can never spend LLM quota:
- the repo-root .env is never loaded, so the process has no API keys;
- understand._generate, the one route every LLM call in the app takes
  (understand, explain and phrase_question), raises NotCached instead of
  calling a provider, and so do understand._pools and the pool's
  pool_generate. A query that would need any call, because its explanation
  or its clarifying question isn't cached, is reported as refused. It is not
  run, and it doesn't fall back to a template;
- a query whose understanding isn't cached is refused before it runs.

It never writes to data/cache: both cache files are copied to a temporary
folder, the app reads the copies, and the script checks the copies are
unchanged afterwards. Retrieval runs for real, so bge-m3 and the FAISS index
are loaded, with the Hugging Face Hub offline (HF_HUB_OFFLINE=1).

UNIT_GUARD is forced off unless --unit-guard is given, DOB_AGE unless
--dob-age is given, and FACT_PAIRING unless --fact-pairing is given. The
baseline records which.

The baseline holds the responses, and so what people typed into the cached
queries. It is therefore written outside the repo by default
(~/.cache/yojanamitra/match_baseline.json). Reports name a query by its gold
id, or by its cache key when it is not a gold row, and never by its text.

--allow PATH (repeatable) and --allow-file FILE name the differences a change
is expected to make. Each is an exact JSON path, such as
profile_confidence[0].source; wildcards are refused. Every allowed difference
seen is listed, with its query, path and kind (added, removed or changed),
and so is every unexpected one. Values are never printed, because they can
quote what the person typed.

It also checks every answer's "How we checked this" against its status
(app.main.status_unexplained): a not_eligible result needs a fail row, and a
needs_checking result a decisive row that didn't pass. Each result that
breaks this is listed by query, index, status and scheme slug.

Exit status: 0 when every difference is at an allowed path (or there is
none) and no result breaks the checks invariant, 1 otherwise. --save always
saves, and lists such results without failing.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "data" / "cache"
GOLD_PATH = ROOT / "data" / "gold" / "gold_set.jsonl"
DEFAULT_BASELINE = Path.home() / ".cache" / "yojanamitra" / "match_baseline.json"
CACHE_FILES = ("understand.jsonl", "generate.jsonl")


class NotCached(BaseException):
    """Raised instead of an LLM call. A BaseException, so neither main.py nor
    generate.py can catch it and quietly fall back to a template."""


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    except OSError:
        return None


def code_state():
    head = git("log", "-1", "--format=%H")
    dirty = git("diff", "--quiet", "HEAD", "--", "backend", "scripts")
    return {"commit": head.stdout.strip() if head and head.returncode == 0 else None,
            "backend_or_scripts_uncommitted": None if dirty is None else dirty.returncode == 1}


def gold_labels():
    """description -> gold id, for naming queries without printing them."""
    labels = {}
    for line in GOLD_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            labels[row["description"].strip()] = row["id"]
    return labels


def label_for(entry, labels):
    text = entry["text"].strip()
    if text in labels:
        return labels[text]
    for description, gold_id in labels.items():
        if text.startswith(description + " "):
            return f"{gold_id}+clarification"
    return f"cache:{entry['key'][:12]}"


def diff_paths(a, b, path=""):
    """(exact JSON path, kind) for every place two JSON values differ. kind is
    "added" (only in the new response), "removed" (only in the baseline) or
    "changed". Items past the end of the shorter list are reported one by
    one, at their exact index. 1 and 1.0 count as different, as they would
    in the bytes."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for key in sorted(set(a) | set(b)):
            sub = f"{path}.{key}" if path else key
            if key not in a:
                out.append((sub, "added"))
            elif key not in b:
                out.append((sub, "removed"))
            else:
                out += diff_paths(a[key], b[key], sub)
        return out
    if isinstance(a, list) and isinstance(b, list):
        out = [d for i in range(min(len(a), len(b))) for d in diff_paths(a[i], b[i], f"{path}[{i}]")]
        out += [(f"{path}[{i}]", "removed") for i in range(len(b), len(a))]
        out += [(f"{path}[{i}]", "added") for i in range(len(a), len(b))]
        return out
    return [] if (type(a) is type(b) and a == b) else [(path or "$", "changed")]


def allowed_paths(args):
    """The exact JSON paths given with --allow and in --allow-file. No
    wildcards: a path is allowed only if it is spelled out in full."""
    paths = set(args.allow or [])
    for file in args.allow_file or []:
        for line in file.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                paths.add(line.strip())
    bad = sorted(p for p in paths if any(c in p for c in "*?") or re.search(r"\[\s*\]|\[[^\]0-9]", p))
    if bad:
        sys.exit(f"error: --allow takes exact JSON paths such as profile_confidence[0].source; not {bad}")
    return paths


def run(args):
    os.environ["UNIT_GUARD"] = "1" if args.unit_guard else "0"
    os.environ["DOB_AGE"] = "1" if args.dob_age else "0"
    os.environ["FACT_PAIRING"] = "1" if args.fact_pairing else "0"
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

    labels = gold_labels()
    responses, refused = {}, []
    with tempfile.TemporaryDirectory(prefix="ym-match-check-") as tmp:
        tmp = Path(tmp)
        originals = {}
        for name in CACHE_FILES:
            shutil.copy2(CACHE_DIR / name, tmp / name)
            originals[name] = sha256(tmp / name)
        understand.CACHE_PATH = tmp / "understand.jsonl"
        generate.CACHE_PATH = tmp / "generate.jsonl"
        understand._cache.cache_clear()
        generate._cache.cache_clear()

        cache = understand._cache()
        entries = sorted((e for e in cache.values() if e.get("prompt_version") == understand.PROMPT_VERSION),
                         key=lambda e: e["key"])
        if args.limit:
            entries = entries[:args.limit]
        print(f"{len(entries)} cached {understand.PROMPT_VERSION} queries; UNIT_GUARD={os.environ['UNIT_GUARD']}, "
              f"DOB_AGE={os.environ['DOB_AGE']}, FACT_PAIRING={os.environ['FACT_PAIRING']}")

        for i, entry in enumerate(entries, 1):
            label = label_for(entry, labels)
            text, language = entry["text"], entry["language"]
            if not 0 < len(text.strip()) <= api.MAX_QUERY_CHARS or language not in api.LANGUAGES \
                    or understand.cache_key(text.strip(), language) not in cache:
                refused.append(label)
                continue
            try:
                response = api.match_schemes(api.MatchRequest(query=text, language=language))
            except NotCached:
                refused.append(label)
                continue
            responses[entry["key"]] = {"label": label, "response": json.loads(response.model_dump_json())}
            if i % 20 == 0:
                print(f"  {i}/{len(entries)}")

        changed = [name for name in CACHE_FILES if sha256(tmp / name) != originals[name]]
        if changed:
            sys.exit(f"error: the cache copies changed during the run ({changed}); something called a provider")
    print(f"answered from cache: {len(responses)}; refused (would need an LLM call): {len(refused)}")
    broken = sorted((r["label"], i, res["status"], res["slug"])
                    for r in responses.values() for i, res in enumerate(r["response"]["results"])
                    if api.status_unexplained(res["status"], res.get("checks", [])))
    return responses, refused, broken


def report_broken(responses, broken):
    """Lists the results whose checks contradict their status."""
    total = sum(len(r["response"]["results"]) for r in responses.values())
    print(f"\nchecks invariant: {total} results; {len(broken)} contradict their status"
          f" (in {len({b[0] for b in broken})} queries)")
    for label, i, status, slug in broken:
        print(f"  {label:26s} results[{i}] {status:15s} {slug}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--save", action="store_true", help="write the baseline instead of comparing with it")
    ap.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    ap.add_argument("--limit", type=int, help="only the first N cached queries (by cache key)")
    ap.add_argument("--unit-guard", action="store_true", help="run with UNIT_GUARD=1 (default: forced off)")
    ap.add_argument("--dob-age", action="store_true", help="run with DOB_AGE=1 (default: forced off)")
    ap.add_argument("--fact-pairing", action="store_true", help="run with FACT_PAIRING=1 (default: forced off)")
    ap.add_argument("--allow", action="append", metavar="PATH",
                    help="an exact JSON path that may differ, e.g. profile_confidence[0].source (repeatable)")
    ap.add_argument("--allow-file", action="append", type=Path, metavar="FILE",
                    help="a file of exact JSON paths that may differ, one per line (# comments allowed)")
    args = ap.parse_args()
    allowed = allowed_paths(args)

    responses, refused, broken = run(args)
    report_broken(responses, broken)
    state = {"saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **code_state(),
             "unit_guard": args.unit_guard, "dob_age": args.dob_age, "fact_pairing": args.fact_pairing,
             "refused": sorted(refused)}

    if args.save:
        args.baseline.parent.mkdir(parents=True, exist_ok=True)
        args.baseline.write_text(json.dumps({**state, "responses": responses}, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
        print(f"saved {len(responses)} responses to {args.baseline}")
        return

    if not args.baseline.exists():
        sys.exit(f"error: no baseline at {args.baseline}; run with --save first")
    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    print(f"baseline: {baseline['saved_at']}, commit {str(baseline['commit'])[:8]}, "
          f"uncommitted backend/scripts changes: {baseline['backend_or_scripts_uncommitted']}, "
          f"UNIT_GUARD {'on' if baseline['unit_guard'] else 'off'}")
    if baseline["unit_guard"] != args.unit_guard:
        print("note: the baseline was saved with UNIT_GUARD "
              f"{'on' if baseline['unit_guard'] else 'off'}; differences are expected")
    if baseline.get("dob_age", False) != args.dob_age:      # baselines before #21 ran with it off
        print("note: the baseline was saved with DOB_AGE "
              f"{'on' if baseline.get('dob_age') else 'off'}; differences are expected")
    if baseline.get("fact_pairing", False) != args.fact_pairing:    # baselines before #26 ran with it off
        print("note: the baseline was saved with FACT_PAIRING "
              f"{'on' if baseline.get('fact_pairing') else 'off'}; differences are expected")

    old = baseline["responses"]
    only_old = sorted(old[k]["label"] for k in set(old) - set(responses))
    only_new = sorted(responses[k]["label"] for k in set(responses) - set(old))
    identical, allowed_seen, unexpected = 0, [], []
    for key in sorted(set(old) & set(responses), key=lambda k: old[k]["label"]):
        diffs = diff_paths(old[key]["response"], responses[key]["response"])
        identical += not diffs
        label = old[key]["label"]
        allowed_seen += [(label, path, kind) for path, kind in diffs if path in allowed]
        unexpected += [(label, path, kind) for path, kind in diffs if path not in allowed]

    compared = len(set(old) & set(responses))
    with_allowed = len({d[0] for d in allowed_seen})
    with_unexpected = len({d[0] for d in unexpected})
    print(f"\ncompared {compared}: identical {identical}; with allowed differences {with_allowed}; "
          f"with unexpected differences {with_unexpected}")
    print(f"allowed paths given: {len(allowed)}; seen: {len({d[1] for d in allowed_seen})}")
    if only_old or only_new:
        print(f"in the baseline but not answered now: {only_old}\nanswered now but not in the baseline: {only_new}")
    print(f"\nevery allowed difference seen ({len(allowed_seen)}):")
    for label, path, kind in allowed_seen:
        print(f"  {label:26s} {kind:8s} {path}")
    print(f"\nevery unexpected difference ({len(unexpected)}):")
    for label, path, kind in unexpected:
        print(f"  {label:26s} {kind:8s} {path}")
    sys.exit(0 if not (unexpected or only_old or only_new or broken) else 1)


if __name__ == "__main__":
    main()
