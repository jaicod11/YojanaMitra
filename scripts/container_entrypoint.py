"""The backend container's start: check the data, purge the cache, then run
the API with one uvicorn worker.

    python scripts/container_entrypoint.py        # the image's ENTRYPOINT

1. Data. The data archive (make_data_archive.py) is mounted read-only at
   ARCHIVE_DIR (/archive). DATA_ARCHIVE names it; when unset, the folder's
   only *.tar.gz is used. If data/ doesn't hold that archive yet (a new
   container, or DATA_ARCHIVE names another one), the archive is checked
   against its .sha256 file and every entry is checked before anything is
   unpacked (scripts/data_archive.py). data/interim and data/index are
   replaced; the demo cache's entries are added to data/cache, which is a
   volume and keeps what the server cached before; demo_keys.json is
   replaced.
2. chunks.jsonl. data/processed/chunks.jsonl is rebuilt from data/interim
   with build_chunks.py whenever it is missing or doesn't match
   chunks_sha256 in data/index/manifest.json, and checked against it.
3. Purge. Cache entries older than CACHE_MAX_AGE_DAYS (default 7) go
   (purge_cache.py); the demo cache stays. The server restarts daily
   (DEPLOY.md), so this runs every day.
4. uvicorn app.main:app with ONE worker: the single-flight lock, the limits'
   counters and the caches are per process, and two processes appending to
   the same cache files are not safe. --no-proxy-headers: the API reads
   X-Forwarded-For itself, from the proxy in TRUSTED_PROXY_IPS only.

On any mismatch (archive missing, SHA-256 different, an entry outside
interim/, index/ and the demo cache, chunks not matching the manifest) it
prints one line, "entrypoint: refusing to start: <reason>", and exits 1.
It prints file names, counts and hash prefixes; never a key, a token or
anything from the cache.
"""
import contextlib
import io
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import data_archive  # noqa: E402
import purge_cache  # noqa: E402
from data_archive import CACHE_FILES, DEMO_KEYS_NAME, FOLDERS, ArchiveError  # noqa: E402

DATA_DIR = ROOT / "data"
MARKER = ".data_archive.sha256"


class StartupError(Exception):
    """A reason to refuse to start; the message is safe to log."""


def log(message):
    print(f"entrypoint: {message}", file=sys.stderr, flush=True)


def find_archive(archive_dir, name=None):
    archive_dir = Path(archive_dir)
    if name:
        if "/" in name or name in (".", ".."):
            raise StartupError("DATA_ARCHIVE must be a file name in the archive folder")
        return archive_dir / name
    found = sorted(archive_dir.glob("*.tar.gz")) if archive_dir.is_dir() else []
    if len(found) != 1:
        raise StartupError(f"{len(found)} data archives (*.tar.gz) in {archive_dir}; "
                           "set DATA_ARCHIVE to the one to use")
    return found[0]


def unpacked_digest(data_dir):
    marker = Path(data_dir) / MARKER
    return marker.read_text(encoding="utf-8").strip() if marker.is_file() else None


def merge_demo_cache(src, dest):
    """Adds src's cache entries whose key dest doesn't have; replaces
    demo_keys.json. Returns how many entries were added."""
    dest.mkdir(parents=True, exist_ok=True)
    added = 0
    for name in CACHE_FILES:
        source = src / name
        if not source.is_file():
            continue
        target = dest / name
        have = set()
        if target.is_file():
            for line in target.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    with contextlib.suppress(json.JSONDecodeError):
                        have.add(json.loads(line).get("key"))
        new = [line for line in source.read_text(encoding="utf-8").splitlines()
               if line.strip() and json.loads(line).get("key") not in have]
        if new:
            with open(target, "a", encoding="utf-8") as f:
                f.write("".join(line + "\n" for line in new))
            added += len(new)
    keys = src / DEMO_KEYS_NAME
    if keys.is_file():
        shutil.copyfile(keys, dest / DEMO_KEYS_NAME)
    else:
        (dest / DEMO_KEYS_NAME).write_text('{"understand": [], "generate": []}\n', encoding="utf-8")
    return added


