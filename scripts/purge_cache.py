"""Delete cache entries older than N days from a deployed server's cache.

    python scripts/purge_cache.py --cache-dir /app/data/cache                 # older than 7 days
    python scripts/purge_cache.py --cache-dir /app/data/cache --older-than-days 1
    python scripts/purge_cache.py --cache-dir /app/data/cache --dry-run       # count only

The caches (understand.jsonl and generate.jsonl) keep what people typed and
the reasons written for them, so that the same search never costs a second
LLM call. On a public server they are kept for at most N days (default 7):
container_entrypoint.py runs this at every start, and the server restarts
daily (DEPLOY.md), so an entry lives at most N days plus one.

Kept whatever their age:
- the demo cache: the keys in the folder's demo_keys.json, which hold only
  gold-set texts the project wrote (demo_cache.py);
- follow-up questions (prompt_version "phrase-...", text "field:..."): the
  wording of a question about a field, with nothing anyone typed.

Removed: every other entry whose meta.created is more than N days old, has
no meta.created, or can't be read. --older-than-days 0 removes them all.

Safety: it refuses a folder with no demo_keys.json, which only a deployed
cache has. That keeps it off the development cache in data/cache, whose
entries the frozen evaluation reads (an LLM call to get each back), unless
--no-demo-keys says the folder is meant. It never prints a text or a reason,
only counts. Each file is rewritten in full and renamed into place, so a
crash leaves the old or the new file, never half of one. Run it while the
API is stopped: the API keeps the cache in memory from its start and
appends to the files (container_entrypoint.py runs it before uvicorn).
"""
import argparse
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from data_archive import CACHE_FILES, read_demo_keys  # noqa: E402

DEFAULT_DAYS = 7


def is_phrase(entry):
    return (str(entry.get("prompt_version", "")).startswith("phrase-")
            and str(entry.get("text", "")).startswith("field:"))


def created_at(entry):
    meta = entry.get("meta")
    raw = meta.get("created") if isinstance(meta, dict) else None
    if not isinstance(raw, str):
        return None
    try:
        when = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def keep(entry, cutoff, demo_keys):
    if entry.get("key") in demo_keys or is_phrase(entry):
        return True
    when = created_at(entry)
    return when is not None and when >= cutoff


def purge_file(path, cutoff, demo_keys, dry_run=False):
    """(kept, removed) for one cache file, rewritten without the removed lines."""
    if not path.is_file():
        return 0, 0
    kept_lines, removed = [], 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                removed += 1
                continue
            if isinstance(entry, dict) and keep(entry, cutoff, demo_keys):
                kept_lines.append(line if line.endswith("\n") else line + "\n")
            else:
                removed += 1
    if removed and not dry_run:
        mode = path.stat().st_mode & 0o777
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                out.writelines(kept_lines)
                out.flush()
                os.fsync(out.fileno())
            os.chmod(tmp, mode)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
    return len(kept_lines), removed


def purge(cache_dir, older_than_days=DEFAULT_DAYS, *, now=None, dry_run=False, require_demo_keys=True):
    """{file name: (kept, removed)}. Raises SystemExit on a folder with no
    demo_keys.json unless require_demo_keys is False."""
    cache_dir = Path(cache_dir)
    demo_keys = read_demo_keys(cache_dir)
    if demo_keys is None:
        if require_demo_keys:
            raise SystemExit(f"error: {cache_dir} has no demo_keys.json, so it is not a deployed cache; "
                             "refusing (use --no-demo-keys if this folder is really meant)")
        demo_keys = set()
    if older_than_days < 0:
        raise SystemExit("error: --older-than-days must be 0 or more")
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=older_than_days)
    return {name: purge_file(cache_dir / name, cutoff, demo_keys, dry_run) for name in CACHE_FILES}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache-dir", type=Path, required=True,
                    help="the deployed cache folder (in the container: /app/data/cache)")
    ap.add_argument("--older-than-days", type=int, default=DEFAULT_DAYS,
                    help=f"remove entries older than this many days (default {DEFAULT_DAYS}; 0 removes all)")
    ap.add_argument("--dry-run", action="store_true", help="count what would go; change nothing")
    ap.add_argument("--no-demo-keys", action="store_true",
                    help="allow a folder with no demo_keys.json (nothing is kept as demo)")
    args = ap.parse_args(argv)
    result = purge(args.cache_dir, args.older_than_days, dry_run=args.dry_run,
                   require_demo_keys=not args.no_demo_keys)
    verb = "would remove" if args.dry_run else "removed"
    for name, (kept, removed) in result.items():
        print(f"purge_cache: {name}: kept {kept}, {verb} {removed} (older than {args.older_than_days} days)")


if __name__ == "__main__":
    main()
