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

## Looking things up

Zephyr moves fast and memory is often a version behind. This repo builds against
v4.4.0, and two MCP servers in `.mcp.json` cover it. Before writing firmware code:

- **Kconfig:** run `python scripts/check_kconfig.py --show NAME` before you name any
  `CONFIG_` option, in code, a comment or an answer. It prints the file and line that define
  it. Open that place in `zephyr-tree` before you say what the option defaults to or depends
  on, and give the file and line with the claim. A build does not catch a made-up name in a
  comment, so run `python scripts/check_kconfig.py` before you say you are done.
- **APIs:** ask `context7` for library `/zephyrproject-rtos/zephyr/v4.4.0`,
  then confirm the exact signature in `zephyr-tree` under `include/`. context7 does not
  say which version it served, and its general examples carry no version, so the
  `zephyr-tree` check is not optional.
- **Devicetree bindings:** read the binding YAML in `zephyr-tree` under `dts/bindings/`.
  The Windows tree in `~/zephyrproject` is older, so don't use it.
- **Board files:** read them in `zephyr-tree` under `boards/` before writing an overlay,
  and take node labels such as `gpio0` from there.

When a build fails or behaves oddly, read what the build produced before changing code:

- `<build>/zephyr/.config` for the final Kconfig values
- `<build>/zephyr/zephyr.dts` for the merged devicetree
- `<build>/zephyr/include/generated/zephyr/devicetree_generated.h` for node identifiers
  and what `DT_ALIAS()` resolves to

Format with the clang-format version CI pins, in a container, not the image's own 18.1:

```bash
docker run --rm -v "$PWD:/src" -w /src python:3.12-slim \
  sh -c "pip install -q clang-format==20.1.8 && clang-format -i <files>"
```
