"""Fake ``cua-driver`` CLI used by the connector tests.

The fake replaces only the executable boundary (a Python script named by
``CUA_DRIVER_BIN``).  It records argv and emulates the documented subcommands
``status`` and ``call <tool> <json> [--screenshot-out-file <path>]``.  It is
not a real driver and never counts as a real desktop capture (see
docs/acceptance/README.md).
"""

from __future__ import annotations

import stat
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

FAKE_CUA = r'''
import json
import os
import sys
import time

args = sys.argv[1:]
mode = os.environ.get("FAKE_CUA_MODE", "running")
log_path = os.environ.get("FAKE_CUA_LOG")
if log_path:
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"argv": args}) + "\n")
if mode == "hang":
    time.sleep(30)
    sys.exit(0)
if args[:1] == ["--version"]:
    print("cua-driver 0.44.0")
    sys.exit(0)
if args[:1] == ["status"]:
    if mode == "broken":
        sys.stderr.write("driver status is broken\n")
        sys.exit(2)
    if mode == "running":
        print("Cua Driver daemon is running")
        sys.exit(0)
    print("Cua Driver daemon is not running")
    sys.exit(1)
if args[:1] == ["call"]:
    if mode != "running" and mode != "no_shot":
        sys.stderr.write("Cua Driver daemon is not running\n")
        sys.exit(1)
    tool = args[1] if len(args) > 1 else ""
    if tool == "get_accessibility_tree":
        print(json.dumps({"apps": [{"name": "Finder", "pid": 1}], "windows": [{"title": "Desktop"}]}))
    elif tool == "list_apps":
        print(json.dumps({"apps": ["Finder", "Safari"]}))
    elif tool == "get_desktop_state":
        if mode != "no_shot" and "--screenshot-out-file" in args:
            out = args[args.index("--screenshot-out-file") + 1]
            with open(out, "wb") as handle:
                handle.write(b"\x89PNG\r\n\x1a\nfake-desktop")
        print(json.dumps({"display": {"width": 1440, "height": 900}}))
    else:
        sys.stderr.write("unknown tool\n")
        sys.exit(2)
    sys.exit(0)
sys.stderr.write("unexpected arguments\n")
sys.exit(2)
'''


@pytest.fixture
def cua_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    binary = tmp_path / "cua-driver"
    binary.write_text(f"#!{sys.executable}\n{FAKE_CUA}", encoding="utf-8")
    binary.chmod(binary.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    log = tmp_path / "cua-log.jsonl"
    output = tmp_path / "screenshots"
    monkeypatch.setenv("CUA_DRIVER_BIN", str(binary))
    monkeypatch.setenv("FAKE_CUA_LOG", str(log))
    monkeypatch.setenv("CUA_DRIVER_OUTPUT_DIR", str(output))
    for name in (
        "FAKE_CUA_MODE",
        "CUA_DRIVER_SOCKET",
        "CUA_DRIVER_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    return SimpleNamespace(binary=binary, log=log, output=output)


@pytest.fixture
def no_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CUA_DRIVER_BIN", "/nonexistent/acps-connector-cua-driver")
