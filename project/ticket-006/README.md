# Ticket 006: Three-fact --version/-V introspection on nlp2env-mcp and uri2env (PYTHON-DIST-002) #10

- **ID**: ticket-006
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-09

## Goal and scope

Expose `--version`/`-V` on the `nlp2env-mcp` and `uri2env` entrypoints so every
report states the three facts required by `PYTHON-DIST-002` (wellmanifest/python):

1. source version and git head,
2. installed distribution metadata, including editable vs site-packages mode,
3. the newest artifact in `dist/` with modification time, size and byte-for-byte
   parity against the source tree.

Scope: `src/nlp2env/version.py` (shared introspection helper),
`src/nlp2env_mcp/server.py`, `src/uri2env/cli.py`, `tests/test_cli_version.py`.
Issue: https://github.com/autogrammar/nlp2env/issues/10

## Acceptance criteria

- [x] AC-01: `nlp2env-mcp --version` and `nlp2env-mcp -V` print the three facts and exit 0.
- [x] AC-02: `uri2env --version` and `uri2env -V` print the three facts and exit 0.
- [x] AC-03: The source version comes from `VERSION`/`pyproject.toml` and the report carries the git commit SHA.
- [x] AC-04: The report states the installed distribution version and whether the runtime is an editable or site-packages install.
- [x] AC-05: The report names the newest `dist/` artifact with modification time, size and byte-for-byte parity against the source tree.
- [x] AC-06: Regression tests in `tests/test_cli_version.py` cover both entrypoints, both flags and the three facts.
- [x] AC-07: `./project/governance-check.sh` and the full `pytest` suite pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