def prepare_data(data_dir, archive):
    """Unpacks archive into data_dir unless it is already there. True when it
    unpacked. Raises ArchiveError on any mismatch."""
    data_dir = Path(data_dir)
    expected = data_archive.expected_sha256(archive) if archive.is_file() else None
    if expected and unpacked_digest(data_dir) == expected and all((data_dir / f).is_dir() for f in FOLDERS):
        log(f"data: {archive.name} already unpacked (sha256 {expected[:12]}…)")
        return False
    digest = data_archive.verify(archive)
    staging = data_dir / ".unpacking"
    shutil.rmtree(staging, ignore_errors=True)
    data_archive.extract(archive, staging)
    for folder in FOLDERS:
        target = data_dir / folder
        shutil.rmtree(target, ignore_errors=True)
        (staging / folder).rename(target)
    added = merge_demo_cache(staging / "cache", data_dir / "cache")
    shutil.rmtree(staging, ignore_errors=True)
    (data_dir / MARKER).write_text(digest + "\n", encoding="utf-8")
    log(f"data: unpacked {archive.name} (sha256 {digest[:12]}…); {added} demo cache entries added")
    return True


def rebuild_chunks(data_dir):
    """data/processed/chunks.jsonl from data/interim, with build_chunks.py's own code."""
    import build_chunks
    build_chunks.ROOT = data_dir.parent
    build_chunks.SCHEMES_DIR = data_dir / "interim" / "schemes"
    build_chunks.PREDICTIONS_PATH = data_dir / "interim" / "labels" / "predictions.json"
    build_chunks.OUT_PATH = data_dir / "processed" / "chunks.jsonl"
    build_chunks.OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.redirect_stdout(io.StringIO()):
        build_chunks.main()


def ensure_chunks(data_dir, rebuild=None):
    """Rebuilds chunks.jsonl when it is missing or stale (rebuild_chunks,
    unless `rebuild` is given), then checks it against the index manifest.
    Raises StartupError on a mismatch."""
    rebuild = rebuild or rebuild_chunks
    data_dir = Path(data_dir)
    manifest = data_dir / "index" / "manifest.json"
    if not manifest.is_file():
        raise StartupError(f"{manifest.relative_to(data_dir.parent)} not found")
    expected = json.loads(manifest.read_text(encoding="utf-8")).get("chunks_sha256")
    chunks = data_dir / "processed" / "chunks.jsonl"
    if chunks.is_file() and data_archive.sha256_file(chunks) == expected:
        log("chunks.jsonl matches the index manifest")
        return False
    rebuild(data_dir)
    if not chunks.is_file() or data_archive.sha256_file(chunks) != expected:
        raise StartupError("chunks.jsonl rebuilt from data/interim does not match chunks_sha256 in "
                           "data/index/manifest.json; the archive's interim/ and index/ don't belong together")
    log("chunks.jsonl rebuilt; it matches the index manifest")
    return True


def uvicorn_command(environ):
    port = (environ.get("PORT") or "8000").strip()
    if not port.isdigit():
        raise StartupError("PORT must be a number")
    return ["uvicorn", "app.main:app", "--app-dir", str(ROOT / "backend"), "--host", "0.0.0.0", "--port", port,
            "--workers", "1", "--no-proxy-headers", "--no-server-header"]


def start(environ=None, data_dir=None):
    """Steps 1 to 3; the uvicorn command for step 4. Raises ArchiveError or
    StartupError to refuse."""
    environ = os.environ if environ is None else environ
    data_dir = Path(data_dir or DATA_DIR)
    archive = find_archive(environ.get("ARCHIVE_DIR") or "/archive", (environ.get("DATA_ARCHIVE") or "").strip())
    prepare_data(data_dir, archive)
    ensure_chunks(data_dir)
    days = purge_cache.DEFAULT_DAYS
    raw = (environ.get("CACHE_MAX_AGE_DAYS") or "").strip()
    if raw:
        if not raw.isdigit():
            raise StartupError("CACHE_MAX_AGE_DAYS must be a whole number of days")
        days = int(raw)
    for name, (kept, removed) in purge_cache.purge(data_dir / "cache", days).items():
        log(f"cache: {name}: kept {kept}, removed {removed} older than {days} days")
    return uvicorn_command(environ)


def main():
    try:
        command = start()
    except (ArchiveError, StartupError) as e:
        log(f"refusing to start: {e}")
        sys.exit(1)
    log("starting the API: one uvicorn worker")
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()
