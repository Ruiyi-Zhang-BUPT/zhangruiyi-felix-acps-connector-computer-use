# Acceptance and G4 evidence status - pilotdeck.computer-use

Date: 2026-12-26.

## Pin

- connector_id: `pilotdeck.computer-use`, version `0.1.0`
- manifest: `acps-connector.json`
- capabilities: `pilotdeck.computer-use.status`, `.list_apps`,
  `.get_accessibility_tree`, `.get_desktop_state`
- manifest sha256: `6a9d35f7514d696e182b938847af6a0ba09767582ddfe8dbf5406241e6082de2`
- git commit: recorded in the hand-off message and `git log -1`.

## Verified locally - fixture / contract tests

```sh
PYTHONPATH=src:<zhangruiyi-felix-acps-program>/acps-refactored/src \
  <acps-refactored>/.venv/bin/python -m pytest -o addopts= -q
```

Result: `26 passed` (25 connector tests + 1 shared-loader contract test).
Evidence: `docs/evidence/red.txt`, `docs/evidence/green.txt`.

Covered: loader acceptance; fake cua-driver argv; status running/stopped/broken;
get_accessibility_tree; list_apps; get_desktop_state PNG writing; daemon-not-
running -> `CAPABILITY_UNAVAILABLE`; missing binary -> unavailable; socket
passthrough; timeout; input validation.

## Verified locally - real cua-driver binary (status probe only)

The PilotDeck-bundled real binary exists on this host:

```
repos/PilotDeck/resources/cua-driver/PilotDeck Computer Use.app/Contents/MacOS/cua-driver
(--version: cua-driver 0.44.0)
```

Probe through this connector with `CUA_DRIVER_BIN` pointing at that binary:

```
pilotdeck.computer-use.status {}
-> {"available": true, "daemon_running": false,
    "detail": "Cua Driver daemon is not running"}

pilotdeck.computer-use.get_accessibility_tree {}
-> ConnectorUnavailableError: CAPABILITY_UNAVAILABLE: cua-driver daemon is not running;
   start the local driver service and retry
```

This confirms the real binary is found and the status path works. It does NOT
confirm any desktop capture.

## NOT verified: real desktop snapshot / screenshot

The cua-driver daemon is not running on this host. The connector (correctly)
does not start it or request TCC permissions. Therefore
`get_accessibility_tree`, `get_desktop_state` and `list_apps` have **not** been
exercised against a live daemon. G4 status: **unverified gap (driver daemon
not running / permissions not granted)**.

To close the gap:

```sh
export CUA_DRIVER_BIN=".../PilotDeck Computer Use.app/Contents/MacOS/cua-driver"
# start the local driver daemon (operator action; grants Accessibility + Screen Recording)
# load the manifest via ACPS_CONNECTOR_SPECS and invoke through the shared runtime:
#   pilotdeck.computer-use.status {}
#   pilotdeck.computer-use.get_accessibility_tree {}
#   pilotdeck.computer-use.get_desktop_state {}
```

Record the returned JSON, the screenshot path/size, and the manifest sha of the
tested commit then.
