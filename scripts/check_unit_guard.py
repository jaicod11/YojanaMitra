"""How many fields would the unit guard drop? Run it over every cached understanding.

    python scripts/check_unit_guard.py

Read-only. It applies backend/app/unit_guard.py to every understand() result
in data/cache/understand.jsonl, for every prompt version, and reports the
fields it would drop. Entries are named by their gold id when their text is a
gold description, and otherwise by their cache key. The person's text and the
dropped values are never printed. No LLM call, no model, nothing written.
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE_PATH = ROOT / "data" / "cache" / "understand.jsonl"
GOLD_PATH = ROOT / "data" / "gold" / "gold_set.jsonl"


def main():
    sys.path.insert(0, str(ROOT / "backend"))
    from app import unit_guard
    from app.understand import PROMPT_VERSION

    gold = {}
    for line in GOLD_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            gold[row["description"].strip()] = f"{row['id']} ({row['split']})"

    entries = [json.loads(line) for line in CACHE_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    understood = [e for e in entries if isinstance(e.get("result"), dict) and "profile" in e["result"]]
    print(f"cache entries: {len(entries)}; understand() results: {len(understood)} "
          f"(the rest are phrase_question entries)")

    carried, drops = Counter(), []
    for e in understood:
        profile = e["result"].get("profile") or {}
        for field in unit_guard.GUARDED_FIELDS:
            if profile.get(field) is not None:
                carried[(e["prompt_version"], field)] += 1
        _, dropped = unit_guard.apply(e["result"])
        label = gold.get(e["text"].strip(), f"cache:{e['key'][:12]}")
        drops += [(e["prompt_version"], label, d["field"], d["reason"]) for d in dropped]

    versions = sorted({e["prompt_version"] for e in understood}, key=lambda v: (v != PROMPT_VERSION, v))
    print(f"\n{'prompt version':22s} {'results':>7s}  {'income filled':>13s} {'land filled':>11s}  {'dropped':>7s}")
    for v in versions:
        n = sum(e["prompt_version"] == v for e in understood)
        print(f"{v:22s} {n:7d}  {carried[(v, 'annual_income_inr')]:13d} {carried[(v, 'land_acres')]:11d}  "
              f"{sum(d[0] == v for d in drops):7d}" + ("   <- what /match uses" if v == PROMPT_VERSION else ""))

    print(f"\ndrops by reason: {dict(Counter(d[3] for d in drops))}")
    print(f"\nevery drop ({len(drops)}):")
    for version, label, field, reason in sorted(drops, key=lambda d: (d[0] != PROMPT_VERSION, d)):
        print(f"  {version:20s} {label:28s} {field:18s} {reason}")


if __name__ == "__main__":
    main()
