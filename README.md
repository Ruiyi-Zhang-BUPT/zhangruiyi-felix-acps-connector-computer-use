# zhangruiyi-felix-acps-connector-computer-use

ACPs-native connector for PilotDeck's Computer Use integration
(`connector_id: pilotdeck.computer-use`). It replaces the former cua-driver
tool wiring with a direct in-process ACPs connector (`acps-r-connector/v0.2`)
that calls the native **cua-driver** executable's CLI. No MCP/A2A server, SDK,
endpoint or config is used.

## Capabilities

| capability id | input | result |
|---|---|---|
| `pilotdeck.computer-use.status` | `{}` | `{"available": true, "daemon_running": bool, "binary", "detail"}` via `cua-driver status`; never starts the daemon |
| `pilotdeck.computer-use.list_apps` | `{}` | `{"tool": "list_apps", "result": <driver JSON>}` |
| `pilotdeck.computer-use.get_accessibility_tree` | `{}` | `{"tool": "get_accessibility_tree", "result": <driver JSON>}` (desktop accessibility tree snapshot) |
| `pilotdeck.computer-use.get_desktop_state` | `{}` | `{"tool": "get_desktop_state", "result": <driver JSON>, "screenshot_path", "screenshot_bytes"}`; the PNG is saved under `CUA_DRIVER_OUTPUT_DIR` |

Every capability declares `allowed_purposes: ["tool-invocation", "desktop-automation"]`
and `allow_raw_sensitive: false`. Data classes: status `internal`; the other
three `sensitive_personal` (app list, on-screen accessibility tree, desktop
screenshot). Retention: 30 days status, 7 days apps/tree, 1 day screenshot.

All capabilities are **read-only**: the connector exposes no click, type, key,
scroll or launch operation. It does not start the daemon, grant permissions or
change desktop state.

## Install and register

```sh
python -m pip install -e ".[test]"
export ACPS_CONNECTOR_SPECS=/abs/path/to/zhangruiyi-felix-acps-connector-computer-use/acps-connector.json
```

Entrypoint: `acps_connector_computer_use:CONNECTOR`. The shared runtime
imports it and checks `capabilities()` against the manifest.

## Environment

| variable | default | meaning |
|---|---|---|
| `CUA_DRIVER_BIN` | `cua-driver` | native cua-driver executable (path or command on `PATH`) |
| `CUA_DRIVER_SOCKET` | unset | daemon socket path; appended as `--socket <path>` to `status` and `call` |
| `CUA_DRIVER_TIMEOUT_SECONDS` | `60` | per-invocation timeout, (0, 600] |
| `CUA_DRIVER_OUTPUT_DIR` | `<tempdir>/acps-connector-computer-use` | where `get_desktop_state` PNGs are written |

On macOS the pilotdeck bundle ships the driver at
`.../resources/cua-driver/PilotDeck Computer Use.app/Contents/MacOS/cua-driver`;
point `CUA_DRIVER_BIN` at it. The daemon must already be running (and the
required Accessibility / Screen Recording permissions granted) for snapshot
capabilities; the connector never runs `serve` itself.

## Error semantics

* `ConnectorUnavailableError` (prefix `CAPABILITY_UNAVAILABLE:`): executable
  not found, timeout, spawn error, or the driver reports the daemon is not
  running. The runtime audits an error and returns `CAPABILITY_UNAVAILABLE`.
* `status` with a working binary but a stopped daemon returns normally with
  `daemon_running: false` (it is a status probe, not a fake snapshot).
* `ConnectorError`: driver non-zero exit other than "daemon is not running",
  missing JSON result, or `get_desktop_state` not writing a screenshot file.
* `ConnectorInputError`: non-object payload, unknown fields, unknown
  capability id.

## Subprocess calls

```
cua-driver status
cua-driver call list_apps '{}'
cua-driver call get_accessibility_tree '{}'
cua-driver call get_desktop_state '{}' --screenshot-out-file <output dir>/desktop-<uuid>.png
# with CUA_DRIVER_SOCKET set: ... --socket <socket path> (appended)
```

Only the CLI is used; the driver's own optional old-style tool server is not
configured or started by this connector.

## Tests

```sh
PYTHONPATH=src python -m pytest                 # 25 connector tests
PYTHONPATH=src:<acps-refactored>/src python -m pytest   # + shared loader contract test
```

A fake `cua-driver` script (`tests/conftest.py`) exercises the real subprocess
boundary and records argv: status running/stopped/broken, list_apps,
get_accessibility_tree, get_desktop_state PNG writing, daemon-not-running ->
unavailable, missing binary -> unavailable, socket passthrough, timeout, and
input validation. See `docs/evidence/` and `docs/acceptance/README.md`.

## Real dependency status (2026-12-26)

The real PilotDeck-bundled cua-driver 0.44.0 binary exists on this host and
was probed through this connector: `status` returned
`{"available": true, "daemon_running": false, "detail": "Cua Driver daemon is not running"}`;
`get_accessibility_tree` then correctly raised `CAPABILITY_UNAVAILABLE` because
the daemon is not running. No real desktop snapshot was captured.

## Documentation

* `docs/research.md` - primary sources and findings
* `docs/spec.md` - specification (to-spec template)
* `docs/tickets/` - vertical-slice tickets
* `docs/acceptance/README.md` - G4 evidence status and commands

## License

Apache-2.0. See `LICENSE`.
