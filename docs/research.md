# Research: PilotDeck Computer Use (cua-driver) to an ACPs-native connector

Date: 2026-12-26.

## Primary sources consulted

1. **G1 connector contract** (local, authoritative):
   `zhangruiyi-felix-acps-program/docs/refactor-scope/submissions/G1/external-connector-contract.md`,
   `.../G1/acps-native-architecture.md` §10, `.../connector-projects.md`.
   Fixed connector id `pilotdeck.computer-use`, capability prefix, strict
   manifest, fail-closed `CAPABILITY_UNAVAILABLE`.
2. **G1 R-04 addendum**: Computer Use via cua-driver is one of the four
   PilotDeck MCP-only capabilities to rewrite natively.
3. **Original PilotDeck integration**:
   * `repos/PilotDeck/resources/cua-driver/manifest.json` - bundled
     `cua-driver` 0.44.0 (`darwin/arm64`), executable at
     `PilotDeck Computer Use.app/Contents/MacOS/cua-driver`, archive and
     binary sha256 recorded there.
   * `repos/PilotDeck/scripts/computer-use/cua-driver.json` - upstream
     `trycua/cua`, tag `cua-driver-rs-v0.44.0`.
   * `repos/PilotDeck/ui/server/services/standaloneComputerUse.js` - starts
     `cua-driver serve ...`, checks `cua-driver status` (text "daemon is
     running"/"daemon is not running", exit 1 when absent), parses JSON from
     `cua-driver call <tool> <json>` output, passes `--socket` to status/call.
   * The bundled binary itself: `cua-driver --help`, `cua-driver call --help`,
     `cua-driver list-tools`. Help says the CLI calls a driver tool through the
     running daemon and supports `--screenshot-out-file <path>`; list-tools
     names `get_accessibility_tree`, `get_desktop_state`, `list_apps`,
     `get_window_state`, `check_permissions`, ...
4. **Upstream** cua-driver (trycua/cua): <https://github.com/trycua/cua>.
5. **Local environment probe** (2026-12-26):
   * the bundled binary exists at
     `repos/PilotDeck/resources/cua-driver/PilotDeck Computer Use.app/Contents/MacOS/cua-driver`
     (v0.44.0);
   * `cua-driver status` reports "Cua Driver daemon is not running";
   * no `cua-driver` command is on the default `PATH`.

## Findings

* The driver binary is a native CLI with two useful read-only surfaces:
  `status` and `call <tool> <json> [--screenshot-out-file <path>]`. The CLI
  prints a telemetry notice on stderr by default and prints JSON tool results
  to stdout; PilotDeck parses stdout directly (so the CLI returns the tool's
  structured payload, not an envelope to unwrap).
* The daemon is a separate long-running process (`cua-driver serve`) with
  macOS TCC permission ownership. The connector must **not** start it or grant
  permissions silently: that is an operator action with desktop side effects.
  So snapshot calls when the daemon is absent raise `CAPABILITY_UNAVAILABLE`,
  while `status` reports `daemon_running: false` honestly.
* For a native, in-process connector, calling the CLI (`cua-driver call ...`)
  is the driver's own supported interface. It is not the old tool protocol
  server: the connector never configures a server, never speaks a wire
  protocol, never opens a port. It is a subprocess CLI invocation.
* The least-privilege native capability set that still covers the requirement
  "at least one screenshot/snapshot capability" is:
  `status`, `list_apps`, `get_accessibility_tree` (accessibility snapshot),
  `get_desktop_state` (desktop screenshot written to `--screenshot-out-file`).
  Input actions (click/type/keys) are intentionally not exposed in v0.1.0.
* Screenshot files are written into a connector-owned directory
  (`CUA_DRIVER_OUTPUT_DIR`, default `<tempdir>/acps-connector-computer-use`);
  the result carries the path and byte count, not an embedded base64 image.
* Real probe through the connector (2026-12-26): status returned available
  true / daemon_running false with detail "Cua Driver daemon is not running";
  `get_accessibility_tree` raised `CAPABILITY_UNAVAILABLE` because the daemon
  is not running. No snapshot capability was exercised against a live daemon.
