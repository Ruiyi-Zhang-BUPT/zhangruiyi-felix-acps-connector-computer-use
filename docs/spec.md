# Spec: pilotdeck.computer-use - ACPs-native cua-driver connector

Status: implemented (v0.1.0). Contract source: G1
`external-connector-contract.md`, `connector-projects.md`, user rulings
R-04/R-05.

## Problem Statement

PilotDeck's Computer Use capability is reached through the cua-driver tool
integration of the old protocol. The programme requires every MCP-only
capability to be rewritten as an ACPs-native connector in its own repository,
loaded by the shared ACPs-R v0.2 runtime. The connector must provide at least a
screenshot/snapshot capability through the native driver, and must fail honestly
when the driver or its daemon is unavailable.

## Solution

A standalone Python connector `pilotdeck.computer-use` that invokes the native
cua-driver executable's CLI (`status`, `call <tool> <json>`) as a subprocess.
It exposes read-only capabilities: status, app list, desktop accessibility tree
snapshot, and desktop screenshot. Missing binary, timeout, or a driver reporting
the daemon is not running raise `CAPABILITY_UNAVAILABLE`. The connector never
starts the daemon, grants permissions or performs input actions.

## User Stories

1. As a PilotDeck operator, I want `pilotdeck.computer-use.status` to report whether the cua-driver binary and daemon are available, so that UI can guide setup without a fake snapshot.
2. As an operator, I want status to use `cua-driver status` and report `daemon_running: false` when the daemon is stopped, instead of raising, so that the probe is useful.
3. As an operator, I want `pilotdeck.computer-use.get_accessibility_tree` to return the driver's desktop accessibility snapshot, so that computer-use inspection works natively.
4. As an operator, I want `pilotdeck.computer-use.get_desktop_state` to capture the desktop and write a local PNG, returning the path and byte count, so that a screenshot capability exists.
5. As an operator, I want `pilotdeck.computer-use.list_apps` to return the driver's app inventory, so that app-level inspection is possible.
6. As a security reviewer, I want only read-only capabilities (no click/type/key/launch), so that this connector cannot change desktop state.
7. As an operator, I want `CUA_DRIVER_BIN` to point at the bundled cua-driver executable, so that the PilotDeck-bundled binary can be used without a global install.
8. As an operator, I want `CUA_DRIVER_SOCKET` passed to status/call as `--socket`, so that a daemon on a custom socket can be addressed.
9. As the ACPs runtime, I want a missing binary, spawn error, timeout or "daemon is not running" from call to raise `CAPABILITY_UNAVAILABLE`, so that snapshot calls are fail-closed.
10. As an operator, I want screenshots written to a connector-owned directory (`CUA_DRIVER_OUTPUT_DIR`, default under the temp dir), so that output paths are predictable and containable.
11. As the ACPs runtime, I want `capabilities()` to equal the manifest exactly and all ids to start with `pilotdeck.computer-use.`, so that the strict loader accepts the connector.
12. As a policy author, I want every capability to declare at least two purposes (`tool-invocation`, `desktop-automation`), `allow_raw_sensitive: false`, and a data-class ceiling (status `internal`, the rest `sensitive_personal`), so that policy can be exercised.
13. As a tester, I want a fake cua-driver script that records argv and emulates status/call/screenshot writing, so that the subprocess logic is tested on CI without a desktop.
14. As an auditor, I want a record of the real-binary probe (status only; daemon not running) and the unverified desktop-capture gap, so that no false G4 claim is made.

## Implementation Decisions

- Manifest: `connector_id = pilotdeck.computer-use`, `version = 0.1.0`, entrypoint `acps_connector_computer_use:CONNECTOR`, shared demo-valid agent AIC as `provider_aic`.
- Four capabilities: `pilotdeck.computer-use.status`, `.list_apps`, `.get_accessibility_tree`, `.get_desktop_state`. All inputs are exactly `{}` (`additionalProperties: false`).
- Purposes `[tool-invocation, desktop-automation]` for all. Data classes: status `internal`, others `sensitive_personal`; `allow_raw_sensitive` false; retention 30 / 7 / 7 / 1 days.
- Errors: `ConnectorUnavailableError` (code `CAPABILITY_UNAVAILABLE`, prefix `CAPABILITY_UNAVAILABLE:`), `ConnectorInputError` (`ValueError`), `ConnectorError` base.
- Subprocess: `[<binary>, "status"]`, `[<binary>, "call", <tool>, "<json>"]`; with `CUA_DRIVER_SOCKET` set append `["--socket", socket]`. For the screenshot: `call get_desktop_state '{}' --screenshot-out-file <dir>/desktop-<uuid>.png`.
- Status detection: exit 0 and text matching "daemon is running" -> running; text containing "daemon is not running" -> not running; anything else -> `ConnectorError`. `status` returns `{available, daemon_running, binary, detail}`.
- Call output: stdout is parsed as JSON (whole text, then first `{` .. last `}` fallback); non-zero exit is classified: "daemon is not running" -> unavailable, otherwise `ConnectorError` with stderr tail. Success returns `{"tool": <name>, "result": <parsed JSON>}`.
- Desktop screenshot: on success the PNG must exist and be non-empty, otherwise `ConnectorError` and the partial file is removed; success returns `screenshot_path` and `screenshot_bytes`.
- No daemon starts, no permission prompts, no state-changing tools.
- Timeout: `CUA_DRIVER_TIMEOUT_SECONDS` in (0, 600], default 60.
- Standard library only; no MCP/A2A SDK, config or endpoint.

## Testing Decisions

- Public seam: `CONNECTOR.capabilities()` / `CONNECTOR.invoke(...)`, the manifest, and the shared-loader contract test.
- Fake CLI: an executable Python script as `CUA_DRIVER_BIN` recording argv and emulating running/stopped/broken daemon and `call` tools, including writing `--screenshot-out-file`; mode `no_shot` deliberately skips writing.
- Tests: manifest equality; defensive copy; status running; status stopped (no exception); status broken -> `ConnectorError`; accessibility tree; list_apps; desktop screenshot file and payload; no-shot -> `ConnectorError` + cleanup; daemon not running for three call capabilities -> unavailable; missing binary for all four -> unavailable; socket passthrough; timeout; invalid timeout env; empty-object payload for all; unknown capability.
- TDD evidence: `docs/evidence/red.txt` (module missing) and `docs/evidence/green.txt`.
- Loader contract test skips when `acps_refactored` is not on `PYTHONPATH`.
- Additional local probe (not a unit test): the real bundled cua-driver 0.44.0 binary was invoked for `status` and a tree call; results are recorded in `docs/acceptance/README.md`.

## Out of Scope

- Input actions (click, type, keys, scroll, drag), app launching, window management, recording.
- Starting/stopping the cua-driver daemon or granting macOS permissions.
- Embedding screenshot bytes in the JSON result (only the path and byte count are returned).
- MCP/A2A compatibility.

## Further Notes

- The real binary exists on the authoring host but the daemon is not running;
  real snapshot capture is therefore an open G4 gap, not a pass.
- Accessibility/Screen Recording permission ownership belongs to the daemon;
  the connector reports driver messages rather than trying to fix them.
