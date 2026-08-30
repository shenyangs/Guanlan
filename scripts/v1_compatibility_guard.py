#!/usr/bin/env python3
"""Block accidental narrowing of Guanlan's 0.10.10 -> 1.x tool contracts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from guanlan.tool_registry import (
    V1_COMPATIBLE_STABILITIES,
    V1_TOOL_SURFACE_STABILITY,
    mcp_output_contracts,
    mcp_projection_defaults,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = ROOT / "tests" / "fixtures" / "v1_compatibility_0.10.10.json"
SCHEMA_KEYS = ("type", "default", "enum", "minimum", "maximum", "minItems", "maxItems")


def _current_contracts() -> dict[str, dict[str, Any]]:
    projections = mcp_projection_defaults()
    outputs = mcp_output_contracts()
    current: dict[str, dict[str, Any]] = {}
    for name, stability in V1_TOOL_SURFACE_STABILITY.items():
        if stability not in V1_COMPATIBLE_STABILITIES:
            continue
        schema = projections[name]["request_schema"]
        properties: dict[str, dict[str, Any]] = {}
        for prop, details in schema.get("properties", {}).items():
            signature = {key: details[key] for key in SCHEMA_KEYS if key in details}
            item_type = details.get("items", {}).get("type")
            if item_type:
                signature["items_type"] = item_type
            properties[prop] = signature
        output = outputs[name]
        current[name] = {
            "stability": stability,
            "required": schema.get("required", []),
            "properties": properties,
            "output_contract": {
                "transport": output["transport"],
                "json_when_requested": output["json_when_requested"],
                "schema_versions": output["schema_versions"],
                "core_json_fields": output["core_json_fields"],
                "error_transport": output["error_transport"],
            },
        }
    return current


def compatibility_errors(
    baseline: dict[str, Any], current: dict[str, dict[str, Any]] | None = None
) -> list[str]:
    """Return every backward-incompatible difference from the frozen baseline."""

    current = current or _current_contracts()
    expected = baseline.get("tools", {})
    errors: list[str] = []

    missing_tools = sorted(set(expected) - set(current))
    if missing_tools:
        errors.append(f"missing compatible tools: {', '.join(missing_tools)}")

    unexpected_tools = sorted(set(current) - set(expected))
    if unexpected_tools:
        errors.append(
            "new stable/guarded tools require a deliberate baseline update: "
            + ", ".join(unexpected_tools)
        )

    for name in sorted(set(expected) & set(current)):
        old = expected[name]
        new = current[name]
        if old.get("stability") != new.get("stability"):
            errors.append(
                f"{name}: stability changed {old.get('stability')!r} -> {new.get('stability')!r}"
            )

        old_required = set(old.get("required", []))
        new_required = set(new.get("required", []))
        added_required = sorted(new_required - old_required)
        if added_required:
            errors.append(f"{name}: new required request fields: {', '.join(added_required)}")

        old_properties = old.get("properties", {})
        new_properties = new.get("properties", {})
        for prop, old_signature in old_properties.items():
            if prop not in new_properties:
                errors.append(f"{name}.{prop}: request field removed")
                continue
            new_signature = new_properties[prop]
            for key in ("type", "items_type"):
                if key in old_signature and old_signature[key] != new_signature.get(key):
                    errors.append(
                        f"{name}.{prop}: {key} changed {old_signature[key]!r} -> "
                        f"{new_signature.get(key)!r}"
                    )
            if "default" in old_signature and old_signature["default"] != new_signature.get("default"):
                errors.append(
                    f"{name}.{prop}: default changed {old_signature['default']!r} -> "
                    f"{new_signature.get('default')!r}"
                )
            if "enum" in old_signature:
                removed = sorted(set(old_signature["enum"]) - set(new_signature.get("enum", [])))
                if removed:
                    errors.append(f"{name}.{prop}: enum values removed: {', '.join(map(str, removed))}")
            for lower_key in ("minimum", "minItems"):
                if lower_key in old_signature:
                    new_value = new_signature.get(lower_key)
                    if new_value is None or new_value > old_signature[lower_key]:
                        errors.append(
                            f"{name}.{prop}: {lower_key} narrowed {old_signature[lower_key]!r} -> "
                            f"{new_value!r}"
                        )
            for upper_key in ("maximum", "maxItems"):
                if upper_key in old_signature:
                    new_value = new_signature.get(upper_key)
                    if new_value is None or new_value < old_signature[upper_key]:
                        errors.append(
                            f"{name}.{prop}: {upper_key} narrowed {old_signature[upper_key]!r} -> "
                            f"{new_value!r}"
                        )

        old_output = old.get("output_contract", {})
        new_output = new.get("output_contract", {})
        for key in ("transport", "json_when_requested", "error_transport"):
            if old_output.get(key) != new_output.get(key):
                errors.append(
                    f"{name}: output {key} changed {old_output.get(key)!r} -> {new_output.get(key)!r}"
                )
        removed_versions = sorted(
            set(old_output.get("schema_versions", []))
            - set(new_output.get("schema_versions", []))
        )
        if removed_versions:
            errors.append(
                f"{name}: output schema versions removed: {', '.join(removed_versions)}"
            )
        removed_core_fields = sorted(
            set(old_output.get("core_json_fields", []))
            - set(new_output.get("core_json_fields", []))
        )
        if removed_core_fields:
            errors.append(
                f"{name}: core JSON output fields removed: {', '.join(removed_core_fields)}"
            )

    return errors


def build_report(baseline_path: Path) -> dict[str, Any]:
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    errors = compatibility_errors(baseline)
    return {
        "schema_version": "guanlan_v1_compatibility_guard_v1",
        "status": "pass" if not errors else "fail",
        "baseline_version": baseline.get("baseline_version"),
        "baseline_tag": baseline.get("baseline_tag"),
        "baseline_commit": baseline.get("baseline_commit"),
        "compatible_tool_count": len(baseline.get("tools", {})),
        "errors": errors,
        "boundary": (
            "Checks stable/guarded request acceptance, request defaults/bounds, MCP text transport, "
            "documented core JSON fields, and declared versioned output contracts. Experimental tools "
            "are intentionally excluded."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = build_report(args.baseline)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"v1 compatibility guard: {report['status']} "
            f"({report['compatible_tool_count']} tools, baseline {report['baseline_tag']})"
        )
        for error in report["errors"]:
            print(f"- {error}")
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
