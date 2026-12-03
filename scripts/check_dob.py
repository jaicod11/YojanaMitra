"""What app/dob.py (DOB_AGE) would fill in across the cached understandings.

    python scripts/check_dob.py                     # today in India
    python scripts/check_dob.py --today 2026-12-03  # a fixed date

Reads data/cache/understand.jsonl (read-only) and, for every cached
understanding, looks for dates in the text the person typed:
- how many entries have an empty age and a date, with a birth cue in the
  date's sentence and without one;
- how many have a date but already have an age (dob.py doesn't run then);
- for each entry with an empty age and a date: what dob.py would fill in from
  the description (the age and its confidence) or why it wouldn't (no cue, a
  relative named, a document or event word next to the date, no cue right
  next to the date, not a valid date of birth, dates that disagree).
- how many entries have a date with a birth cue in its sentence but not
  right next to it: the dates #23 stopped counting.

It makes no LLM call, loads no model and writes nothing. Entries are named by
their gold id, or by their cache key when they are not a gold row, never by
their text, and no date is printed. Only understand-v4.1 entries are what
/match reads today; the others are counted separately.
"""
import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache" / "understand.jsonl"
sys.path.insert(0, str(ROOT / "backend"))

from app import dob  # noqa: E402  stdlib only: no model, no provider
from check_match_unchanged import gold_labels, label_for  # noqa: E402

CURRENT = "understand-v4.1"


def outcome(text, today):
    """What dob.py does with a description: ("filled", Reading) or ("skipped", why)."""
    cued = [c for c in dob.candidates(text, today) if c["cue"]]
    if not cued:
        return "skipped", "no birth cue in the date's sentence"
    own = [c for c in cued if not c["relative"]]
    if not own:
        return "skipped", "a relative is named in that sentence"
    own = [c for c in own if not c["document"]]
    if not own:
        return "skipped", "a document or event word is next to the date (issued, registered, valid till, ...)"
    if not any(c["linked"] for c in own):
        return "skipped", ("no birth cue next to the date (other words, more than 3 linking words, or a comma or "
                           "full stop between)")
    if not any(dob.counts(c, cue_required=True) for c in own):
        return "skipped", "not a valid date of birth (not a real date, in the future, or an age outside 1-110)"
    reading = dob.from_description(text, today)
    return ("filled", reading) if reading else ("skipped", "the dates that count give different ages")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--today", type=date.fromisoformat, help="the date to count ages on (default: today in India)")
    args = ap.parse_args()
    today = args.today or dob.CLOCK()

    # One entry per cache key, the last line winning, as understand's cache
    # reads the file; phrase_question's entries have no profile and are left out.
    by_key = {}
    for line in CACHE.read_text(encoding="utf-8").splitlines():
        if line.strip():
            e = json.loads(line)
            by_key[e["key"]] = e
    entries = [e for e in by_key.values() if isinstance(e.get("result"), dict) and "profile" in e["result"]]
    labels = gold_labels()
    versions = Counter(e.get("prompt_version") for e in entries)
    print(f"{len(entries)} cached understandings: " + ", ".join(f"{v} {n}" for v, n in sorted(versions.items())))
    print(f"ages counted on {today.isoformat()} (India)\n")

    for scope, rows in (("understand-v4.1 (what /match reads)", [e for e in entries if e.get("prompt_version") == CURRENT]),
                        ("other prompt versions", [e for e in entries if e.get("prompt_version") != CURRENT])):
        empty = [e for e in rows if (e["result"].get("profile") or {}).get("age") is None]
        given = [e for e in rows if (e["result"].get("profile") or {}).get("age") is not None]
        dated = [e for e in empty if dob.candidates(e["text"], today)]
        cued = [e for e in dated if any(c["cue"] for c in dob.candidates(e["text"], today))]
        print(f"{scope}: {len(rows)} entries; age empty {len(empty)}, given {len(given)}")
        print(f"  age empty and a date in the text: {len(dated)} (with a birth cue {len(cued)}, "
              f"without {len(dated) - len(cued)})")
        print(f"  age given and a date in the text: {sum(1 for e in given if dob.candidates(e['text'], today))} "
              f"(dob.py doesn't run)")
        apart = sum(1 for e in rows if any(c["cue"] and not c["linked"] for c in dob.candidates(e["text"], today)))
        print(f"  a date with a birth cue in its sentence but not next to it (any age): {apart}")
        results = Counter()
        for e in sorted(dated, key=lambda e: label_for(e, labels)):
            kind, detail = outcome(e["text"], today)
            what = (f"would fill age {detail.age} ({detail.confidence} confidence)" if kind == "filled"
                    else f"not filled: {detail}")
            results["filled" if kind == "filled" else detail] += 1
            print(f"    {label_for(e, labels):26s} {e.get('language', '?'):3s} {what}")
        if results:
            print("  totals: " + "; ".join(f"{k} {n}" for k, n in results.most_common()))
        print()


if __name__ == "__main__":
    main()
