"""The deployment scripts, on temporary folders only: the data archive
(data_archive.py, make_data_archive.py, restore_data_backup.py --archive),
the demo cache filter (demo_cache.py), purge_cache.py and the container's
start (container_entrypoint.py). Nothing here reads data/, loads bge-m3 or
calls an LLM: demo_cache's recomputation is tested through
collect_generate_keys with a stand-in pipeline."""
import io
import json
import os
import stat
import tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import container_entrypoint
import data_archive
import demo_cache
import make_data_archive
import purge_cache
import restore_data_backup

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
GOLD_TEXT = "I am a 45-year-old farmer in Telangana with 2 acres."
PERSONAL = "My own private test description, never to be shipped."


@pytest.fixture
def ws(tmp_path):
    """This test's own folder: conftest's corpus fixture already uses tmp_path/data."""
    path = tmp_path / "ws"
    path.mkdir()
    return path


def ago(days):
    return (NOW - timedelta(days=days)).isoformat(timespec="seconds")


def understand_entry(key, text, language="en", version="understand-v4.1", created=None):
    meta = {"provider": "fake"} if created is None else {"provider": "fake", "created": created}
    return {"key": key, "text": text, "language": language, "prompt_version": version,
            "result": {"profile": {}}, "meta": meta}


def generate_entry(key, created=None, reason="Your land meets this scheme's rules."):
    meta = {"version": "generate-v1"} if created is None else {"version": "generate-v1", "created": created}
    return {"key": key, "version": "generate-v1", "language": "en", "result": {"s": {"reason": reason}}, "meta": meta}


def write_jsonl(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries), encoding="utf-8")


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# ---------------------------------------------------------------------------
# purge_cache.py
# ---------------------------------------------------------------------------

@pytest.fixture
def deployed_cache(ws):
    cache = ws / "cache"
    write_jsonl(cache / "understand.jsonl", [
        understand_entry("old-personal", PERSONAL, created=ago(10)),
        understand_entry("recent", "typed two days ago", created=ago(2)),
        understand_entry("demo-old", GOLD_TEXT, created=ago(90)),
        understand_entry("phrase", "field:age", version="phrase-understand-v4.1"),        # no created
        understand_entry("no-date", "typed, no date"),
    ])
    (cache / "understand.jsonl").open("a", encoding="utf-8").write("{not json\n")
    write_jsonl(cache / "generate.jsonl", [
        generate_entry("gen-old", created=ago(8)), generate_entry("gen-new", created=ago(1)),
        generate_entry("gen-demo", created=ago(60)),
    ])
    (cache / "demo_keys.json").write_text(json.dumps({"understand": ["demo-old"], "generate": ["gen-demo"]}))
    return cache


def keys(path):
    return [e["key"] for e in read_jsonl(path)]


def test_purge_removes_old_entries_and_keeps_demo_and_questions(deployed_cache):
    result = purge_cache.purge(deployed_cache, 7, now=NOW)
    assert result == {"understand.jsonl": (3, 3), "generate.jsonl": (2, 1)}
    assert keys(deployed_cache / "understand.jsonl") == ["recent", "demo-old", "phrase"]
    assert keys(deployed_cache / "generate.jsonl") == ["gen-new", "gen-demo"]
    assert PERSONAL not in (deployed_cache / "understand.jsonl").read_text(encoding="utf-8")


def test_purge_zero_days_keeps_only_demo_and_questions(deployed_cache):
    purge_cache.purge(deployed_cache, 0, now=NOW)
    assert keys(deployed_cache / "understand.jsonl") == ["demo-old", "phrase"]
    assert keys(deployed_cache / "generate.jsonl") == ["gen-demo"]


def test_purge_dry_run_changes_nothing(deployed_cache):
    before = (deployed_cache / "understand.jsonl").read_bytes()
    assert purge_cache.purge(deployed_cache, 7, now=NOW, dry_run=True)["understand.jsonl"] == (3, 3)
    assert (deployed_cache / "understand.jsonl").read_bytes() == before


