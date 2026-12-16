"""Release evidence and explicit, offline-capable project tracking."""

import hashlib
import json
import shlex
from types import SimpleNamespace

import pytest

from guanlan import archive, watch
from guanlan import project_releases as pr
from guanlan import project_watch as pw
from guanlan.cli import main

REPO = "https://github.com/Org/Tool"
SECOND = "https://github.com/Org/Second"


def release(n, body=None, **extra):
    tag = f"v{n}"
    return {
        "tag_name": tag,
        "html_url": REPO + "/releases/tag/" + tag,
        "published_at": f"2026-09-{n:02}T11:22:33Z",
        "prerelease": False,
        "draft": False,
        "body": body if body is not None else f"release {n}",
        **extra,
    }


@pytest.mark.parametrize(
    "source",
    [
        "http://github.com/o/r",
        "https://github.com/o/../t",
        REPO + "/issues",
        REPO + "?x",
        "https://github.com.evil.com/o/t",
        "git@github.com:o/t",
        "https://github.com/users/o",
        "https://s@github.com/o/t",
        REPO + ".atom",
    ],
)
def test_invalid_repo_never_requests(source, monkeypatch):
    monkeypatch.setattr(pr, "_get", lambda path: pytest.fail("unexpected request"))
    with pytest.raises(ValueError):
        pr.project_diff(source)


def test_anonymous_requests_and_info_without_readme(monkeypatch):
    calls = []

    def fetch(req, **opts):
        calls.append(req.full_url)
        assert req.get_header("Authorization") is None
        assert req.get_header("Cookie") is None
        assert opts["public_url_policy"] and opts["max_bytes"] == pr.MAX_BYTES + 1
        return SimpleNamespace(
            body=json.dumps(
                {"full_name": "Org/Tool", "html_url": REPO, "default_branch": "main"}
            ).encode()
        )

    monkeypatch.setattr(pr, "read_url_payload", fetch)
    result = pr.project_info(REPO + "/releases")
    assert result["default_branch"] == "main"
    assert result["description"] is None
    assert calls == ["https://api.github.com/repos/Org/Tool"]


def test_search_escapes_input(monkeypatch):
    def fetch(path):
        assert path == "/search/repositories?q=test%26n%3D2&per_page=80"
        return {"items": [{"full_name": "Org/Tool", "html_url": REPO}], "incomplete_results": True}

    monkeypatch.setattr(pr, "_get", fetch)
    result = pr.search_projects("test&n=2")
    assert result["items"][0]["url"] == REPO and result["incomplete"]


def test_diff_quotes_sections_and_filtering(monkeypatch):
    notes = "## Added\r\n- support feeds\r\n- support feeds\r\n\r\n## Breaking changes\r\n- drop v1\r\n共同内容\r\n兼容 Python"
    rows = [
        release(2, "共同内容\n- Windows"),
        release(4, prerelease=True),
        release(1),
        release(5, draft=True),
        release(3, notes),
    ]
    monkeypatch.setattr(pr, "_get", lambda path: rows)
    data = pr.project_diff(REPO)
    assert data["before"]["tag"] == "v2" and data["after"]["tag"] == "v3"
    assert data["after"]["sha256"] == hashlib.sha256(notes.encode()).hexdigest()
    assert data["before_only"]["categories"] == {"other": 1}
    assert data["after_only"]["categories"] == {"breaking": 1, "compatibility": 1, "feature": 1}
    assert [q["line"] for q in data["after_only"]["quotes"]] == [2, 6, 8]
    for q in data["after_only"]["quotes"]:
        assert q["quote"] == notes.splitlines()[q["line"] - 1]
        assert q["url"] == data["after"]["url"]
    assert "L6" in pr.format_diff(data)
    assert pr.project_diff(REPO, include_prereleases=True)["after"]["tag"] == "v4"
    assert pr.project_diff(REPO, from_tag="v1", to_tag="v3")["intermediate_tags"] == ["v2"]
    for args in [
        {"from_tag": "v0"},
        {"from_tag": "v3"},
        {"to_tag": "v4"},
        {"from_tag": "v3", "to_tag": "v1"},
    ]:
        with pytest.raises(ValueError):
            pr.project_diff(REPO, **args)


@pytest.mark.parametrize(
    "patch",
    [
        {"html_url": SECOND + "/releases/tag/v1"},
        {"html_url": REPO + "/releases/tag/v2"},
        {"body": []},
        {"published_at": "2024-01-01"},
        {"published_at": "??"},
    ],
)
def test_invalid_documents_rejected(monkeypatch, patch):
    monkeypatch.setattr(pr, "_get", lambda path: [{**release(1), **patch}])
    with pytest.raises(ValueError):
        pr.project_diff(REPO)


def test_incomplete_data_and_bounded_output(monkeypatch):
    rows = []
    monkeypatch.setattr(
        pr, "_get", lambda path: [{"sha": "a" * 40}] if "/commits?" in path else rows
    )
    data = pr.project_diff(REPO)
    assert data["status"] == "no_eligible_release" and "after" not in data
    assert data["activity"]["evidence_kind"] == "default_branch_activity"
    rows.append(release(1))
    assert pr.project_diff(REPO)["status"] == "no_previous_release"
    rows.append(release(2, " "))
    assert pr.project_diff(REPO)["status"] == "missing_notes"
    rows[1]["body"] = "\n".join("x" * 810 + str(n) for n in range(81))
    data = pr.project_diff(REPO)["after_only"]
    assert data["count"] == 81 and len(data["quotes"]) == 80
    assert data["truncated"] and data["quotes"][0]["truncated"]
    rows.append(release(2))
    with pytest.raises(ValueError):
        pr.project_diff(REPO)


