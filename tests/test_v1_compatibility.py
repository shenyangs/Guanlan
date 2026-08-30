# -*- coding: utf-8 -*-
"""Regression tests for Guanlan's frozen 0.10.10 -> 1.x compatibility baseline."""

from __future__ import annotations

import importlib.util
import json
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "tests" / "fixtures" / "v1_compatibility_0.10.10.json"
SCRIPT = ROOT / "scripts" / "v1_compatibility_guard.py"


def _guard_module():
    spec = importlib.util.spec_from_file_location("v1_compatibility_guard", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_v1_compatibility_baseline_is_pinned_to_released_0_10_10():
    payload = json.loads(BASELINE.read_text(encoding="utf-8"))

    assert payload["schema_version"] == "guanlan_v1_compatibility_baseline_v1"
    assert payload["baseline_version"] == "0.10.10"
    assert payload["baseline_tag"] == "v0.10.10"
    assert payload["baseline_commit"] == "1dc1232"
    assert len(payload["tools"]) == 21


def test_v1_compatibility_guard_accepts_current_additive_contracts():
    module = _guard_module()
    report = module.build_report(BASELINE)

    assert report["status"] == "pass"
    assert report["compatible_tool_count"] == 21
    assert report["errors"] == []


def test_v1_compatibility_guard_rejects_removed_field_changed_default_and_narrowed_enum():
    module = _guard_module()
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    current = module._current_contracts()
    broken = deepcopy(current)
    broken["guanlan_search"]["properties"].pop("site")
    broken["guanlan_search"]["properties"]["limit"]["default"] = 20
    broken["guanlan_search"]["properties"]["profile"]["enum"].remove("hybrid")
    broken["guanlan_search"]["output_contract"]["core_json_fields"].remove("results[].url")

    errors = module.compatibility_errors(baseline, broken)

    assert "guanlan_search.site: request field removed" in errors
    assert "guanlan_search.limit: default changed 80 -> 20" in errors
    assert "guanlan_search.profile: enum values removed: hybrid" in errors
    assert "guanlan_search: core JSON output fields removed: results[].url" in errors


def test_v1_compatibility_guard_allows_optional_additive_fields_and_wider_bounds():
    module = _guard_module()
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    current = module._current_contracts()
    additive = deepcopy(current)
    additive["guanlan_search"]["properties"]["new_optional"] = {
        "type": "string",
        "default": "off",
    }
    additive["guanlan_search"]["properties"]["limit"]["maximum"] = 200

    assert module.compatibility_errors(baseline, additive) == []