def test_purge_rewrites_in_place_keeping_the_mode(deployed_cache):
    os.chmod(deployed_cache / "generate.jsonl", 0o640)
    purge_cache.purge(deployed_cache, 7, now=NOW)
    assert stat.S_IMODE((deployed_cache / "generate.jsonl").stat().st_mode) == 0o640
    assert sorted(p.name for p in deployed_cache.iterdir()) == ["demo_keys.json", "generate.jsonl",
                                                                "understand.jsonl"]   # no temp file left


def test_purge_refuses_a_cache_with_no_demo_keys(deployed_cache):
    # The development cache in data/cache has none; the evaluation needs its entries.
    (deployed_cache / "demo_keys.json").unlink()
    before = (deployed_cache / "understand.jsonl").read_bytes()
    with pytest.raises(SystemExit, match="not a deployed cache"):
        purge_cache.purge(deployed_cache, 7, now=NOW)
    assert (deployed_cache / "understand.jsonl").read_bytes() == before
    purge_cache.purge(deployed_cache, 7, now=NOW, require_demo_keys=False)
    assert "demo-old" not in keys(deployed_cache / "understand.jsonl")


def test_purge_command_line_prints_counts_only(deployed_cache, capsys):
    purge_cache.main(["--cache-dir", str(deployed_cache), "--older-than-days", "7"])
    out = capsys.readouterr().out
    assert "understand.jsonl: kept" in out and PERSONAL not in out and "typed" not in out
    with pytest.raises(SystemExit):
        purge_cache.main(["--older-than-days", "7"])                      # --cache-dir is required


def test_purge_of_a_missing_file_is_nothing(ws):
    (ws / "demo_keys.json").write_text('{"understand": [], "generate": []}')
    assert purge_cache.purge(ws, 7, now=NOW) == {"understand.jsonl": (0, 0), "generate.jsonl": (0, 0)}


# ---------------------------------------------------------------------------
# demo_cache.py: only gold texts survive
# ---------------------------------------------------------------------------

def write_gold(path, rows):
    write_jsonl(path, [{"id": f"gold_{i:03d}", "description": d, "language": lang} for i, (d, lang) in
                       enumerate(rows, 1)])


def test_gold_pairs_reads_descriptions_stripped(ws):
    write_gold(ws / "gold.jsonl", [(f"  {GOLD_TEXT}\n", "en"), ("मैं किसान हूँ।", "hi")])
    assert demo_cache.gold_pairs(ws / "gold.jsonl") == {(GOLD_TEXT, "en"), ("मैं किसान हूँ।", "hi")}
    assert demo_cache.gold_ids(ws / "gold.jsonl") == {(GOLD_TEXT, "en"): "gold_001", ("मैं किसान हूँ।", "hi"): "gold_002"}


def test_the_filter_keeps_only_gold_texts_questions_and_gold_explanations():
    pairs = {(GOLD_TEXT, "en")}
    understand_entries = [
        understand_entry("gold", GOLD_TEXT),
        understand_entry("gold-other-language", GOLD_TEXT, language="hi"),
        understand_entry("gold-with-answer", f"{GOLD_TEXT} I earn 1 lakh."),       # the answer was typed
        understand_entry("gold-old-prompt", GOLD_TEXT, version="understand-v4"),
        understand_entry("personal", PERSONAL),
        understand_entry("question", "field:age", version="phrase-understand-v4.1"),
        understand_entry("old-question", "field:age", version="phrase-understand-v4"),
        understand_entry("not-a-question", PERSONAL, version="phrase-understand-v4.1"),
    ]
    generate_entries = [generate_entry("g-gold"), generate_entry("g-personal")]
    u, g = demo_cache.select(understand_entries, generate_entries, pairs, {"g-gold"})
    assert [e["key"] for e in u] == ["gold", "question"]
    assert [e["key"] for e in g] == ["g-gold"]


