"""The data archive: one tarball of what the API needs from data/, and its
SHA-256 file. Shared by make_data_archive.py (builds it),
restore_data_backup.py --archive and container_entrypoint.py (unpack it).

Inside the tarball, paths are relative to data/:

    interim/...            data/interim, as it is
    index/...              data/index, as it is
    cache/understand.jsonl the demo cache (demo_cache.py): gold-set texts only
    cache/generate.jsonl
    cache/demo_keys.json   the keys purge_cache.py must keep

Nothing else is accepted when unpacking: no other top-level folder, no other
file under cache/, no link, device or absolute path, no "..". The raw
data/cache never goes in: make_data_archive.py writes cache/ from the demo
filter only.

The .sha256 file is in `shasum -a 256` format ("<hex>  <file name>"), so
`shasum -a 256 -c <file>.sha256` checks it too.
"""
import hashlib
import json
import re
import tarfile
from pathlib import Path

FOLDERS = ("interim", "index")
CACHE_FOLDER = "cache"
CACHE_FILES = ("understand.jsonl", "generate.jsonl")
DEMO_KEYS_NAME = "demo_keys.json"
ALLOWED_CACHE = frozenset((*CACHE_FILES, DEMO_KEYS_NAME))
_HEX64 = re.compile(r"[0-9a-f]{64}")


class ArchiveError(Exception):
    """The archive is missing, doesn't match its SHA-256, or holds something
    it must not. The message names files and hashes only."""


def skipped(name):
    """macOS metadata, never archived."""
    return name == ".DS_Store" or name.startswith("._")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha256_path(archive):
    return archive.with_name(archive.name + ".sha256")


def write_sha256(archive):
    digest = sha256_file(archive)
    sha256_path(archive).write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    return digest


def expected_sha256(archive):
    """The hash its .sha256 file gives for it."""
    sha_file = sha256_path(archive)
    if not sha_file.is_file():
        raise ArchiveError(f"{sha_file.name} is missing; copy it next to {archive.name}")
    parts = sha_file.read_text(encoding="utf-8").split()
    if len(parts) != 2 or not _HEX64.fullmatch(parts[0]):
        raise ArchiveError(f"{sha_file.name} is not '<sha256>  <file name>'")
    if parts[1].lstrip("*") != archive.name:
        raise ArchiveError(f"{sha_file.name} is for {parts[1]}, not {archive.name}")
    return parts[0]


def verify(archive):
    """The archive's SHA-256, after checking it against its .sha256 file."""
    if not archive.is_file():
        raise ArchiveError(f"{archive} not found")
    expected = expected_sha256(archive)
    actual = sha256_file(archive)
    if actual != expected:
        raise ArchiveError(f"{archive.name} does not match its .sha256 file "
                           f"(expected {expected[:12]}…, got {actual[:12]}…); copy it again")
    return actual


def check_member(member):
    """Raises ArchiveError for anything but a plain file or folder under
    interim/, index/, or one of the demo cache files."""
    name = member.name
    parts = Path(name).parts
    if name.startswith("/") or not parts or ".." in parts:
        raise ArchiveError(f"refusing archive entry {name!r}: not a plain relative path")
    if not (member.isfile() or member.isdir()):
        raise ArchiveError(f"refusing archive entry {name!r}: not a file or folder")
    top = parts[0]
    if top in FOLDERS:
        return
    if top == CACHE_FOLDER and (len(parts) == 1 or (len(parts) == 2 and parts[1] in ALLOWED_CACHE)):
        return
    raise ArchiveError(f"refusing archive entry {name!r}: only interim/, index/ and the demo cache belong here")


def extract(archive, dest):
    """Unpacks a checked archive into dest (an empty or new folder). Every
    entry is checked before anything is written."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        for member in members:
            check_member(member)
        found = {Path(m.name).parts[0] for m in members}
        missing = [f for f in FOLDERS if f not in found]
        if missing:
            raise ArchiveError(f"{archive.name} has no {', '.join(missing)} folder")
        tar.extractall(dest, members=members, filter="data")


def read_demo_keys(cache_dir):
    """The demo keys a cache folder keeps, as a set; None if the folder has no
    demo_keys.json."""
    path = Path(cache_dir) / DEMO_KEYS_NAME
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return set(data.get("understand", [])) | set(data.get("generate", []))
