# 02: Desktop screenshot, app list and output handling

**What to build:** `get_desktop_state` captures the desktop through the driver
and writes a PNG under `CUA_DRIVER_OUTPUT_DIR`; `list_apps` returns the driver's
app inventory. A driver that reports success but writes no screenshot is an
honest `ConnectorError` with the partial file cleaned up.

**Blocked by:** 01 (loadable connector with native driver status and a snapshot capability)

**Status:** done (implemented, tested with fake driver)

- [x] `get_desktop_state` passes `--screenshot-out-file <output dir>/desktop-<uuid>.png` and returns `screenshot_path`, `screenshot_bytes`, and the parsed driver JSON.
- [x] Success requires the screenshot file to exist and be non-empty; otherwise `ConnectorError` and cleanup.
- [x] `list_apps` returns the parsed `cua-driver call list_apps '{}'` payload.
- [x] Default output directory is `<tempdir>/acps-connector-computer-use`; env override is honoured.
- [x] Payload must be `{}`; unknown fields / unknown capabilities raise `ConnectorInputError`.
