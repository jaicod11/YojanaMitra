"""Build the data archive for a deployed server: data/interim, data/index and
the demo cache in one tarball, with its SHA-256 file. Uploads nothing.

    python scripts/make_data_archive.py                    # works out the demo cache first (a few minutes)
    python scripts/make_data_archive.py --demo-keys FILE   # with keys from demo_cache.py --keys-out
    python scripts/make_data_archive.py --no-demo-cache    # an empty cache

Writes, by default to ~/yojanamitra-archives/ (outside the repo, so it is
never committed):

    yojanamitra-data-<YYYYMMDD>-<first 12 of its sha256>.tar.gz
    yojanamitra-data-<...>.tar.gz.sha256     ("<sha256>  <file name>")

and prints the commands to copy it to the server and check it there.

What goes in (layout: scripts/data_archive.py):
- data/interim and data/index as they are, without .DS_Store or ._* files;
- the demo cache (scripts/demo_cache.py): gold-set texts only, written
  fresh from data/cache by the filter. The raw data/cache never goes in, and
  the archive is checked before it is kept: every understanding in it is a
  gold row's or a follow-up question's, every explanation one the gold
  queries compute.

data/processed/chunks.jsonl is not in it: the server rebuilds it from
data/interim and checks it against data/index/manifest.json, as
restore_data_backup.py does.

The tarball is the same, byte for byte, for the same data: entries are
sorted, with fixed times, owners and modes, and gzip's own time is zero.
"""
import argparse
import gzip
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import data_archive  # noqa: E402
import demo_cache  # noqa: E402
from data_archive import CACHE_FOLDER, FOLDERS, skipped  # noqa: E402

DATA_DIR = ROOT / "data"
DEFAULT_OUT = Path.home() / "yojanamitra-archives"


def files_under(folder):
    """Every file under folder, sorted, without macOS metadata."""
    return sorted(p for p in folder.rglob("*")
                  if p.is_file() and not any(skipped(part) for part in p.relative_to(folder).parts))


def _info(name, size=0, is_dir=False):
    info = tarfile.TarInfo(name)
    info.size = size
    info.mtime = 0
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    info.type = tarfile.DIRTYPE if is_dir else tarfile.REGTYPE
    info.mode = 0o755 if is_dir else 0o644
    return info


def build_tarball(out_path, data_dir, cache_dir):
    """A deterministic .tar.gz of data_dir's FOLDERS and cache_dir (as cache/)."""
    sources = [(folder, data_dir / folder) for folder in FOLDERS] + [(CACHE_FOLDER, cache_dir)]
    for _name, folder in sources:
        if not folder.is_dir():
            raise SystemExit(f"error: {folder} not found")
    with open(out_path, "wb") as raw, \
            gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=9) as gz, \
            tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, folder in sources:
            files = files_under(folder)
            dirs = {Path(".")}
            for path in files:
                rel = path.relative_to(folder).parent
                while rel not in dirs:
                    dirs.add(rel)
                    rel = rel.parent
            for d in sorted(dirs, key=lambda d: d.parts):        # each folder before what is in it
                tar.addfile(_info("/".join((name, *d.parts)), is_dir=True))
            for path in files:
                rel = path.relative_to(folder).as_posix()
                with open(path, "rb") as f:
                    tar.addfile(_info(f"{name}/{rel}", size=path.stat().st_size), f)


def check_archive(archive, pairs, generate_keys):
    """Every entry is allowed, and the cache in it is only the demo cache."""
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar.getmembers():
            data_archive.check_member(member)
        names = set(tar.getnames())
        for folder in FOLDERS:
            if folder not in names:
                raise SystemExit(f"error: the archive has no {folder}/")

        def entries(name):
            member = f"{CACHE_FOLDER}/{name}"
            if member not in names:
                return []
            text = tar.extractfile(member).read().decode("utf-8")
            return [json.loads(line) for line in text.splitlines() if line.strip()]

        for e in entries("understand.jsonl"):
            if not (demo_cache.is_phrase(e) or (e.get("prompt_version") == demo_cache.UNDERSTAND_VERSION
                                                and (e.get("text"), e.get("language")) in pairs)):
                raise SystemExit("error: the archive's understand cache has an entry that is not a gold text")
        for e in entries("generate.jsonl"):
            if e.get("key") not in generate_keys:
                raise SystemExit("error: the archive's generate cache has an entry the gold queries don't compute")


