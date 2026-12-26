# 03: Packaging, CI, documentation and honest acceptance record

**What to build:** the full repository standard plus an explicit acceptance
record: fake-driver tests, the real binary `status` probe, and the unverified
desktop-capture gap (daemon not running).

**Blocked by:** 02 (desktop screenshot, app list and output handling)

**Status:** done (implemented, documented)

- [x] pyproject (setuptools src-layout single module, pytest), Apache-2.0 LICENSE, README, CHANGELOG.
- [x] CI for Python 3.12/3.13, CodeQL, Dependabot.
- [x] docs/research.md, docs/spec.md, docs/tickets, docs/evidence red/green logs.
- [x] docs/acceptance/README.md records the real cua-driver 0.44.0 binary probe (`daemon_running: false`) and states that no real snapshot was captured.