def test_write_demo_cache_reads_as_the_app_does_and_lists_the_keys(ws):
    src = ws / "raw"
    write_jsonl(src / "understand.jsonl", [
        understand_entry("gold", GOLD_TEXT, created="old"), understand_entry("personal", PERSONAL),
        understand_entry("gold", GOLD_TEXT, created="new"),                            # the last line wins
        understand_entry("question", "field:land_acres", version="phrase-understand-v4.1"),
    ])
    write_jsonl(src / "generate.jsonl", [generate_entry("g-gold"), generate_entry("g-personal",
                                                                                   reason=PERSONAL)])
    counts = demo_cache.write_demo_cache(src, ws / "demo", {(GOLD_TEXT, "en")}, {"g-gold"})
    assert counts == {"understand": 1, "phrase": 1, "generate": 1}
    demo = ws / "demo"
    assert [(e["key"], e["meta"].get("created")) for e in read_jsonl(demo / "understand.jsonl")] == [
        ("gold", "new"), ("question", None)]
    assert keys(demo / "generate.jsonl") == ["g-gold"]
    assert json.loads((demo / "demo_keys.json").read_text()) == {
        "made_from": "data/gold/gold_set.jsonl", "understand": ["gold", "question"], "generate": ["g-gold"]}
    assert all(PERSONAL not in p.read_text(encoding="utf-8") for p in demo.iterdir())


def test_collect_generate_keys_records_each_key_and_restores_cache_key():
    def original(prompt):
        return f"key:{prompt}"
    module = SimpleNamespace(cache_key=original)

    def run_query(text, language):
        module.cache_key(f"{text}/{language}")
        if text == "needs-llm":
            raise demo_cache.NotCached("refused")

    seen, answered, refused = demo_cache.collect_generate_keys(
        [("a", "en"), ("needs-llm", "hi"), ("b", "te")], run_query, module)
    assert seen == {"key:a/en", "key:needs-llm/hi", "key:b/te"}
    assert (answered, refused) == ([("a", "en"), ("b", "te")], 1)
    assert module.cache_key is original


# ---------------------------------------------------------------------------
# The archive: make_data_archive.py and data_archive.py
# ---------------------------------------------------------------------------

@pytest.fixture
def checkout(ws):
    """A data/ folder laid out like the real one, with a raw cache that has
    personal entries, and a gold file."""
    data = ws / "data"
    (data / "interim" / "schemes").mkdir(parents=True)
    (data / "interim" / "schemes" / "pm-kisan.json").write_text('{"slug": "pm-kisan"}')
    (data / "interim" / "labels").mkdir()
    (data / "interim" / "labels" / "predictions.json").write_text("{}")
    (data / "interim" / ".DS_Store").write_bytes(b"mac")
    (data / "interim" / "schemes" / "._pm-kisan.json").write_bytes(b"mac")
    (data / "index").mkdir()
    (data / "index" / "manifest.json").write_text(json.dumps({"chunks_sha256": "0" * 64}))
    (data / "index" / "dense.faiss").write_bytes(b"\x00" * 64)
    write_jsonl(data / "cache" / "understand.jsonl", [
        understand_entry("gold", GOLD_TEXT, created=ago(90)), understand_entry("personal", PERSONAL),
        understand_entry("question", "field:age", version="phrase-understand-v4.1")])
    write_jsonl(data / "cache" / "generate.jsonl", [generate_entry("g-gold", created=ago(90)),
                                                    generate_entry("g-personal", reason=PERSONAL)])
    write_gold(ws / "gold.jsonl", [(GOLD_TEXT, "en")])
    (ws / "keys.json").write_text(json.dumps({"generate": ["g-gold"], "report": {"answered_in_both": ["gold_001"]}}))
    return ws


def make_archive(checkout, *extra):
    out = checkout / "out"
    make_data_archive.main(["--data-dir", str(checkout / "data"), "--gold", str(checkout / "gold.jsonl"),
                            "--out-dir", str(out), *extra])
    (archive,) = out.glob("*.tar.gz")
    return archive


