# -*- coding: utf-8 -*-
"""Tests for the pre-tag external distribution credential gate."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "wait_release_preflight.py"


def _module():
    spec = importlib.util.spec_from_file_location("wait_release_preflight", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_wait_release_preflight_accepts_matching_success_after_queued_run():
    module = _module()
    responses = iter(
        [
            (200, {"workflow_runs": [{"head_sha": "abc", "event": "push", "status": "queued"}]}),
            (
                200,
                {
                    "workflow_runs": [
                        {
                            "id": 42,
                            "head_sha": "abc",
                            "event": "push",
                            "status": "completed",
                            "conclusion": "success",
                        }
                    ]
                },
            ),
        ]
    )
    clock = iter([0.0, 1.0])

    run = module.wait_for_preflight(
        repo="owner/repo",
        sha="abc",
        fetch=lambda _url: next(responses),
        sleep=lambda _seconds: None,
        monotonic=lambda: next(clock),
    )

    assert run["id"] == 42


def test_wait_release_preflight_accepts_manual_rerun_for_same_commit():
    module = _module()

    run = module.wait_for_preflight(
        repo="owner/repo",
        sha="abc",
        fetch=lambda _url: (
            200,
            {
                "workflow_runs": [
                    {
                        "id": 43,
                        "head_sha": "abc",
                        "event": "workflow_dispatch",
                        "status": "completed",
                        "conclusion": "success",
                    }
                ]
            },
        ),
        sleep=lambda _seconds: None,
        monotonic=lambda: 0.0,
    )

    assert run["id"] == 43


def test_wait_release_preflight_rejects_failed_secret_probe():
    module = _module()

    with pytest.raises(RuntimeError, match="conclusion=failure"):
        module.wait_for_preflight(
            repo="owner/repo",
            sha="abc",
            fetch=lambda _url: (
                200,
                {
                    "workflow_runs": [
                        {
                            "head_sha": "abc",
                            "event": "push",
                            "status": "completed",
                            "conclusion": "failure",
                        }
                    ]
                },
            ),
            sleep=lambda _seconds: None,
            monotonic=lambda: 0.0,
        )


def test_wait_release_preflight_fails_closed_on_api_error_and_timeout():
    module = _module()
    with pytest.raises(RuntimeError, match="HTTP 403"):
        module.wait_for_preflight(
            repo="owner/repo",
            sha="abc",
            fetch=lambda _url: (403, {"message": "rate limit"}),
            sleep=lambda _seconds: None,
            monotonic=lambda: 0.0,
        )

    clock = iter([0.0, 2.0])
    with pytest.raises(TimeoutError, match="state=not_found"):
        module.wait_for_preflight(
            repo="owner/repo",
            sha="abc",
            timeout_seconds=1,
            fetch=lambda _url: (200, {"workflow_runs": []}),
            sleep=lambda _seconds: None,
            monotonic=lambda: next(clock),
        )
