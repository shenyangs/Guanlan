#!/usr/bin/env python3
"""Wait for the main-push release preflight before creating a version tag."""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

Fetch = Callable[[str], tuple[int, dict[str, Any]]]


def _fetch_json(url: str) -> tuple[int, dict[str, Any]]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "guanlan-release-preflight-waiter",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8", errors="replace"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            payload = {}
        return exc.code, payload


def _matching_run(payload: dict[str, Any], sha: str) -> dict[str, Any] | None:
    for run in payload.get("workflow_runs") or []:
        event = str(run.get("event") or "")
        if str(run.get("head_sha") or "") == sha and event in {"push", "workflow_dispatch"}:
            return run
    return None


def wait_for_preflight(
    *,
    repo: str,
    sha: str,
    workflow: str = "release-preflight.yml",
    branch: str = "main",
    timeout_seconds: int = 600,
    interval_seconds: int = 10,
    fetch: Fetch = _fetch_json,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    workflow_id = urllib.parse.quote(workflow, safe="")
    query = urllib.parse.urlencode({"branch": branch, "per_page": 20})
    url = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow_id}/runs?{query}"
    started = monotonic()

    while True:
        status_code, payload = fetch(url)
        if status_code >= 400:
            message = str(payload.get("message") or "GitHub API request failed")
            raise RuntimeError(f"release preflight API returned HTTP {status_code}: {message}")

        run = _matching_run(payload, sha)
        if run:
            status = str(run.get("status") or "")
            conclusion = str(run.get("conclusion") or "")
            if status == "completed":
                if conclusion != "success":
                    raise RuntimeError(
                        f"release preflight failed for {sha[:12]}: conclusion={conclusion or 'unknown'}"
                    )
                return run

        if monotonic() - started >= timeout_seconds:
            state = "not_found" if run is None else str(run.get("status") or "unknown")
            raise TimeoutError(
                f"release preflight did not pass for {sha[:12]} within {timeout_seconds}s (state={state})"
            )
        sleep(interval_seconds)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=os.environ.get("GUANLAN_GITHUB_REPO", "shenyangs/Guanlan"))
    parser.add_argument("--sha", required=True)
    parser.add_argument("--workflow", default="release-preflight.yml")
    parser.add_argument("--branch", default="main")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--interval", type=int, default=10)
    args = parser.parse_args()

    try:
        run = wait_for_preflight(
            repo=args.repo,
            sha=args.sha,
            workflow=args.workflow,
            branch=args.branch,
            timeout_seconds=max(args.timeout, 1),
            interval_seconds=max(args.interval, 1),
        )
    except (RuntimeError, TimeoutError) as exc:
        print(f"release preflight failed: {exc}")
        return 1

    print(
        "release preflight passed: "
        f"sha={args.sha[:12]} run_id={run.get('id')} url={run.get('html_url', '')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