def archive_names(archive):
    with tarfile.open(archive, "r:gz") as tar:
        return tar.getnames()


def test_the_archive_holds_interim_index_and_the_demo_cache_only(checkout, capsys):
    archive = make_archive(checkout, "--demo-keys", str(checkout / "keys.json"))
    names = archive_names(archive)
    assert "interim/schemes/pm-kisan.json" in names and "index/dense.faiss" in names
    assert not any(Path(n).name in (".DS_Store", "._pm-kisan.json") for n in names)
    assert sorted(n for n in names if n.startswith("cache/")) == [
        "cache/demo_keys.json", "cache/generate.jsonl", "cache/understand.jsonl"]
    with tarfile.open(archive, "r:gz") as tar:
        everything = b"".join(tar.extractfile(m).read() for m in tar.getmembers() if m.isfile())
    assert PERSONAL.encode() not in everything and GOLD_TEXT.encode() in everything
    # Its .sha256 file, in shasum's format, and the name carries the hash.
    digest, name = data_archive.sha256_path(archive).read_text().split()
    assert name == archive.name and digest == data_archive.sha256_file(archive) and digest[:12] in archive.name
    out = capsys.readouterr().out
    assert f"scp {archive} {archive}.sha256 ubuntu@<VM-IP>:~/yojanamitra/deploy/archive/" in out
    assert "sha256sum -c" in out and "for the smoke test, e.g. gold_001" in out
    assert PERSONAL not in out


def test_the_archive_is_the_same_for_the_same_data(checkout):
    first = make_archive(checkout, "--demo-keys", str(checkout / "keys.json"))
    digest = data_archive.sha256_file(first)
    first.unlink()
    second = make_archive(checkout, "--demo-keys", str(checkout / "keys.json"))
    assert data_archive.sha256_file(second) == digest


def test_no_demo_cache_ships_an_empty_cache(checkout):
    names = archive_names(make_archive(checkout, "--no-demo-cache"))
    assert [n for n in names if n.startswith("cache/")] == ["cache/demo_keys.json"]


def test_the_archive_is_never_written_inside_the_repo(checkout):
    with pytest.raises(SystemExit, match="outside the repo"):
        make_data_archive.main(["--data-dir", str(checkout / "data"), "--gold", str(checkout / "gold.jsonl"),
                                "--no-demo-cache", "--out-dir", str(make_data_archive.ROOT / "dist")])


def test_check_archive_refuses_a_non_gold_cache_entry(ws):
    cache = ws / "cache"
    write_jsonl(cache / "understand.jsonl", [understand_entry("personal", PERSONAL)])
    for folder in ("interim", "index"):
        (ws / "data" / folder).mkdir(parents=True)
        (ws / "data" / folder / "x.json").write_text("{}")
    make_data_archive.build_tarball(ws / "a.tar.gz", ws / "data", cache)
    with pytest.raises(SystemExit, match="not a gold text"):
        make_data_archive.check_archive(ws / "a.tar.gz", {(GOLD_TEXT, "en")}, set())


def tar_with(path, entries):
    """A .tar.gz of (TarInfo, bytes or None) pairs, for archives the scripts must refuse."""
    with tarfile.open(path, "w:gz") as tar:
        for info, data in entries:
            if data is not None:
                info.size = len(data)
            tar.addfile(info, io.BytesIO(data) if data is not None else None)
    data_archive.write_sha256(path)
    return path


def file_info(name):
    return tarfile.TarInfo(name)


def link_info(name, target):
    info = tarfile.TarInfo(name)
    info.type, info.linkname = tarfile.SYMTYPE, target
    return info


GOOD = [(file_info("interim/a.json"), b"{}"), (file_info("index/manifest.json"), b"{}")]


