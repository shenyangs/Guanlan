"""Invariants for the independent installer. All fixtures are local."""

import hashlib
import json
import lzma
import sqlite3
import struct
import subprocess
import zlib
from contextlib import closing
from types import SimpleNamespace

import pytest

from guanlan import indexes
from guanlan.indexes import articles, install, reference
from guanlan.web import zh_reference
from scripts.build_zh_reference import pack


def make_db(path, names, change=False, schema=9):
    with closing(sqlite3.connect(path)) as db:
        db.executescript(articles.SCHEMA)
        db.execute(f"PRAGMA user_version={schema}")
        db.execute("INSERT INTO stats VALUES (?)", (len(names),))
        db.execute("INSERT INTO phrases VALUES ('词语',?)", (len(names) + change,))
        db.execute("INSERT INTO sections VALUES ('主题',?)", ("新" if change else "旧",))
        db.executemany(
            "INSERT INTO articles VALUES(?,?,?,?,?,?,?,?)",
            [
                (
                    "url/" + v,
                    v,
                    "",
                    "a",
                    "",
                    80 + change,
                    bytes(schema - 1),
                    b"stamp" if change else None,
                )
                for v in names
            ],
        )
        for key, ids in [("词语", range(1, len(names) + 1)), ("新增" if change else "旧词", [2])]:
            raw = b"".join(
                struct.pack("<I", (i << 12) | (0xC00000AB if change and i == 2 else 7)) for i in ids
            )
            db.execute(
                "INSERT INTO terms VALUES(?,?,?)",
                (key, len(ids), zlib.compress(raw) if len(ids) > 16 else raw),
            )
        db.commit()
    return path


@pytest.mark.parametrize("mode", ["full", "remap", "stable", "copy", "legacy", "noop"])
def test_article_packs(tmp_path, mode):
    names = list(map(str, range(25)))
    base = make_db(tmp_path / "old", names, schema=8 if mode == "legacy" else 9)
    original = install.sha(base)
    if mode == "remap":
        names = ["new", *reversed(names[2:])]
    target = make_db(tmp_path / "target", names, mode != "noop")
    prior = None if mode == "full" else base
    raw = articles.encode(target, prior)
    dest = tmp_path / "out"
    articles.restore(raw, dest, prior, verified_copy=mode in ("copy", "legacy"))
    assert articles.fingerprint(target) == articles.fingerprint(dest)
    assert install.sha(base) == original
    with pytest.raises(ValueError):
        articles.restore(raw, base, prior)


def test_article_bounds(tmp_path):
    target = make_db(tmp_path / "target", ["a", "b"])
    raw = articles.encode(target)
    for i, bad in enumerate([b"bad", raw[:-1], raw + b"!", raw[:-1] + b"\xf0"]):
        with pytest.raises(ValueError):
            articles.restore(bad, tmp_path / f"bad{i}")


def test_glr3(tmp_path):
    file = tmp_path / "old"
    pack(
        [(str(i), f"检索资料{i}" if i < 3 else str(i), f"词语检索方法{i}") for i in range(530)],
        file,
        magic=b"GLR2",
    )
    old = file.read_bytes()
    new = reference.compact(old)
    assert reference.compact(new) == new
    restored = tmp_path / "new"
    reference.restore(reference.transport(new), restored)
    assert restored.read_bytes() == new
    _, _, blocks, size = reference.HEADER.unpack_from(old)
    base = 20 + blocks * 4
    for pair in ("检索", "词语", "资料", "方法", "索资", "不存在"[:2]):
        key = ord(pair[0]) << 16 | ord(pair[1])
        assert zh_reference._posting(old, base, size, key) == zh_reference._compact_posting(
            new, base, size, key
        )
    with pytest.raises(ValueError):
        reference.compact(old[:-1])
    with pytest.raises(ValueError):
        reference.restore(reference.transport(new)[:-30], tmp_path / "bad")


def test_mirror_bounds(tmp_path):
    stage = tmp_path / "stage"
    stage.mkdir()
    raw = b"example" * 1000
    path = tmp_path / "sample.xz"
    payload = lzma.compress(raw)
    path.write_bytes(payload)
    item = {
        "name": path.name,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size": len(payload),
        "raw": len(raw),
    }
    assert install._unpack(install.fetch(str(tmp_path), item, stage), item) == raw
    for bad in (len(raw) + 1, len(raw) - 1):
        with pytest.raises(ValueError):
            install._unpack(path, dict(item, raw=bad))
    with pytest.raises(ValueError):
        install.fetch("http://example.invalid", item, stage)
    with pytest.raises(ValueError):
        install.fetch(str(tmp_path), dict(item, name="../sample.xz"), stage)
    path.write_bytes(payload + payload)
    with pytest.raises(ValueError):
        install._unpack(path, item)


