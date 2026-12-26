# 01: Loadable connector with native driver status and a snapshot capability

**What to build:** a `pilotdeck.computer-use` connector that the shared runtime
loads from its manifest and that invokes the native cua-driver CLI:
`status` reports binary/daemon status; `get_accessibility_tree` returns the
driver's desktop accessibility snapshot. Missing driver/daemon fails closed.

**Blocked by:** None (can start immediately)

**Status:** done (implemented, tested with fake driver; real status probe recorded)

- [x] `acps-connector.json` valid `acps-r-connector/v0.2`, loads through `load_manifests`, `capabilities()` equals the manifest.
- [x] `status` runs `cua-driver status` and reports `{available, daemon_running, binary, detail}` without starting the daemon.
- [x] `get_accessibility_tree` runs `cua-driver call get_accessibility_tree '{}'` and returns `{tool, result}`.
- [x] Missing `CUA_DRIVER_BIN` target, timeout, or daemon-not-running response raise `ConnectorUnavailableError`.
- [x] `CUA_DRIVER_SOCKET` is appended as `--socket <path>` to status and call.
- [x] No input actions or daemon start are exposed.
