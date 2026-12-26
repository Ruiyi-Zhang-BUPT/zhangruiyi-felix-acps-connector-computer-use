"""ACPs-native connector: PilotDeck Computer Use through the cua-driver CLI.

A direct ACPs-native rewrite of PilotDeck's cua-driver computer-use
integration.  The connector talks to the native **cua-driver** executable
(https://github.com/trycua/cua) over its command-line interface only:

* ``cua-driver status`` - read-only daemon status;
* ``cua-driver call <tool> <json>`` - invoke a driver tool such as
  ``get_accessibility_tree``, ``list_apps`` or ``get_desktop_state``.

No protocol server, SDK, port or old-style tool configuration of its own is
used: the shared runtime imports this module in-process and calls
``CONNECTOR.invoke``.  The connector never starts the driver daemon, never
grants permissions and never changes desktop state.

Environment (read on each invocation, never accepted as payload fields):

* ``CUA_DRIVER_BIN`` - cua-driver executable (default ``cua-driver`` on
  ``PATH``).  On macOS the PilotDeck bundle path is typically
  ``.../resources/cua-driver/PilotDeck Computer Use.app/Contents/MacOS/cua-driver``.
* ``CUA_DRIVER_SOCKET`` - optional daemon socket path; appended as
  ``--socket <path>`` to ``status`` and ``call``.
* ``CUA_DRIVER_TIMEOUT_SECONDS`` - per-invocation timeout, default 60 (max 600).
* ``CUA_DRIVER_OUTPUT_DIR`` - where desktop screenshots are written (default
  ``<tempdir>/acps-connector-computer-use``).

Missing executable, timeout, or a driver that reports the daemon is not
running raise ``ConnectorUnavailableError`` (the runtime surfaces
``CAPABILITY_UNAVAILABLE``).  ``status`` is the one read-only capability that
distinguishes "binary present, daemon not running" in its result.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

CONNECTOR_ID = "pilotdeck.computer-use"
VERSION = "0.1.0"

STATUS_CAPABILITY = "pilotdeck.computer-use.status"
LIST_APPS_CAPABILITY = "pilotdeck.computer-use.list_apps"
TREE_CAPABILITY = "pilotdeck.computer-use.get_accessibility_tree"
DESKTOP_CAPABILITY = "pilotdeck.computer-use.get_desktop_state"

DEFAULT_TIMEOUT_SECONDS = 60.0
MAX_TIMEOUT_SECONDS = 600.0
_PURPOSES = ["tool-invocation", "desktop-automation"]

CAPABILITIES: list[dict[str, Any]] = [
    {
        "id": STATUS_CAPABILITY,
        "title": "cua-driver 状态",
        "description": (
            "报告本地 cua-driver 可执行文件与守护进程状态（只读 status 子命令）；"
            "不启动后台服务、不修改权限。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "allowed_purposes": list(_PURPOSES),
        "max_data_class": "internal",
        "allow_raw_sensitive": False,
        "retention_days": 30,
    },
    {
        "id": LIST_APPS_CAPABILITY,
        "title": "列出桌面应用",
        "description": (
            "通过本地 cua-driver 只读列出当前运行与已安装的桌面应用（list_apps）。"
            "需要已运行的守护进程。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "allowed_purposes": list(_PURPOSES),
        "max_data_class": "sensitive_personal",
        "allow_raw_sensitive": False,
        "retention_days": 7,
    },
    {
        "id": TREE_CAPABILITY,
        "title": "桌面无障碍树快照",
        "description": (
            "通过本地 cua-driver 读取桌面顶层应用与可见窗口的无障碍树快照"
            "（get_accessibility_tree，只读）。需要已运行的守护进程与已授予的无障碍权限。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "allowed_purposes": list(_PURPOSES),
        "max_data_class": "sensitive_personal",
        "allow_raw_sensitive": False,
        "retention_days": 7,
    },
    {
        "id": DESKTOP_CAPABILITY,
        "title": "桌面状态截图",
        "description": (
            "通过本地 cua-driver 捕获当前桌面状态：截图写入本地 PNG 并返回路径、字节数与"
            "驱动 JSON 响应（get_desktop_state）。需要已运行的守护进程与屏幕录制权限。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "allowed_purposes": list(_PURPOSES),
        "max_data_class": "sensitive_personal",
        "allow_raw_sensitive": False,
        "retention_days": 1,
    },
]

_CAPABILITY_IDS = frozenset(item["id"] for item in CAPABILITIES)


class ConnectorError(RuntimeError):
    """A cua-driver call could not complete; the runtime records it and fails closed."""


class ConnectorInputError(ConnectorError, ValueError):
    """The payload or capability id violates the declared contract."""


class ConnectorUnavailableError(ConnectorError):
    """The cua-driver executable/daemon is missing or unreachable."""

    code = "CAPABILITY_UNAVAILABLE"

    def __init__(self, message: str) -> None:
        super().__init__(f"CAPABILITY_UNAVAILABLE: {message}")


# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------


def _tail(text: str, limit: int = 2000) -> str:
    return text.strip()[-limit:]


def _driver_bin() -> str:
    configured = os.environ.get("CUA_DRIVER_BIN", "").strip() or "cua-driver"
    resolved = shutil.which(configured)
    if resolved is None:
        raise ConnectorUnavailableError(
            f"cua-driver executable {configured!r} was not found; install cua-driver or set CUA_DRIVER_BIN"
        )
    return resolved


def _timeout_seconds() -> float:
    raw = os.environ.get("CUA_DRIVER_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConnectorUnavailableError(
            "CUA_DRIVER_TIMEOUT_SECONDS must be a positive number"
        ) from exc
    if not 0 < value <= MAX_TIMEOUT_SECONDS:
        raise ConnectorUnavailableError(
            f"CUA_DRIVER_TIMEOUT_SECONDS must be between 0 and {MAX_TIMEOUT_SECONDS:g}"
        )
    return value


def _output_dir() -> Path:
    raw = os.environ.get("CUA_DRIVER_OUTPUT_DIR", "").strip()
    directory = (
        Path(raw).expanduser()
        if raw
        else Path(tempfile.gettempdir()) / "acps-connector-computer-use"
    )
    try:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError as exc:
        raise ConnectorUnavailableError(
            f"cua-driver output directory is not writable: {directory}"
        ) from exc
    if not directory.is_dir():
        raise ConnectorUnavailableError(
            f"cua-driver output directory is not a directory: {directory}"
        )
    return directory


def _validate_payload(payload: Any) -> None:
    if not isinstance(payload, dict):
        raise ConnectorInputError("payload must be a JSON object")
    unknown = sorted(set(payload))
    if unknown:
        raise ConnectorInputError(f"unknown field(s): {', '.join(unknown)}")


# ---------------------------------------------------------------------------
# Subprocess seam
# ---------------------------------------------------------------------------


def _run_driver(binary: str, args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
    argv = [binary, *args]
    socket_path = os.environ.get("CUA_DRIVER_SOCKET", "").strip()
    if socket_path:
        argv.extend(["--socket", socket_path])
    try:
        return subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise ConnectorUnavailableError(
            f"cua-driver did not finish within {timeout:g}s"
        ) from exc
    except OSError as exc:
        raise ConnectorUnavailableError(
            f"cua-driver could not be started ({type(exc).__name__})"
        ) from exc


def _parse_json_output(text: str) -> Any:
    stripped = text.strip()
    if not stripped:
        return None
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    start = stripped.find("{")
    end = stripped.rfind("}")
    if 0 <= start < end:
        try:
            return json.loads(stripped[start : end + 1])
        except json.JSONDecodeError:
            return None
    return None


def _raise_for_failed_call(completed: subprocess.CompletedProcess[str], tool: str) -> None:
    combined = f"{completed.stdout}\n{completed.stderr}"
    if "daemon is not running" in combined:
        raise ConnectorUnavailableError(
            "cua-driver daemon is not running; start the local driver service and retry"
        )
    detail = _tail(completed.stderr) or _tail(completed.stdout) or "no diagnostic output"
    raise ConnectorError(
        f"cua-driver {tool} failed (exit {completed.returncode}): {detail}"
    )


def _call_tool(binary: str, tool: str, timeout: float) -> dict[str, Any]:
    completed = _run_driver(binary, ["call", tool, "{}"], timeout)
    if completed.returncode != 0:
        _raise_for_failed_call(completed, tool)
    payload = _parse_json_output(completed.stdout)
    if payload is None:
        raise ConnectorError(f"cua-driver {tool} returned no JSON result")
    return {"tool": tool, "result": payload}


def _status(binary: str, timeout: float) -> dict[str, Any]:
    completed = _run_driver(binary, ["status"], timeout)
    combined = "\n".join(
        part for part in (completed.stdout, completed.stderr) if part
    ).strip()
    lowered = combined.lower()
    if completed.returncode == 0 and re.search(r"daemon is running", combined):
        running = True
    elif "daemon is not running" in lowered:
        running = False
    else:
        detail = _tail(combined) or "no diagnostic output"
        raise ConnectorError(
            f"cua-driver status failed (exit {completed.returncode}): {detail}"
        )
    return {
        "available": True,
        "daemon_running": running,
        "binary": binary,
        "detail": _tail(combined, 1000),
    }


def _desktop_state(binary: str, timeout: float) -> dict[str, Any]:
    directory = _output_dir()
    screenshot = directory / f"desktop-{uuid.uuid4().hex}.png"
    try:
        completed = _run_driver(
            binary,
            [
                "call",
                "get_desktop_state",
                "{}",
                "--screenshot-out-file",
                str(screenshot),
            ],
            timeout,
        )
        if completed.returncode != 0:
            _raise_for_failed_call(completed, "get_desktop_state")
        payload = _parse_json_output(completed.stdout)
        if payload is None:
            raise ConnectorError("cua-driver get_desktop_state returned no JSON result")
        try:
            size = screenshot.stat().st_size
        except OSError:
            size = 0
        if not screenshot.is_file() or size == 0:
            raise ConnectorError(
                "cua-driver get_desktop_state did not write a desktop screenshot file"
            )
        return {
            "tool": "get_desktop_state",
            "result": payload,
            "screenshot_path": str(screenshot),
            "screenshot_bytes": size,
        }
    except BaseException:
        screenshot.unlink(missing_ok=True)
        raise


class Connector:
    """The ACPs connector object referenced by the manifest entrypoint."""

    connector_id = CONNECTOR_ID
    version = VERSION

    def capabilities(self) -> list[dict[str, Any]]:
        """Return a defensive copy of the declared capabilities."""
        return copy.deepcopy(CAPABILITIES)

    def invoke(self, capability_id: str, payload: dict) -> dict[str, Any]:
        """Run one read-only cua-driver operation through its native CLI."""
        if capability_id not in _CAPABILITY_IDS:
            raise ConnectorInputError(f"unknown capability: {capability_id!r}")
        _validate_payload(payload)
        binary = _driver_bin()
        timeout = _timeout_seconds()
        if capability_id == STATUS_CAPABILITY:
            return _status(binary, timeout)
        if capability_id == LIST_APPS_CAPABILITY:
            return _call_tool(binary, "list_apps", timeout)
        if capability_id == TREE_CAPABILITY:
            return _call_tool(binary, "get_accessibility_tree", timeout)
        return _desktop_state(binary, timeout)


CONNECTOR = Connector()