def test_plan_roundtrip_and_invalid_combinations(tmp_path):
    plan = watch.build_watch_plan(
        "two tools", repos=[REPO, REPO.lower(), SECOND], schedule="daily 9:00"
    )
    cmd = shlex.split(plan["commands"]["create"])
    assert cmd.count("--repo") == 2 and "daily 9:00" in cmd
    assert "history" in plan["commands"]
    store = tmp_path / "test.json"
    for opts in (
        {"site": "github.dev"},
        {"watchlist_path": "file"},
        {"scope": "finance"},
        {"feed_source": "rss"},
    ):
        with pytest.raises(ValueError):
            watch.create_watch_intent("test", repos=[REPO], store_path=store, **opts)
    with pytest.raises(ValueError):
        watch.build_watch_plan("test", repos=[REPO + str(i) for i in range(5)])
    assert not store.exists()


def test_project_watch_replay_and_archived_quotes(tmp_path, monkeypatch):
    store = tmp_path / "test.json"
    intent = watch.create_watch_intent("test", repos=[REPO], store_path=store)
    data = [release(1)]
    monkeypatch.setattr(pr, "_get", lambda _: data)

    def fire(record=False):
        return watch.fire_watch_intent(intent["id"], store_path=store, record_seen=record)

    original = store.read_bytes()
    assert fire()["projects"][0]["status"] == "baseline"
    assert pw.project_history(intent, store, 20)["events"] == []
    assert list(tmp_path.iterdir()) == [store] and store.read_bytes() == original
    assert fire(True)["history_count"] == 1
    assert fire(True)["repeated_count"] == 1
    data.extend([release(3), release(2)])
    saved = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert fire()["new_count"] == 2
    assert saved == {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert fire(True)["history_count"] == 3
    data[1]["body"] = "\n- fix issue"
    report = fire(True)
    project = report["projects"][0]
    assert project["status"] == "revised"
    assert project["changes"][0]["diff"]["after_only"]["quotes"][0]["line"] == 2
    assert "L2" in watch.format_watch_fire_markdown(report)
    data.pop(1)
    assert fire(True)["projects"][0]["status"] == "baseline_outside_window"
    data.clear()
    assert fire(True)["projects"][0]["status"] == "no_eligible_release"
    monkeypatch.setattr(pr, "_get", lambda path: pytest.fail("history must be offline"))
    history = pw.project_history(intent, store, 10)
    assert [e["kind"] for e in history["events"]] == [
        "revised",
        "published",
        "published",
        "baseline",
    ]
    assert len(pw.project_history(intent, store, 2)["events"]) == 2
    change = history["events"][0]
    assert (
        archive.inspect_snapshot(change["snapshot_id"], db_path=history["archive_db"])["content"]
        == "- fix issue"
    )
    checks = archive.verify_archive(db_path=history["archive_db"])
    # These intentionally tiny fixtures verify indexing, not article quality.
    assert set(checks["checks"].values()) == {"ok"}
    assert set(checks["issues"]) <= {"low_quality_documents"}
    assert watch.get_watch_intent(intent["id"], store_path=store)["seen_count"] == 4
    assert pw.project_history({**intent, "project_id": "different"}, store, 10)["events"] == []


def test_watch_partial_failure_and_limit(tmp_path, monkeypatch):
    def fetch(path):
        if "/Second/" in path:
            raise ValueError("GitHub HTTP 404")
        return rows

    store = tmp_path / "test.json"
    rows = [release(1)]
    monkeypatch.setattr(pr, "_get", fetch)
    intent = watch.create_watch_intent("test", repos=[REPO, SECOND], store_path=store)
    report = watch.fire_watch_intent(intent["id"], store_path=store, record_seen=True)
    assert report["diagnostics"]["partial"] and report["new_count"] == 1
    rows.extend([release(2), release(3)])
    limited = watch.fire_watch_intent(intent["id"], store_path=store, record_seen=True, limit=1)
    assert limited["history_count"] == 3
    assert len(limited["items"]) == 1 and limited["items"][0]["title"].endswith("v3")
    assert next(row for row in limited["projects"] if row["repo"] == REPO)["truncated"]


def test_project_cli(monkeypatch, capsys):
    monkeypatch.setattr(pr, "_get", lambda path: [release(1), release(2)])
    monkeypatch.setattr("sys.argv", ["guanlan", "project", "diff", REPO, "--json"])
    main()
    assert json.loads(capsys.readouterr().out)["after"]["tag"] == "v2"


def test_equal_publication_times_do_not_move_baseline():
    from guanlan.project_watch import _events

    a, b = ({"tag": tag, "published_at": "same"} for tag in ["a", "b"])
    assert _events(None, [a, b]) == ("ambiguous_order", [])
    assert _events(a, [{"tag": "c", "published_at": "new"}, b, a]) == ("ambiguous_order", [])
