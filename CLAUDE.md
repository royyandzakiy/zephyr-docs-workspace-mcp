# CLAUDE.md

Template for Zephyr projects, developed in a devcontainer built from the prebuilt
`zephyr-devcontainer-devel` image. Zephyr trees, NCS and toolchains live in shared Docker
volumes (`zephyr-sdks`, `ncs-sdks`). Each folder under `apps/` is a freestanding Zephyr
application with no `west.yml`; it builds against `ZEPHYR_BASE`.

## The one rule that matters

**Never ship Zephyr code you have not built.** Kconfig, devicetree and the Twister
harness only show up in a real build. Work happens on Windows and the toolchain lives in
the Linux devcontainer, so find it and run there:

```bash
docker ps --format '{{.ID}}\t{{.Image}}'
```

```bash
docker exec <id> bash -lc 'cd /workspaces/zephyr-docs-workspace-mcp && west twister -T apps/ -p native_sim -O /tmp/tw --clobber-output'
```

Always pass `-O /tmp/<name> --clobber-output`. Twister rotates `twister-out/` on every
run, and that rotation fails on the Windows bind mount with
`OSError: [Errno 39] Directory not empty`.

## Layout

| | |
|---|---|
| `apps/<app>/` | one Zephyr app each: `src/`, `CMakeLists.txt`, `prj.conf`, `boards/`, `tests/` |
| `apps/<app>/boards/` | per-board `.conf` and `.overlay`, merged in by board name. `prj.conf` stays board-neutral. |
| `apps/<app>/tests/*/testcase.yaml` | Twister scenarios |
| `debug-overlay.conf` | extra debug Kconfig for any app, via `-DEXTRA_CONF_FILE` |
| `.devcontainer/` | `devcontainer.json` for Windows/Linux, `macos/` for macOS (no USB) |
| `.github/workflows/` | lint, build matrix, Twister on native_sim, Renode |
| `docs/` | indexed in `docs/README.md` |

## House style

- No em dashes anywhere, in code comments, docs or commit messages.
- No company, customer or private repository names. This repo is public and agnostic.
- C and C++ are 4 spaces, no tabs, 100 columns (`.editorconfig`, `.clang-format`).
  CI fails on unformatted code.
- Comments state the decision and its reason in one or two lines. No investigation
  history, no narration, no comments that only restate the code.
