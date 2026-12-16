"""Opt-in project history. Keep each watch's baseline independent of archive dedup."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager

from guanlan.archive import add_document
from guanlan.project_releases import compare_documents, format_diff, releases, repository, summary


def validate_repos(repos, site="", scope="", feed_source="auto", watchlist_path=""):
    if (
        (site and site.strip().lower() != "github.com")
        or scope
        or feed_source not in ("", "auto")
        or watchlist_path
    ):
        raise ValueError("--repo 仅限 github.com，不能混用其他站点、范围或订阅源")
    unique = {}
    for url in repos:
        repo = repository(url)
        unique.setdefault(repo.lower(), repo)
    if not 1 <= len(unique) <= 4:
        raise ValueError("一次可关注 1 至 4 个 GitHub 仓库")
    return list(unique.values())


@contextmanager
def _index(path, write):
    if not write and not path.exists():
        yield None
        return
    target = str(path) if write else path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(target, uri=not write, timeout=10)) as db, db:
        if write:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS releases (
                       id INTEGER PRIMARY KEY, watch TEXT, repo TEXT, observed TEXT, kind TEXT,
                       document TEXT, snapshot TEXT, previous INTEGER)""")
            db.execute("CREATE INDEX IF NOT EXISTS by_repo ON releases(watch, repo, id)")
        yield db


def _paths(store_path):
    return (
        store_path.with_suffix(store_path.suffix + ".projects.sqlite3"),
        store_path.with_suffix(store_path.suffix + ".archive.sqlite3"),
    )


def _events(previous, docs):
    """Return transitions in chronological order, refusing an ambiguous or stale head."""
    if not docs:
        return "no_eligible_release", []
    if len(docs) > 1 and docs[0]["published_at"] == docs[1]["published_at"]:
        return "ambiguous_order", []
    if not previous:
        return "baseline", [("baseline", docs[0])]
    index = next((i for i, row in enumerate(docs) if row["tag"] == previous["tag"]), None)
    if index is None or docs[index]["published_at"] != previous["published_at"]:
        return "baseline_outside_window", []
    if any(docs[i]["published_at"] == docs[i + 1]["published_at"] for i in range(index)):
        return "ambiguous_order", []
    events = []
    if docs[index]["sha256"] != previous["sha256"]:
        events.append(("revised", docs[index]))
    events.extend(("published", doc) for doc in reversed(docs[:index]))
    return (events[-1][0] if events else "unchanged"), events


def _archive(doc, archive):
    if not doc["body"].strip():
        return ""
    return add_document(
        doc["url"], doc["body"], title=doc["tag"], metadata=summary(doc), db_path=archive
    )["current_snapshot_id"]


def fire_projects(intent, *, store_path, record, observed, limit):
    path, archive = _paths(store_path)
    projects, fetched, items = [], {}, []
    for repo in validate_repos(intent["repos"], intent.get("site")):
        try:
            fetched[repo] = releases(repo)
        except ValueError as exc:
            projects.append({"repo": repo, "status": "unavailable", "reason": str(exc)})
    key = intent["project_id"]
    with _index(path, record) as db:
        for repo, docs in fetched.items():
            last = (
                db.execute(
                    "SELECT id, document FROM releases WHERE watch=? AND repo=? ORDER BY id DESC LIMIT 1",
                    (key, repo),
                ).fetchone()
                if db
                else None
            )
            parent, previous = (last[0], json.loads(last[1])) if last else (None, None)
            status, events = _events(previous, docs)
            report = {"repo": repo, "status": status, "changes": [], "event_count": len(events)}
            projects.append(report)
            if docs:
                report["latest"] = summary(docs[0])
            if status == "unchanged":
                items.append(_item(repo, docs[0], False))
            for n, (kind, doc) in enumerate(events):
                event = {"kind": kind, "after": summary(doc)}
                if record:
                    snapshot = _archive(doc, archive)
                    parent = db.execute(
                        "INSERT INTO releases(watch, repo, observed, kind, document, snapshot, previous) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            key,
                            repo,
                            observed,
                            kind,
                            json.dumps(doc, ensure_ascii=False),
                            snapshot,
                            parent,
                        ),
                    ).lastrowid
                    event["snapshot_id"] = snapshot
                if n >= len(events) - limit:
                    if previous:
                        event["diff"] = compare_documents(previous, doc)
                    report["changes"].append(event)
                items.append(_item(repo, doc, True))
                previous = doc
            report["truncated"] = len(events) > limit
        total = (
            db.execute("SELECT COUNT(*) FROM releases WHERE watch=?", (key,)).fetchone()[0]
            if db
            else 0
        )
    new_count = sum(i["is_new"] for i in items)
    return {
        "mode": "project_releases",
        "fired_at": observed,
        "projects": projects,
        "archive_db": str(archive),
        "items": sorted(items, key=lambda i: i["published_at"], reverse=True)[:limit],
        "new_count": new_count,
        "repeated_count": len(items) - new_count,
        "history_count": total,
        "diagnostics": {
            "record_seen": record,
            "partial": any(
                p["status"]
                in {
                    "unavailable",
                    "baseline_outside_window",
                    "no_eligible_release",
                    "ambiguous_order",
                }
                for p in projects
            ),
        },
        "boundary": "只跟踪公开稳定版。首次观察建立基线，只有 --record-seen 写入快照与历史。无后台任务或通知。",
    }


def _item(repo, doc, new):
    return {
        "title": repo.split("/")[-1] + " " + doc["tag"],
        "url": doc["url"],
        "source": "github_release_api",
        "published_at": doc["published_at"],
        "is_new": new,
    }


def project_history(intent, store_path, limit):
    if not intent.get("project_id"):
        raise ValueError("watch history 仅支持 --repo 创建的关注项")
    path, archive = _paths(store_path)
    events = []
    with _index(path, False) as db:
        if db:
            rows = db.execute(
                """
                SELECT r.repo, r.observed, r.kind, r.document, r.snapshot, p.document
                FROM releases r LEFT JOIN releases p ON p.id=r.previous AND p.watch=r.watch
                WHERE r.watch=? ORDER BY r.id DESC LIMIT ?""",
                (intent["project_id"], limit),
            )
            for repo, observed, kind, doc, snapshot, previous in rows:
                after = json.loads(doc)
                entry = {
                    "repo": repo,
                    "observed_at": observed,
                    "kind": kind,
                    "after": summary(after),
                    "snapshot_id": snapshot,
                }
                if previous:
                    entry["diff"] = compare_documents(json.loads(previous), after)
                events.append(entry)
    return {"mode": "project_history", "archive_db": str(archive), "events": events}


def format_projects(report):
    lines = [
        report.get("boundary", "本地发布历史，按记录时间倒序"),
        "归档库 " + report["archive_db"],
    ]
    for project in report.get("projects", []):
        latest = project.get("latest", {})
        lines.append(
            f"- {project['repo']} · {project['status']} · {latest.get('tag', '')} {project.get('reason', '')}"
        )
        if project.get("truncated"):
            lines.append(f"仅展示最近的变化，共 {project['event_count']} 条")
        for change in project.get("changes", []):
            if "diff" in change:
                lines.append(format_diff(change["diff"]))
    for event in report.get("events", []):
        lines.append(
            f"- {event['observed_at']} · {event['kind']} · {event['after']['url']} · {event['snapshot_id']}"
        )
        if "diff" in event:
            lines.append(format_diff(event["diff"]))
    return "\n".join(lines)
