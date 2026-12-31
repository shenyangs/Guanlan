# -*- coding: utf-8 -*-
"""Regression contract for Guanlan's frozen 1.x agent tool surface."""

from guanlan.tool_registry import (
    V1_CORE_OUTPUT_FIELDS,
    V1_TOOL_SURFACE_SCHEMA_VERSION,
    V1_TOOL_SURFACE_STABILITY,
    list_agent_tools,
    mcp_output_contracts,
    v1_tool_surface_contract,
)

EXPECTED_V1_TOOL_SURFACE = {
    "guanlan_open": "experimental",
    "guanlan_find": "experimental",
    "guanlan_click": "experimental",
    "guanlan_images": "experimental",
    "guanlan_literature": "experimental",
    "guanlan_screenshot": "experimental",
    "guanlan_status": "stable",
    "guanlan_capabilities": "stable",
    "guanlan_agent": "stable",
    "guanlan_search": "stable",
    "guanlan_map": "experimental",
    "guanlan_stock": "stable",
    "guanlan_route": "stable",
    "guanlan_workflow": "stable",
    "guanlan_page_diagnose": "stable",
    "guanlan_browser_assist_plan": "stable",
    "guanlan_browser_assist_run": "experimental",
    "guanlan_recipe": "stable",
    "guanlan_read": "stable",
    "guanlan_research": "guarded",
    "guanlan_investigate": "guarded",
    "guanlan_compare": "stable",
    "guanlan_timeline": "stable",
    "guanlan_dossier": "stable",
    "guanlan_hotnews": "stable",
    "guanlan_pulse": "experimental",
    "guanlan_feeds": "stable",
    "guanlan_daily": "experimental",
    "guanlan_archive_search": "stable",
    "guanlan_archive_context": "stable",
    "guanlan_archive_verify": "stable",
}


def test_v1_tool_surface_names_and_stability_are_frozen():
    actual = {tool["name"]: tool["stability"] for tool in list_agent_tools()}

    assert V1_TOOL_SURFACE_STABILITY == EXPECTED_V1_TOOL_SURFACE
    assert actual == EXPECTED_V1_TOOL_SURFACE


def test_v1_tool_surface_contract_has_expected_counts_and_policy():
    contract = v1_tool_surface_contract()

    assert contract["schema_version"] == V1_TOOL_SURFACE_SCHEMA_VERSION
    assert contract["tool_count"] == 31
    assert contract["stable_count"] == 19
    assert contract["guarded_count"] == 2
    assert contract["experimental_count"] == 10

    tools = {tool["name"]: tool for tool in contract["tools"]}
    for name, stability in EXPECTED_V1_TOOL_SURFACE.items():
        policy = tools[name]["compatibility_policy"]
        assert policy["stability"] == stability
        assert policy["schema_version"] == V1_TOOL_SURFACE_SCHEMA_VERSION
        assert policy["backward_compatible_1x"] is (stability != "experimental")
        assert policy["additive_fields_only"] is (stability != "experimental")


def test_v1_mcp_contract_marks_guarded_as_compatible_and_experimental_as_unstable():
    contracts = mcp_output_contracts()

    assert set(contracts) == set(EXPECTED_V1_TOOL_SURFACE)
    assert contracts["guanlan_research"]["execution_boundary"] == "bounded_best_effort"
    assert contracts["guanlan_investigate"]["execution_boundary"] == "bounded_best_effort"
    for name in {"guanlan_map", "guanlan_browser_assist_run", "guanlan_pulse", "guanlan_daily"}:
        assert contracts[name]["execution_boundary"] == "experimental_no_compatibility_guarantee"


def test_v1_compatible_tools_publish_the_frozen_core_json_field_contract():
    contracts = mcp_output_contracts()

    assert set(V1_CORE_OUTPUT_FIELDS) == {
        name for name, stability in EXPECTED_V1_TOOL_SURFACE.items() if stability in {"stable", "guarded"}
    }
    for name, fields in V1_CORE_OUTPUT_FIELDS.items():
        assert contracts[name]["core_json_fields"] == list(fields)
