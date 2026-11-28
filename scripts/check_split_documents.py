"""What does a split_documents change do to the real documents lists?

    python scripts/check_split_documents.py                  # old = bb0e4c4, new = the working tree
    python scripts/check_split_documents.py --old-rev HEAD --sample 15 --seed 1

Read-only. It loads backend/app/main.py as it was at --old-rev (through
`git show`) and as it is now, runs both versions of split_documents() on
documents_text of every record in data/interim/schemes, and reports:
- how many documents lists change;
- a seeded random sample of before/after pairs;
- EVERY record whose item count drops, the likeliest sign of a regression.

The default --old-rev, bb0e4c4, is the last commit before the 2026-11-28 fix
that keeps numbers belonging to a document name ("class 12", "Form 14").
No LLM call, no model, nothing written.
"""
import argparse
import importlib.util
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMES_DIR = ROOT / "data" / "interim" / "schemes"
MAIN = ROOT / "backend" / "app" / "main.py"


def load_main(source, name):
    """main.py from source text, as a module. It builds the FastAPI app but
    loads no model; the .env load is disabled."""
    spec = importlib.util.spec_from_loader(name, loader=None, origin=str(MAIN))
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(MAIN)
    exec(compile(source, str(MAIN), "exec"), module.__dict__)
    return module


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--old-rev", default="bb0e4c4", help="the commit to compare against (default: bb0e4c4)")
    ap.add_argument("--sample", type=int, default=15, help="random before/after pairs to show")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    sys.path.insert(0, str(ROOT / "backend"))
    import dotenv
    dotenv.load_dotenv = lambda *a, **k: False

    old_source = subprocess.run(["git", "show", f"{args.old_rev}:backend/app/main.py"], cwd=ROOT,
                                capture_output=True, text=True, check=True).stdout
    old = load_main(old_source, "main_before").split_documents
    new = load_main(MAIN.read_text(encoding="utf-8"), "main_now").split_documents

    records = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(SCHEMES_DIR.glob("*.json"))]
    with_text = [r for r in records if (r.get("documents_text") or "").strip()]
    changed, drops, gains = [], [], 0
    for r in with_text:
        before, after = old(r["documents_text"]), new(r["documents_text"])
        if before != after:
            changed.append((r["slug"], before, after))
            if len(after) < len(before):
                drops.append((r["slug"], before, after))
            gains += len(after) > len(before)

    print(f"records: {len(records)}; with documents_text: {len(with_text)}")
    print(f"documents lists that change: {len(changed)}")
    print(f"  item count drops: {len(drops)}; rises: {gains}; same count, text changed: "
          f"{len(changed) - len(drops) - gains}")

    sample = random.Random(args.seed).sample(changed, min(args.sample, len(changed)))
    print(f"\n{len(sample)} random changes (seed {args.seed}), only the items that differ:")
    for slug, before, after in sorted(sample):
        print(f"\n  {slug}")
        print(f"    before: {[x for x in before if x not in after]}")
        print(f"    after:  {[x for x in after if x not in before]}")

    print(f"\nevery item-count drop ({len(drops)}):")
    for slug, before, after in drops:
        print(f"\n  {slug}: {len(before)} -> {len(after)} items")
        print(f"    before: {before}")
        print(f"    after:  {after}")


if __name__ == "__main__":
    main()
