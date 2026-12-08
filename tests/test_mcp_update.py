"""Exercise version checks and confirmation through the MCP wire contract."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import ElicitResult

from guanlan.integrations import mcp_server, mcp_update
from guanlan.update_check import UpdateInfo


@pytest.fixture
def newer_release(monkeypatch):
    monkeypatch.setenv("GUANLAN_UPDATE_CHECK", "1")
    monkeypatch.setattr(mcp_update, "__version__", "0.10.17")
    monkeypatch.setattr(mcp_update, "latest_pypi_json_version", lambda _timeout: "0.10.18")
    monkeypatch.setattr(mcp_update, "cached_update_info", lambda current, **kwargs: UpdateInfo(current, "0.10.18"))
    installation = mcp_update.Installation(
        "uv", Path("/tools/uv"), Path("/tools/bin/guanlan-mcp"), Path("/tools/guanlan/bin/python")
    )
    monkeypatch.setattr(mcp_update, "current_installation", lambda: installation)
    installed = []

    def install(target, version):
        installed.append((target, version))
        return "restart_required", "请重新连接"

    monkeypatch.setattr(mcp_update, "install_confirmed", install)
    return installation, installed


def test_update_reminder_and_check_do_not_install(newer_release, monkeypatch):
    _installation, installed = newer_release
    monkeypatch.setattr(mcp_server, "_run_tool", lambda _name, _arguments: {"existing": True})

    async def scenario():
        notified = asyncio.Event()
        notices = []

        async def log(params):
            notices.append(params)
            notified.set()

        async with create_connected_server_and_client_session(
            mcp_server.create_server("compact"), logging_callback=log
        ) as client:
            tools = (await client.list_tools()).tools
            assert len(tools) == 7
            update_tool = next(tool for tool in tools if tool.name == "guanlan_update")
            assert not update_tool.annotations.readOnlyHint
            assert "guanlan_update" not in {item["name"] for item in mcp_server._tool_definitions("compact")}
            await asyncio.wait_for(notified.wait(), 3)
            assert notices[0].data["latest_version"] == "0.10.18"
            assert notices[0].logger == "guanlan.update"
            await client.list_tools()
            capabilities = await client.call_tool("guanlan_capabilities", {})
            assert "v0.10.18" in capabilities.content[1].text
            assert len(notices) == 1

            check = await client.call_tool("guanlan_update", {})
            assert check.structuredContent["status"] == "update_available"
            assert check.structuredContent["can_install"] is False
            assert check.structuredContent["latest_version"] == "0.10.18"
            unavailable = await client.call_tool("guanlan_update", {"action": "install"})
            assert unavailable.structuredContent["status"] == "confirmation_unavailable"
            bypass = await client.call_tool("guanlan_update", {"action": "install", "confirm": True})
            assert bypass.isError

    asyncio.run(scenario())
    assert installed == []


@pytest.mark.parametrize(
    ("action", "content", "expected"),
    [
        ("decline", None, "cancelled"),
        ("cancel", None, "cancelled"),
        ("accept", {"confirm": False}, "cancelled"),
        ("accept", {"confirm": True}, "restart_required"),
    ],
)
def test_install_requires_client_acceptance(newer_release, action, content, expected):
    installation, installed = newer_release
    confirmations = []

    async def confirm(_context, params):
        confirmations.append(params)
        assert "0.10.17" in params.message
        assert "0.10.18" in params.message
        assert str(installation.launcher) in params.message
        return ElicitResult(action=action, content=content)

    async def scenario():
        async with create_connected_server_and_client_session(
            mcp_server.create_server(), elicitation_callback=confirm
        ) as client:
            check = await client.call_tool("guanlan_update", {"action": "check"})
            assert check.structuredContent["can_install"] is True
            assert confirmations == []
            result = await client.call_tool("guanlan_update", {"action": "install"})
            assert result.structuredContent["status"] == expected
            assert result.structuredContent.get("restart_required", False) is (expected == "restart_required")

    asyncio.run(scenario())
    assert len(confirmations) == 1
    assert installed == ([(installation, "0.10.18")] if expected == "restart_required" else [])


def test_reinstall_installs_the_confirmed_version_from_pypi(tmp_path, monkeypatch):
    runs = []
    installation = mcp_update.Installation(
        "uv", Path("/tools/uv"), Path("/tools/guanlan-mcp"), Path("/tools/python"),
        ("cookies",), (("UV_TOOL_DIR", str(tmp_path)),), "3.12",
    )

    def run(argv, env):
        assert env["UV_TOOL_DIR"] == str(tmp_path)
        assert Path(argv[argv.index("--constraints") + 1]).read_text(encoding="utf-8") == "guanlan==0.10.18\n"
        runs.append(argv)

    monkeypatch.setattr(mcp_update, "_run", run)
    monkeypatch.setenv("UV_INDEX", "https://example.test/simple")
    env = mcp_update._installer_env(installation)
    assert "UV_INDEX" not in env
    mcp_update._reinstall(installation, "0.10.18", env)
    assert len(runs) == 1
    assert runs[0][1:3] == ["tool", "install"]
    assert runs[0][runs[0].index("--default-index") + 1] == "https://pypi.org/simple"
    assert runs[0][-1] == "guanlan[cookies,mcp]"


@pytest.mark.parametrize("force_arg", [[], ["--force-reinstall"]])
def test_pipx_recognizes_receipt_written_by_its_reinstall(tmp_path, monkeypatch, force_arg):
    monkeypatch.setattr(mcp_update.shutil, "which", lambda _tool: "/tools/pipx")
    prefix = tmp_path / "pipx" / "venvs" / "guanlan"
    (prefix / "bin").mkdir(parents=True)
    bin_dir = tmp_path / "user-bin"
    bin_dir.mkdir()
    (prefix / "bin" / "guanlan-mcp").touch()
    launcher = bin_dir / "guanlan-mcp"
    launcher.symlink_to(prefix / "bin" / "guanlan-mcp")
    receipt = prefix / "pipx_metadata.json"
    package = {
        "package": "guanlan", "package_or_url": "guanlan[mcp]==0.10.18",
        "apps": ["guanlan-mcp"], "pip_args": [*force_arg, "--index-url", mcp_update.PYPI_INDEX],
    }
    receipt.write_text(json.dumps({"main_package": package}))
    installation = mcp_update._pipx_installation(prefix, launcher, receipt)
    assert installation.manager == "pipx"
    assert dict(installation.environment)["PIPX_BIN_DIR"] == str(bin_dir)
    runs = []
    monkeypatch.setattr(mcp_update, "_run", lambda argv, _env: runs.append(argv))
    mcp_update._reinstall(installation, "0.10.19", {})
    assert runs == [[
        "/tools/pipx", "install", "--force", "--python", installation.python_selector,
        "--index-url", mcp_update.PYPI_INDEX, "guanlan[mcp]==0.10.19",
    ]]

    for field, value in (("lock_file", "pylock.toml"), ("preinstall_packages", ["helper"])):
        receipt.write_text(json.dumps({"main_package": {**package, field: value}}))
        assert mcp_update._pipx_installation(prefix, launcher, receipt) is None

    package["pip_args"][-1] = "https://example.test/simple"
    receipt.write_text(json.dumps({"main_package": package}))
    assert mcp_update._pipx_installation(prefix, launcher, receipt) is None
