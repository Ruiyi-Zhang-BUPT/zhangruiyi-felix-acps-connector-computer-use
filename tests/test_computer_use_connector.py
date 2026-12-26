"""Behavioral tests for the ACPs-native PilotDeck computer-use connector.

The real ``cua-driver`` executable is replaced by a fake CLI script at the
subprocess boundary.  These tests do not touch the desktop, do not start the
daemon and do not grant permissions.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import acps_connector_computer_use as connector_module
from acps_connector_computer_use import (
    CONNECTOR,
    ConnectorError,
    ConnectorInputError,
    ConnectorUnavailableError,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((REPO_ROOT / "acps-connector.json").read_text(encoding="utf-8"))
STATUS = "pilotdeck.computer-use.status"
LIST_APPS = "pilotdeck.computer-use.list_apps"
TREE = "pilotdeck.computer-use.get_accessibility_tree"
DESKTOP = "pilotdeck.computer-use.get_desktop_state"
ALL_IDS = [STATUS, LIST_APPS, TREE, DESKTOP]


def _log(cua_env) -> list[list[str]]:
    if not cua_env.log.exists():
        return []
    return [
        json.loads(line)["argv"]
        for line in cua_env.log.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_manifest_and_connector_capabilities_are_identical():
    declared = CONNECTOR.capabilities()
    assert declared == MANIFEST["capabilities"]
    assert [item["id"] for item in declared] == ALL_IDS
    for item in declared:
        assert item["id"].startswith("pilotdeck.computer-use.")
        assert len(item["allowed_purposes"]) >= 2
        assert item["input_schema"]["type"] == "object"
        assert item["allow_raw_sensitive"] is False
    assert MANIFEST["connector_id"] == "pilotdeck.computer-use"
    assert MANIFEST["entrypoint"] == "acps_connector_computer_use:CONNECTOR"
    assert set(MANIFEST) == {
        "schema",
        "api_version",
        "connector_id",
        "version",
        "entrypoint",
        "provider_aic",
        "capabilities",
    }


def test_capabilities_returns_a_defensive_copy():
    first = CONNECTOR.capabilities()
    first[0]["id"] = "mutated"
    assert CONNECTOR.capabilities()[0]["id"] == STATUS


def test_status_reports_a_running_daemon(cua_env):
    result = CONNECTOR.invoke(STATUS, {})
    assert result["available"] is True
    assert result["daemon_running"] is True
    assert result["binary"] == str(cua_env.binary)
    assert "daemon is running" in result["detail"]
    assert _log(cua_env) == [["status"]]


def test_status_reports_a_stopped_daemon_without_raising(cua_env, monkeypatch):
    monkeypatch.setenv("FAKE_CUA_MODE", "stopped")
    result = CONNECTOR.invoke(STATUS, {})
    assert result["available"] is True
    assert result["daemon_running"] is False
    assert "not running" in result["detail"]


def test_status_with_unexpected_output_is_a_connector_error(cua_env, monkeypatch):
    monkeypatch.setenv("FAKE_CUA_MODE", "broken")
    with pytest.raises(ConnectorError) as excinfo:
        CONNECTOR.invoke(STATUS, {})
    assert not isinstance(excinfo.value, ConnectorUnavailableError)
    assert "status failed" in str(excinfo.value)


def test_get_accessibility_tree_returns_the_driver_payload(cua_env):
    result = CONNECTOR.invoke(TREE, {})
    assert result["tool"] == "get_accessibility_tree"
    assert result["result"]["apps"][0]["name"] == "Finder"
    assert result["result"]["windows"][0]["title"] == "Desktop"
    assert _log(cua_env) == [["call", "get_accessibility_tree", "{}"]]


def test_list_apps_returns_the_driver_payload(cua_env):
    result = CONNECTOR.invoke(LIST_APPS, {})
    assert result["tool"] == "list_apps"
    assert result["result"]["apps"] == ["Finder", "Safari"]


def test_get_desktop_state_writes_a_local_screenshot(cua_env):
    result = CONNECTOR.invoke(DESKTOP, {})
    assert result["tool"] == "get_desktop_state"
    assert result["result"]["display"]["width"] == 1440
    screenshot = Path(result["screenshot_path"])
    assert screenshot.is_file()
    assert screenshot.parent == cua_env.output.resolve() or screenshot.parent == cua_env.output
    assert screenshot.read_bytes().startswith(b"\x89PNG")
    assert result["screenshot_bytes"] == screenshot.stat().st_size
    argv = _log(cua_env)[0]
    assert argv[:3] == ["call", "get_desktop_state", "{}"]
    assert "--screenshot-out-file" in argv
    assert argv[argv.index("--screenshot-out-file") + 1] == str(screenshot)


def test_get_desktop_state_without_a_written_file_is_a_connector_error(cua_env, monkeypatch):
    monkeypatch.setenv("FAKE_CUA_MODE", "no_shot")
    with pytest.raises(ConnectorError) as excinfo:
        CONNECTOR.invoke(DESKTOP, {})
    assert "did not write" in str(excinfo.value)
    assert list(cua_env.output.glob("desktop-*.png")) == []


@pytest.mark.parametrize("capability_id", [LIST_APPS, TREE, DESKTOP])
def test_daemon_not_running_is_capability_unavailable(cua_env, monkeypatch, capability_id):
    monkeypatch.setenv("FAKE_CUA_MODE", "stopped")
    with pytest.raises(ConnectorUnavailableError) as excinfo:
        CONNECTOR.invoke(capability_id, {})
    assert excinfo.value.code == "CAPABILITY_UNAVAILABLE"
    assert str(excinfo.value).startswith("CAPABILITY_UNAVAILABLE:")
    assert "daemon is not running" in str(excinfo.value)


@pytest.mark.parametrize("capability_id", [STATUS, LIST_APPS, TREE, DESKTOP])
def test_missing_driver_binary_is_capability_unavailable(no_driver, capability_id):
    with pytest.raises(ConnectorUnavailableError) as excinfo:
        CONNECTOR.invoke(capability_id, {})
    assert excinfo.value.code == "CAPABILITY_UNAVAILABLE"
    assert "CUA_DRIVER_BIN" in str(excinfo.value)


def test_socket_env_is_passed_to_status_and_call(cua_env, monkeypatch):
    monkeypatch.setenv("CUA_DRIVER_SOCKET", "/tmp/fake-cua.sock")
    CONNECTOR.invoke(STATUS, {})
    CONNECTOR.invoke(LIST_APPS, {})
    assert _log(cua_env) == [
        ["status", "--socket", "/tmp/fake-cua.sock"],
        ["call", "list_apps", "{}", "--socket", "/tmp/fake-cua.sock"],
    ]


def test_timeout_is_capability_unavailable(cua_env, monkeypatch):
    monkeypatch.setenv("FAKE_CUA_MODE", "hang")
    monkeypatch.setenv("CUA_DRIVER_TIMEOUT_SECONDS", "0.4")
    with pytest.raises(ConnectorUnavailableError) as excinfo:
        CONNECTOR.invoke(STATUS, {})
    assert "did not finish" in str(excinfo.value)


def test_invalid_timeout_env_is_capability_unavailable(cua_env, monkeypatch):
    monkeypatch.setenv("CUA_DRIVER_TIMEOUT_SECONDS", "soon")
    with pytest.raises(ConnectorUnavailableError) as excinfo:
        CONNECTOR.invoke(STATUS, {})
    assert "CUA_DRIVER_TIMEOUT_SECONDS" in str(excinfo.value)


@pytest.mark.parametrize("capability_id", ALL_IDS)
def test_payload_must_be_an_empty_object(cua_env, capability_id):
    with pytest.raises(ConnectorInputError):
        CONNECTOR.invoke(capability_id, {"unexpected": True})
    with pytest.raises(ConnectorInputError):
        CONNECTOR.invoke(capability_id, [])


def test_unknown_capability_is_rejected(cua_env):
    with pytest.raises(ConnectorInputError):
        CONNECTOR.invoke("pilotdeck.computer-use.click", {})


def test_module_exposes_the_connector_object_and_error_hierarchy():
    assert connector_module.CONNECTOR is CONNECTOR
    assert issubclass(ConnectorUnavailableError, ConnectorError)
    assert issubclass(ConnectorInputError, ConnectorError)
    assert issubclass(ConnectorInputError, ValueError)
    assert sys.modules[__name__] is not None
