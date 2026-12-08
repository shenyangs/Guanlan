"""Version notices and user-confirmed upgrades for local stdio MCP."""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from mcp.types import CallToolResult, TextContent

from guanlan import __version__
from guanlan.update_check import (
    UPDATE_CHECK_FAILURE_TTL_SECONDS,
    cached_update_info,
    is_newer_version,
    latest_pypi_json_version,
    update_checks_enabled,
)

TOOL_NAME = "guanlan_update"
TOOL = {
    "name": TOOL_NAME,
    "description": (
        "Check the stable Guanlan release (action=check). Use action=install only when the user asks "
        "to upgrade this local MCP installation. Installation requires explicit confirmation in the MCP client. "
        "Reconnect the MCP server after an upgrade."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {"action": {"type": "string", "enum": ["check", "install"], "default": "check"}},
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
}
GUIDE = "https://github.com/shenyangs/Guanlan/blob/main/docs/update.md"
PYPI_INDEX = "https://pypi.org/simple"
STABLE_VERSION = re.compile(r"\d+\.\d+\.\d+", re.ASCII)
MCP_UPDATE_CHECK_TIMEOUT_SECONDS = 12.0
MCP_UPDATE_CACHE_TTL_SECONDS = 60 * 60
VERIFY_MCP = (
    "from importlib.metadata import version; "
    "from guanlan import __version__; from guanlan.integrations.mcp_server import HAS_MCP; "
    "assert HAS_MCP and __version__ == version('guanlan'); print(__version__)"
)


@dataclass(frozen=True)
class Installation:
    manager: str
    executable: Path
    launcher: Path
    python: Path
    extras: tuple[str, ...] = ()
    environment: tuple[tuple[str, str], ...] = ()
    python_selector: str = ""

    @property
    def requirement(self) -> str:
        return f"guanlan[{','.join(sorted({'mcp', *self.extras}))}]"


def _uv_installation(prefix: Path, launcher: Path, receipt: Path) -> Installation | None:
    if sys.version_info >= (3, 11):
        import tomllib
    else:
        import tomli as tomllib

    executable = shutil.which("uv")
    tool = tomllib.loads(receipt.read_text(encoding="utf-8"))["tool"]
    requirements = tool.get("requirements", [])
    if not executable or prefix.name != "guanlan" or len(requirements) != 1:
        return None
    requirement = requirements[0]
    if requirement.get("name") != "guanlan" or requirement.keys() - {"name", "extras", "specifier"}:
        return None
    constraints = tool.get("constraints", [])
    if constraints and (len(constraints) != 1 or constraints[0].get("name") != "guanlan"):
        return None
    if tool.get("overrides") or tool.get("build-constraints"):
        return None
    paths = {item["name"]: Path(item["install-path"]) for item in tool["entrypoints"]}
    link = paths["guanlan-mcp"]
    if link.resolve() != launcher.resolve() or any(
        path.parent != link.parent or path.resolve() != (prefix / "bin" / name).resolve()
        for name, path in paths.items()
    ):
        return None
    return Installation(
        "uv", Path(executable), launcher, Path(sys.executable), tuple(requirement.get("extras", ())),
        (("UV_TOOL_DIR", str(prefix.parent)), ("UV_TOOL_BIN_DIR", str(link.parent))),
        tool.get("python") or str(getattr(sys, "_base_executable", sys.executable)),
    )


def _pipx_installation(prefix: Path, launcher: Path, receipt: Path) -> Installation | None:
    executable = shutil.which("pipx")
    data = json.loads(receipt.read_text(encoding="utf-8"))
    package = data["main_package"]
    spec = re.fullmatch(r"guanlan(?:\[([\w,-]+)\])?(?:==\d+\.\d+\.\d+)?", package["package_or_url"])
    pip_args = [arg for arg in package.get("pip_args", []) if arg != "--force-reinstall"]
    if (
        not executable or prefix.name != "guanlan" or prefix.parent.name != "venvs"
        or package["package"] != "guanlan" or not spec or package.get("suffix")
        or package.get("lock_file") or package.get("preinstall_packages")
        or package.get("pinned") or data.get("injected_packages") or data.get("venv_args")
        or package.get("include_dependencies") or pip_args not in ([], ["--index-url", PYPI_INDEX])
    ):
        return None
    bin_dir = launcher.parent
    if bin_dir == prefix / "bin":
        bin_dir = Path(os.environ.get("PIPX_BIN_DIR") or Path.home() / ".local" / "bin").expanduser().absolute()
    for app in package["apps"]:
        link = bin_dir / app
        if os.path.lexists(link) and link.resolve() != (prefix / "bin" / app).resolve():
            return None
    return Installation(
        "pipx", Path(executable), launcher, Path(sys.executable),
        tuple(spec[1].split(",")) if spec[1] else (),
        (("PIPX_HOME", str(prefix.parent.parent)), ("PIPX_BIN_DIR", str(bin_dir))),
        str(getattr(sys, "_base_executable", sys.executable)),
    )


def current_installation() -> Installation | None:
    """Identify the environment running this server before touching a package manager."""
    if os.name != "posix" or sys.prefix == sys.base_prefix:
        return None
    prefix = Path(sys.prefix).resolve()
    launcher = Path(sys.argv[0]).absolute()
    if launcher.name != "guanlan-mcp":
        return None
    try:
        distribution = metadata.distribution("guanlan")
        if not distribution.locate_file("").resolve().is_relative_to(prefix):
            return None
        if (prefix.parent / "INSTALL_RECEIPT.json").is_file():
            return None
        if launcher.resolve() != prefix / "bin" / "guanlan-mcp":
            return None
        if distribution.read_text("direct_url.json") is not None:
            return None
        uv_receipt = prefix / "uv-receipt.toml"
        if uv_receipt.is_file():
            return _uv_installation(prefix, launcher, uv_receipt)
        pipx_receipt = prefix / "pipx_metadata.json"
        if pipx_receipt.is_file():
            return _pipx_installation(prefix, launcher, pipx_receipt)
        cfg = (prefix / "pyvenv.cfg").read_text(encoding="utf-8")
        if "include-system-site-packages = false" not in cfg or any(
            part.startswith("archive-v") for part in prefix.parts
        ):
            return None
        if metadata.distribution("pip").locate_file("").resolve().is_relative_to(prefix):
            return Installation("pip (venv)", Path(sys.executable), launcher, Path(sys.executable))
    except (ImportError, OSError, KeyError, TypeError, ValueError):
        return None
    return None


def _installer_env(installation: Installation) -> dict[str, str]:
    environment = {
        name: value for name, value in os.environ.items()
        if not name.startswith(("UV_", "PIP_", "PIPX_", "PYTHON"))
    }
    environment.update(installation.environment)
    environment["PIP_CONFIG_FILE"] = os.devnull
    return environment


def _run(argv: list[str], env: dict[str, str], timeout: int = 240) -> str:
    completed = subprocess.run(
        argv, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        timeout=timeout, check=True,
    )
    return completed.stdout.strip()


def _installed_version(installation: Installation, env: dict[str, str]) -> str:
    return _run([str(installation.python), "-I", "-c", VERIFY_MCP], env, timeout=15)


def _reinstall(installation: Installation, version: str, env: dict[str, str]) -> None:
    executable = str(installation.executable)
    pinned = f"{installation.requirement}=={version}"
    if installation.manager == "uv":
        with tempfile.TemporaryDirectory(prefix="guanlan-update-") as temp:
            constraint = Path(temp) / "constraints.txt"
            constraint.write_text(f"guanlan=={version}\n", encoding="utf-8")
            _run([
                executable, "tool", "install", "--force", "--upgrade", "--refresh",
                "--no-config", "--no-sources", "--default-index", PYPI_INDEX,
                "--python", installation.python_selector, "--constraints", str(constraint), installation.requirement,
            ], env)
    elif installation.manager == "pipx":
        _run([
            executable, "install", "--force", "--python", installation.python_selector,
            "--index-url", PYPI_INDEX, pinned,
        ], env)
    else:
        _run([
            executable, "-I", "-m", "pip", "install", "--force-reinstall", "--upgrade",
            "--no-user", "--index-url", PYPI_INDEX, pinned,
        ], env)


def install_confirmed(installation: Installation, version: str) -> tuple[str, str]:
    """Run a fixed installer plan under a per-user lock and verify the same entry point."""
    import fcntl

    try:
        lock = Path.home() / ".guanlan" / "cache" / "mcp-update.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        with lock.open("a", encoding="utf-8") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return "busy", "另一个观澜 MCP 正在升级。稍后重新连接并检查版本。"
            env = _installer_env(installation)
            installed = _installed_version(installation, env)
            if not STABLE_VERSION.fullmatch(installed):
                return "verification_failed", "无法核对当前安装版本，请按更新指南检查。"
            if not is_newer_version(version, installed):
                return "restart_required", f"磁盘上的观澜已是 v{installed}，请重新连接观澜 MCP。"
            if current_installation() != installation:
                return "installation_changed", "当前 MCP 的安装入口已变化，请重新连接后再检查。"
            _reinstall(installation, version, env)
            if _installed_version(installation, env) != version or not installation.launcher.is_file():
                return "verification_failed", "安装后未能验证预期版本和 MCP 入口，请按更新指南检查。"
            _run([str(installation.launcher), "--help"], env, timeout=15)
            return "restart_required", f"观澜已安装 v{version}。请在客户端重新连接观澜 MCP，或重启客户端以加载新版。"
    except subprocess.TimeoutExpired:
        return "install_failed", "安装超时，请按更新指南检查当前版本与安装入口。"
    except (OSError, ValueError, KeyError, IndexError, subprocess.CalledProcessError):
        return "install_failed", "安装或校验未完成，请按更新指南检查当前版本与安装入口。"


def _response(status: str, message: str, **details) -> CallToolResult:
    result = {"status": status, "current_version": __version__, "message": message, "update_guide": GUIDE, **details}
    if "更新指南" in message:
        message = message.replace("更新指南", f"[更新指南]({GUIDE})")
    return CallToolResult(content=[TextContent(type="text", text=message)], structuredContent=result)


async def run_update(context, action: str) -> CallToolResult:
    if not update_checks_enabled():
        return _response("disabled", "版本检查已关闭。可按更新指南手动升级。")
    latest = await asyncio.to_thread(latest_pypi_json_version, MCP_UPDATE_CHECK_TIMEOUT_SECONDS)
    if not latest or not STABLE_VERSION.fullmatch(latest):
        return _response("unavailable", "暂时无法从 PyPI 核对最新稳定版，请稍后重试。")
    details = {"latest_version": latest}
    if not is_newer_version(latest, __version__):
        return _response("up_to_date", f"当前 MCP 为 v{__version__}，PyPI 最新稳定版为 v{latest}。", **details)

    installation = await asyncio.to_thread(current_installation)
    params = context.session.client_params
    elicitation = params.capabilities.elicitation if params else None
    supports_form = elicitation is not None and (elicitation.form is not None or elicitation.url is None)
    details.update(manager=installation.manager if installation else None, can_install=bool(installation and supports_form))
    message = f"观澜 MCP 当前为 v{__version__}，最新稳定版为 v{latest}。"
    if action != "install":
        hint = "您可以发起升级并在客户端确认。" if details["can_install"] else "可按更新指南手动升级。"
        return _response("update_available", f"{message}{hint}", **details)
    if not installation:
        return _response("manual_install_required", f"{message}请通过当前安装渠道手动更新。", **details)
    if not supports_form:
        return _response("confirmation_unavailable", f"{message}当前 MCP 客户端无法显示确认表单，请按更新指南手动升级。", **details)

    try:
        answer = await asyncio.wait_for(context.session.elicit_form(
            f"{message}是否用 {installation.manager} 重新安装 v{latest}？"
            f"当前入口为 {installation.launcher}。完成后需要重新连接观澜 MCP。",
            {"type": "object", "properties": {"confirm": {"type": "boolean", "title": "确认升级"}}, "required": ["confirm"]},
            related_request_id=context.request_id,
        ), timeout=180)
    except Exception:
        return _response("confirmation_unavailable", "未收到客户端确认。可重试或按更新指南手动升级。", **details)
    if answer.action != "accept" or (answer.content or {}).get("confirm") is not True:
        return _response("cancelled", "已取消升级。", **details)

    status, message = await asyncio.to_thread(install_confirmed, installation, latest)
    return _response(status, message, restart_required=status == "restart_required", **details)


class UpdateReminder:
    """Send a best-effort MCP notice away from foreground research requests."""

    def __init__(self) -> None:
        self.next_check = 0.0
        self.last_version = ""
        self.logging_level = "notice"
        self.message = ""

    def schedule(self, context, background_tasks: set[asyncio.Task]) -> None:
        now = time.monotonic()
        if now < self.next_check or not update_checks_enabled():
            return
        self.next_check = now + UPDATE_CHECK_FAILURE_TTL_SECONDS
        task = asyncio.create_task(self._notify(context.session))
        background_tasks.add(task)
        task.add_done_callback(background_tasks.discard)

    async def _notify(self, session) -> None:
        try:
            info = await asyncio.to_thread(
                cached_update_info, __version__,
                timeout=MCP_UPDATE_CHECK_TIMEOUT_SECONDS, ttl_seconds=MCP_UPDATE_CACHE_TTL_SECONDS,
            )
            if not info or not STABLE_VERSION.fullmatch(info.latest) or self.last_version == info.latest:
                return
            self.message = f"观澜 MCP 可从 v{__version__} 升至 v{info.latest}。可使用 {TOOL_NAME} 检查或发起确认升级。"
            self.last_version = info.latest
            if self.logging_level in {"debug", "info", "notice"}:
                await session.send_log_message(
                    "notice",
                    {"message": self.message, "current_version": __version__, "latest_version": info.latest,
                     "tool": TOOL_NAME, "update_guide": GUIDE},
                    logger="guanlan.update",
                )
        except Exception:
            # Version checks are optional and the client may have already disconnected.
            return