@pytest.mark.parametrize("bad, reason", [
    ((file_info("/etc/passwd"), b"x"), "not a plain relative path"),
    ((file_info("interim/../../escape"), b"x"), "not a plain relative path"),
    ((link_info("interim/link", "/etc/passwd"), None), "not a file or folder"),
    ((file_info("processed/chunks.jsonl"), b"x"), "only interim/, index/"),
    ((file_info("cache/raw_backup.jsonl"), b"x"), "only interim/, index/"),
    ((file_info("cache/sub/understand.jsonl"), b"x"), "only interim/, index/"),
])
def test_extract_refuses_anything_unexpected_and_writes_nothing(ws, bad, reason):
    archive = tar_with(ws / "bad.tar.gz", [*GOOD, bad])
    with pytest.raises(data_archive.ArchiveError, match=reason):
        data_archive.extract(archive, ws / "out")
    assert not any((ws / "out").iterdir())


def test_extract_needs_interim_and_index(ws):
    archive = tar_with(ws / "half.tar.gz", [GOOD[0]])
    with pytest.raises(data_archive.ArchiveError, match="has no index"):
        data_archive.extract(archive, ws / "out")


def test_verify_checks_the_sha256_file(ws):
    archive = tar_with(ws / "a.tar.gz", GOOD)
    assert data_archive.verify(archive) == data_archive.sha256_file(archive)
    sha_file = data_archive.sha256_path(archive)
    sha_file.write_text(f"{'0' * 64}  a.tar.gz\n")
    with pytest.raises(data_archive.ArchiveError, match="does not match"):
        data_archive.verify(archive)
    sha_file.write_text(f"{data_archive.sha256_file(archive)}  other.tar.gz\n")
    with pytest.raises(data_archive.ArchiveError, match="is for other.tar.gz"):
        data_archive.verify(archive)
    sha_file.write_text("garbage\n")
    with pytest.raises(data_archive.ArchiveError, match="is not"):
        data_archive.verify(archive)
    sha_file.unlink()
    with pytest.raises(data_archive.ArchiveError, match="is missing"):
        data_archive.verify(archive)
    with pytest.raises(data_archive.ArchiveError, match="not found"):
        data_archive.verify(ws / "none.tar.gz")


# ---------------------------------------------------------------------------
# restore_data_backup.py --archive
# ---------------------------------------------------------------------------

@pytest.fixture
def no_chunk_rebuild(monkeypatch):
    calls = []
    monkeypatch.setattr(restore_data_backup, "rebuild_chunks", lambda data_dir: calls.append(data_dir))
    return calls


def test_restore_from_an_archive(checkout, ws, no_chunk_rebuild, capsys):
    archive = make_archive(checkout, "--demo-keys", str(checkout / "keys.json"))
    target = ws / "restored" / "data"
    restore_data_backup.main(["--archive", str(archive), "--data-dir", str(target)])
    assert (target / "interim" / "schemes" / "pm-kisan.json").is_file()
    assert (target / "index" / "manifest.json").is_file()
    assert keys(target / "cache" / "understand.jsonl") == ["gold", "question"]
    assert no_chunk_rebuild == [target.resolve()]
    assert "matches its .sha256 file" in capsys.readouterr().out


def test_restore_from_an_archive_keeps_existing_folders_unless_forced(checkout, ws, no_chunk_rebuild):
    archive = make_archive(checkout, "--no-demo-cache")
    target = ws / "target" / "data"
    (target / "cache").mkdir(parents=True)
    (target / "cache" / "understand.jsonl").write_text("mine\n")
    with pytest.raises(SystemExit, match="already has files"):
        restore_data_backup.main(["--archive", str(archive), "--data-dir", str(target)])
    restore_data_backup.main(["--archive", str(archive), "--data-dir", str(target), "--force"])
    (kept,) = target.glob("cache.before-restore-*")
    assert (kept / "understand.jsonl").read_text() == "mine\n"