def demo_keys_from(args, tmp):
    if args.no_demo_cache:
        return set()
    path = args.demo_keys
    if path is None:
        path = tmp / "demo_keys_computed.json"
        print("working out the demo cache: every gold query through /match's handler, flags off and all on; "
              "no LLM call, no write to data/cache (a few minutes) ...", flush=True)
        subprocess.run([sys.executable, str(ROOT / "scripts" / "demo_cache.py"), "--keys-out", str(path)],
                       check=True)
    keys_file = json.loads(Path(path).read_text(encoding="utf-8"))
    args.smoke_ids = keys_file.get("report", {}).get("answered_in_both", [])
    return set(keys_file["generate"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT, help=f"where to write it (default {DEFAULT_OUT})")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--demo-keys", type=Path, help="the keys file demo_cache.py --keys-out wrote")
    group.add_argument("--no-demo-cache", action="store_true", help="ship an empty cache")
    ap.add_argument("--data-dir", type=Path, default=DATA_DIR, help=argparse.SUPPRESS)
    ap.add_argument("--gold", type=Path, default=demo_cache.GOLD_PATH, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    data_dir = args.data_dir.resolve()
    if args.out_dir.resolve().is_relative_to(ROOT):
        raise SystemExit("error: --out-dir must be outside the repo, so the archive is never committed")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    pairs = demo_cache.gold_pairs(args.gold)
    with tempfile.TemporaryDirectory(prefix="ym-archive-") as tmp:
        tmp = Path(tmp)
        generate_keys = demo_keys_from(args, tmp)
        cache_dir = tmp / "cache"
        if args.no_demo_cache:
            cache_dir.mkdir()
            (cache_dir / data_archive.DEMO_KEYS_NAME).write_text(
                json.dumps({"made_from": None, "understand": [], "generate": []}) + "\n", encoding="utf-8")
            counts = {"understand": 0, "phrase": 0, "generate": 0}
        else:
            counts = demo_cache.write_demo_cache(data_dir / "cache", cache_dir, pairs, generate_keys)
        partial = tmp / "data.tar.gz"
        build_tarball(partial, data_dir, cache_dir)
        check_archive(partial, pairs, generate_keys)
        digest = data_archive.sha256_file(partial)
        name = f"yojanamitra-data-{datetime.now(timezone.utc):%Y%m%d}-{digest[:12]}.tar.gz"
        archive = args.out_dir / name
        shutil.move(partial, archive)
    data_archive.write_sha256(archive)

    size_mb = archive.stat().st_size / 1e6
    print(f"\ndemo cache: {counts['understand']} gold understandings, {counts['phrase']} follow-up questions, "
          f"{counts['generate']} explanations")
    print(f"archive:    {archive} ({size_mb:.0f} MB)")
    print(f"sha256:     {digest}  (also in {archive.name}.sha256)")
    smoke_ids = getattr(args, "smoke_ids", [])
    if smoke_ids:
        print(f"gold rows the demo cache answers with no LLM call, flags off and on: {len(smoke_ids)}; "
              f"for the smoke test, e.g. {smoke_ids[0]}")
    print("\nCopy it to the server and check it there (DEPLOY.md, step 6):")
    print(f"  scp {archive} {archive}.sha256 ubuntu@<VM-IP>:~/yojanamitra/deploy/archive/")
    print(f"  ssh ubuntu@<VM-IP> 'cd ~/yojanamitra/deploy/archive && sha256sum -c {archive.name}.sha256'")
    print("Then set DATA_ARCHIVE in ~/yojanamitra/deploy/backend.env to its name:")
    print(f"  DATA_ARCHIVE={archive.name}")
    print("\nOnly on the Hugging Face PRO plan (DEPLOY.md, appendix), to a NEW private dataset:")
    print(f"  hf upload <your-user>/<new-private-dataset> {archive} {archive.name} --repo-type dataset")
    print(f"  hf upload <your-user>/<new-private-dataset> {archive}.sha256 {archive.name}.sha256 --repo-type dataset")


if __name__ == "__main__":
    main()