def point(root, code="a", revision=indexes.REVISION):
    folder = root / (code * 32)
    folder.mkdir()
    info = {"revision": revision, "directory": folder.name, "files": {}}
    for f in indexes.FILES:
        p = folder / f
        p.write_bytes(b"123")
        info["files"][f] = {
            "sha256": install.sha(p),
            "size": 3,
            "mtime_ns": p.stat().st_mtime_ns,
            "identity": "x",
        }
    return info


def test_generation_pinning_and_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(indexes, "store", lambda: tmp_path)
    first = point(tmp_path)
    second = point(tmp_path, "b")
    install._atomic(tmp_path, "current.json", first)
    indexes.data_dir.cache_clear()
    try:
        assert indexes.data_dir().name == first["directory"]
        install._atomic(tmp_path, "previous.json", first)
        install._atomic(tmp_path, "current.json", second)
        assert indexes.data_dir().name == first["directory"]
        indexes.data_dir.cache_clear()
        assert indexes.data_dir().name == second["directory"]
        (indexes.data_dir() / indexes.ARTICLES).write_bytes(b"corrupt")
        indexes.data_dir.cache_clear()
        assert indexes.data_dir().name == first["directory"]
        for bad in ({"directory": "../other"}, None, [], {**first, "revision": "0"}):
            (tmp_path / "current.json").write_text(json.dumps(bad))
            assert indexes.read_pointer(tmp_path, "current.json") is None
    finally:
        indexes.data_dir.cache_clear()


def test_exclusive_lock(tmp_path):
    with install._lock(tmp_path), pytest.raises(OSError), install._lock(tmp_path):
        pytest.fail("accepted a concurrent writer")


def test_failed_program_does_not_switch_data(tmp_path, monkeypatch):
    current = point(tmp_path)
    install._atomic(tmp_path, "current.json", current)
    old = SimpleNamespace(version="0.11.0", locate_file=lambda name: tmp_path / name)
    monkeypatch.setattr(install, "_installed", lambda uv: old)
    monkeypatch.setattr(install, "store", lambda: tmp_path)
    monkeypatch.setattr(install, "fetch", lambda source, item, stage: stage / "core.whl.xz")
    monkeypatch.setattr(install, "_unpack", lambda path, item: b"wheel")

    def prepare(manifest, acquire, stage, prior, program_only):
        (stage / "indexes").mkdir()
        return {"revision": indexes.REVISION + 1, "directory": "c" * 32}

    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, ["installer"])

    monkeypatch.setattr(install, "_prepare", prepare)
    monkeypatch.setattr(install, "_install_program", fail)
    with pytest.raises(subprocess.CalledProcessError):
        install.install(
            {
                "revision": indexes.REVISION + 1,
                "version": "0.11.1",
                "program": {"name": "core.whl.xz"},
            },
            "offline",
        )
    assert indexes.read_pointer(tmp_path, "current.json")[1] == current


def test_unknown_base_never_escalates_to_full(tmp_path, monkeypatch):
    old = tmp_path / "old"
    old.mkdir()
    make_db(old / indexes.ARTICLES, ["a", "b"])
    manifest = {
        "revision": indexes.REVISION,
        "files": {indexes.ARTICLES: {"identity": "y", "known": {}}},
    }
    with pytest.raises(ValueError, match="--full"):
        install._prepare(
            manifest, lambda item: pytest.fail("unexpected download"), tmp_path, old, False
        )


def test_contact_blocks_need_a_subject():
    from guanlan.web.zh_articles import _incidental_contact

    terms = {"剧院", "车站"}
    footer = "附近的车站在剧院旁。报名热线：00000"
    assert _incidental_contact(terms, "手作课程", footer)
    assert not _incidental_contact(terms, "剧院联系方式", footer)
    assert not _incidental_contact(terms, "公共交通", "车站出口向东步行五分钟到剧院。")


def test_private_immutable_readers(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from guanlan.indexes import readers

    path = make_db(tmp_path / indexes.ARTICLES, ["a", "b"])
    monkeypatch.setattr(readers, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(readers, "_local", readers.threading.local())

    def connection():
        with readers.reader(path) as db:
            assert db.execute("SELECT count(*) FROM articles").fetchone()[0] == 2
            return db

    main = connection()
    assert main is connection()
    with ThreadPoolExecutor(max_workers=1) as pool:
        assert pool.submit(connection).result() is not main
    with pytest.raises(sqlite3.OperationalError), readers.reader(path) as db:
        db.execute("DELETE FROM articles")
    assert connection() is not main