def test_restore_refuses_an_archive_that_does_not_match(checkout, ws, no_chunk_rebuild):
    archive = make_archive(checkout, "--no-demo-cache")
    data_archive.sha256_path(archive).write_text(f"{'0' * 64}  {archive.name}\n")
    with pytest.raises(SystemExit, match="does not match"):
        restore_data_backup.main(["--archive", str(archive), "--data-dir", str(ws / "target" / "data")])
    assert not (ws / "target" / "data" / "interim").exists()
    assert no_chunk_rebuild == []


# ---------------------------------------------------------------------------
# container_entrypoint.py
# ---------------------------------------------------------------------------

@pytest.fixture
def server(checkout, ws):
    """An archive folder with one archive in it, and an empty data folder."""
    archive = make_archive(checkout, "--demo-keys", str(checkout / "keys.json"))
    return SimpleNamespace(archive=archive, archive_dir=archive.parent, data=ws / "app" / "data")


def test_find_archive(ws, server):
    assert container_entrypoint.find_archive(server.archive_dir) == server.archive
    assert container_entrypoint.find_archive(server.archive_dir, server.archive.name) == server.archive
    with pytest.raises(container_entrypoint.StartupError, match="0 data archives"):
        container_entrypoint.find_archive(ws / "empty")
    (server.archive_dir / "older.tar.gz").write_bytes(b"x")
    with pytest.raises(container_entrypoint.StartupError, match="2 data archives"):
        container_entrypoint.find_archive(server.archive_dir)
    with pytest.raises(container_entrypoint.StartupError, match="file name"):
        container_entrypoint.find_archive(server.archive_dir, "../etc/passwd")


def test_prepare_data_unpacks_once(server):
    assert container_entrypoint.prepare_data(server.data, server.archive) is True
    assert (server.data / "interim" / "schemes" / "pm-kisan.json").is_file()
    assert keys(server.data / "cache" / "understand.jsonl") == ["gold", "question"]
    assert (server.data / "cache" / "demo_keys.json").is_file()
    assert not (server.data / ".unpacking").exists()
    assert container_entrypoint.prepare_data(server.data, server.archive) is False      # a restart


def test_a_new_archive_replaces_the_data_and_keeps_the_cache(server, checkout):
    container_entrypoint.prepare_data(server.data, server.archive)
    with open(server.data / "cache" / "understand.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(understand_entry("served-yesterday", "a visitor's text", created=ago(1))) + "\n")
    (server.data / "interim" / "stale.json").write_text("{}")
    (checkout / "data" / "interim" / "schemes" / "new-scheme.json").write_text("{}")
    server.archive.unlink()
    data_archive.sha256_path(server.archive).unlink()
    newer = make_archive(checkout, "--demo-keys", str(checkout / "keys.json"))
    assert container_entrypoint.prepare_data(server.data, newer) is True
    assert (server.data / "interim" / "schemes" / "new-scheme.json").is_file()
    assert not (server.data / "interim" / "stale.json").exists()
    # The cache volume keeps what was served; the demo entries are not added twice.
    assert keys(server.data / "cache" / "understand.jsonl") == ["gold", "question", "served-yesterday"]


def test_prepare_data_refuses_a_mismatch_and_touches_nothing(server):
    data_archive.sha256_path(server.archive).write_text(f"{'0' * 64}  {server.archive.name}\n")
    with pytest.raises(data_archive.ArchiveError, match="does not match"):
        container_entrypoint.prepare_data(server.data, server.archive)
    assert not server.data.exists() or not any(server.data.iterdir())


def chunks_manifest(data, content):
    (data / "index").mkdir(parents=True, exist_ok=True)
    digest = __import__("hashlib").sha256(content).hexdigest()
    (data / "index" / "manifest.json").write_text(json.dumps({"chunks_sha256": digest}))


def test_ensure_chunks_rebuilds_when_missing_or_stale(ws):
    data = ws / "data"
    chunks_manifest(data, b"the chunks\n")
    rebuilt = []

    def rebuild(d):
        rebuilt.append(d)
        (d / "processed").mkdir(exist_ok=True)
        (d / "processed" / "chunks.jsonl").write_bytes(b"the chunks\n")

    assert container_entrypoint.ensure_chunks(data, rebuild) is True
    assert container_entrypoint.ensure_chunks(data, rebuild) is False                   # matches now
    (data / "processed" / "chunks.jsonl").write_bytes(b"stale\n")
    assert container_entrypoint.ensure_chunks(data, rebuild) is True
    assert rebuilt == [data, data]


def test_ensure_chunks_refuses_a_rebuild_that_does_not_match(ws):
    data = ws / "data"
    chunks_manifest(data, b"the chunks\n")

    def wrong(d):
        (d / "processed").mkdir(exist_ok=True)
        (d / "processed" / "chunks.jsonl").write_bytes(b"other chunks\n")

    with pytest.raises(container_entrypoint.StartupError, match="does not match chunks_sha256"):
        container_entrypoint.ensure_chunks(data, wrong)
    with pytest.raises(container_entrypoint.StartupError, match="manifest.json not found"):
        container_entrypoint.ensure_chunks(ws / "nothing", wrong)


def test_start_unpacks_checks_purges_and_runs_one_worker(server, monkeypatch):
    def rebuild(d):
        (d / "processed").mkdir(exist_ok=True)
        (d / "processed" / "chunks.jsonl").write_bytes(b"the chunks\n")
    monkeypatch.setattr(container_entrypoint, "rebuild_chunks", rebuild)
    monkeypatch.setattr(data_archive, "extract", _extract_then_set_manifest(data_archive.extract))
    env = {"ARCHIVE_DIR": str(server.archive_dir), "DATA_ARCHIVE": server.archive.name,
           "CACHE_MAX_AGE_DAYS": "0", "PORT": "8000"}
    command = container_entrypoint.start(env, server.data)
    assert command[:2] == ["uvicorn", "app.main:app"]
    assert command[command.index("--workers") + 1] == "1" and "--no-proxy-headers" in command
    # CACHE_MAX_AGE_DAYS=0: only the demo cache is left.
    assert keys(server.data / "cache" / "understand.jsonl") == ["gold", "question"]


def _extract_then_set_manifest(extract):
    """The archive's manifest names an all-zero hash; point it at the stand-in chunks."""
    def run(archive, dest):
        extract(archive, dest)
        chunks_manifest(Path(dest), b"the chunks\n")
    return run


@pytest.mark.parametrize("env, reason", [
    ({"CACHE_MAX_AGE_DAYS": "seven"}, "CACHE_MAX_AGE_DAYS"),
    ({"PORT": "80a"}, "PORT must be a number"),
])
def test_start_refuses_bad_settings(server, monkeypatch, env, reason):
    monkeypatch.setattr(container_entrypoint, "rebuild_chunks", lambda d: None)
    monkeypatch.setattr(container_entrypoint, "ensure_chunks", lambda d: False)
    with pytest.raises(container_entrypoint.StartupError, match=reason):
        container_entrypoint.start({"ARCHIVE_DIR": str(server.archive_dir), **env}, server.data)


def test_main_refuses_with_one_clear_line_and_never_starts_the_api(server, monkeypatch, capsys):
    data_archive.sha256_path(server.archive).write_text(f"{'0' * 64}  {server.archive.name}\n")
    monkeypatch.setattr(container_entrypoint, "DATA_DIR", server.data)
    monkeypatch.setenv("ARCHIVE_DIR", str(server.archive_dir))
    monkeypatch.delenv("DATA_ARCHIVE", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_not_a_real_key")
    started = []
    monkeypatch.setattr(container_entrypoint.os, "execvp", lambda *a: started.append(a))
    with pytest.raises(SystemExit) as exit_info:
        container_entrypoint.main()
    assert exit_info.value.code == 1 and started == []
    err = capsys.readouterr().err
    assert err.count("refusing to start") == 1 and "does not match its .sha256 file" in err
    assert "gsk_" not in err
