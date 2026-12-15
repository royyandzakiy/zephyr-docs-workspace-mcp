# RFC 0001: MCP-assisted Zephyr docs lookup and build inspection

| | |
|---|---|
| Status | Draft |
| Date | 2026-12-15 |
| Scope | this repo only, plus one user-level cleanup that needs approval |

## Goal

Build one small, repeatable example of Claude Code writing Zephyr firmware with two MCP
servers: one for API docs, one for reading the Zephyr tree that the build actually uses.
The example app is `apps/mcp_demo`, a 1 Hz LED blinker that runs on `native_sim` and
builds for a real ESP32-S3 board.

The deliverable is the workflow, written down in a guide (`docs/guides/mcp-workflow.md`)
that someone can follow on a fresh machine. The app only exists to exercise it, so it
stays small.

### Constraint: Windows runs only Claude Code and Docker Desktop

Everything else runs in a container: the build, the MCP servers and any fallback. Nothing
gets installed on Windows, and no Windows Node, Python, west or Zephyr tree is used, even
where one exists. Claude Code stays on Windows. It starts the containers and reads build
output through the bind mount with its own tools.

| Runs on Windows | Runs in Docker |
|---|---|
| Claude Code (VS Code extension or desktop app) | `west build`, Twister, `native_sim` runs |
| Docker Desktop | `zephyr-tree` filesystem MCP server |
| | context7 fallback, if the hosted endpoint fails |

## What the machine looks like today

Checked on 2026-12-15 with shell commands. The "Source" column says how.

| Finding | Source |
|---|---|
| The repo builds inside the `zephyr-devcontainer-devel:z4.4.0-sdk1.0.1` image. Zephyr v4.4.0 lives in the `zephyr-sdks` Docker volume at `/workdir/zephyr-sdks/v4.4.0/zephyr`. | `.devcontainer/devcontainer.json` |
| The image itself does not set `ZEPHYR_BASE`. The devcontainer sets it through `containerEnv`, so a plain `docker run` must pass it with `-e`. | `docker image inspect` |
| No container for this repo is running. The one running container (`opencode-eval-zephyr`) belongs to another project and does not mount this repo. | `docker ps`, `docker inspect` |
| A second Zephyr tree exists on Windows at `~/zephyrproject/zephyr`, but it is v4.1.99. Its docs and bindings do not match what this repo builds against. | `VERSION` file |
| The container has no Node.js, so an `npx` MCP server cannot run inside it. Windows has Node at `C:\Program Files\nodejs`. | `which node` |
| `esp32s3_devkitm` does not exist in Zephyr v4.4.0. Only `esp32s3_devkitc` and `esp32s3_eye` do. On v4.1.99 the DevKitM defines `sw0` but no `led0`. | `ls boards/espressif` in the container |
| The repo already targets `esp32s3_devkitc/esp32s3/procpu` with an external LED on GPIO14 (`apps/emul-shell-gpio/boards/`). CI builds it with `--no-sysbuild`. | repo files, `build.yml` |
| `native_sim` with a `zephyr,gpio-emul` controller is the repo's pattern for running GPIO code without hardware. | `apps/emul-shell-gpio/boards/native_sim_native.overlay` |
| `gpio-leds.yaml` is at `dts/bindings/led/`, not `dts/bindings/gpio/`. `struct gpio_dt_spec` has `port`, `pin` and `dt_flags`, in `include/zephyr/drivers/gpio.h`. | v4.4.0 tree in the container |
| A user-level MCP server `zephyr-docs` is configured as `"command": "npx zephyr-mcp-server"` with no args. That command string cannot start on Windows, which matches the "Connection closed" error seen at session start. | `~/.claude.json` |
| There is no `.mcp.json` and no `.claude/` folder in the repo yet. | `ls` |

## Changes from the original plan

| Original plan | Problem | This RFC |
|---|---|---|
| Point a filesystem MCP server at a Windows `ZEPHYR_BASE` | The only Windows tree is v4.1.99, and v4.4.0 lives in a Docker volume Windows cannot read directly | Run the filesystem server as a Docker container that mounts the `zephyr-sdks` volume read-only |
| Include the repo folder in the filesystem server | Claude Code reads repo files with its own tools already | Leave the repo out of the server. It serves only the Zephyr tree |
| `context7` through `cmd /c npx` | Needs Node on Windows, which breaks the Docker-only constraint | Use context7's hosted HTTP endpoint. The fallback runs `npx` in a `node` container |
| Board `esp32s3_devkitm` | Not in v4.4.0, and has no `led0` | `esp32s3_devkitc/esp32s3/procpu`, reusing the repo's GPIO14 overlay |
| `qemu_x86` fallback | Has no `led0`, so `DT_ALIAS(led0)` fails to compile | `native_sim/native` with `gpio-emul`, which the repo already uses and which actually runs |
| "`led0` alias or `zephyr,user`" | Each needs different code | `led0` alias only, matching the other apps |
| `west build` with no `-d` | Output lands wherever it is run from, but the checks look in `apps/mcp_demo/build` | Always pass `-d apps/mcp_demo/build_<board>` |
| Steps 1 to 5 in one session | `.mcp.json` servers load at session start, so Step 5 could never see them | Split into sessions, see [Phases](#phases) |
| Verify `gpio_dt_spec` fields in `gpio-leds.yaml` | The struct is in `gpio.h`. The YAML only defines the binding properties | Check each in its own file |
| `debug-overlay.conf` mentioned but unused | Unclear whether it goes into the build | Not used for the demo. The guide shows it as an optional `-DEXTRA_CONF_FILE` |

## Design

### MCP servers

`.mcp.json` in the repo root, committed:

```json
{
  "mcpServers": {
    "context7": {
      "type": "http",
      "url": "https://mcp.context7.com/mcp",
      "headers": {
        "CONTEXT7_API_KEY": "${CONTEXT7_API_KEY:-}"
      }
    },
    "zephyr-tree": {
      "command": "docker",
      "args": [
        "run", "-i", "--rm",
        "--mount", "type=volume,src=zephyr-sdks,dst=/sdks,readonly",
        "mcp/filesystem",
        "/sdks/v4.4.0/zephyr/doc",
        "/sdks/v4.4.0/zephyr/include",
        "/sdks/v4.4.0/zephyr/dts/bindings",
        "/sdks/v4.4.0/zephyr/boards"
      ]
    }
  }
}
```

- The server is named `zephyr-tree` so that it does not collide with the broken
  user-level `zephyr-docs` entry.
- The context7 API key is optional. Without one, context7 rate-limits harder. The key
  comes from an environment variable and never goes in the file.
- The `zephyr-tree` server is pinned to v4.4.0, the same version as the devcontainer
  image tag. When the image moves to v4.4.2, both change together.
- `mcp/filesystem` is the reference filesystem server published on Docker Hub. Pulling it
  is a download, so Phase 1 asks first.

Fallback if the HTTP endpoint fails. It runs the same npm package in a stock Node
container, so Windows still needs no Node:

```json
"context7": {
  "command": "docker",
  "args": ["run", "-i", "--rm", "node:22-alpine", "npx", "-y", "@upstash/context7-mcp"]
}
```

I wrote the config shapes above from memory of the Claude Code and context7 docs, so
they have not run yet. Phase 2 is where they get proven.

### Build command

This is the same image and volume as the devcontainer, as a one-shot container, so it
works whether or not a devcontainer is open. It runs from PowerShell in the repo root:

```powershell
docker run --rm `
  -v "${PWD}:/workspaces/zephyr-docs-workspace-mcp" `
  -v zephyr-sdks:/workdir/zephyr-sdks `
  -e ZEPHYR_BASE=/workdir/zephyr-sdks/v4.4.0/zephyr `
  -e ZEPHYR_SDK_INSTALL_DIR=/workdir/zephyr-sdks/toolchains/zephyr-sdk-1.0.1 `
  -e ZEPHYR_TOOLCHAIN_VARIANT=zephyr `
  -w /workspaces/zephyr-docs-workspace-mcp `
  ghcr.io/royyandzakiy/zephyr-devcontainer-devel:z4.4.0-sdk1.0.1 `
  west build -s apps/mcp_demo -d apps/mcp_demo/build_native_sim -p always -b native_sim/native
```

The build directory is on the bind mount, so Claude Code reads `build_*/zephyr/.config`
and `zephyr.dts` from Windows with its own Read tool. No MCP server is needed for that.

When the devcontainer is open, use `docker exec <id> bash -lc '...'` as `CLAUDE.md`
already says. Phase 0 checks whether the one-shot container also finds the ESP32 blobs,
because it skips the devcontainer's `postStartCommand`.

### The demo app

```
apps/mcp_demo/
  CMakeLists.txt                                  same shape as apps/renode-test
  prj.conf                                        CONFIG_GPIO, CONFIG_LOG, CONFIG_PRINTK, board-neutral
  sample.yaml                                     Twister: native_sim, console regex on the log line
  boards/native_sim_native.overlay                gpio-emul controller, led0 on pin 10
  boards/native_sim_native.conf                   console on stdout
  boards/esp32s3_devkitc_esp32s3_procpu.overlay   led0 on GPIO14, copied from emul-shell-gpio
  src/main.c                                      GPIO_DT_SPEC_GET(DT_ALIAS(led0)), toggle and LOG_INF every 1 s
```

`main.c` registers a log module, checks `gpio_is_ready_dt()`, configures the pin as
`GPIO_OUTPUT_INACTIVE`, then loops on `gpio_pin_toggle_dt()` and `k_msleep(1000)`. It
tracks the LED state in a variable instead of reading the pin back, for the reason given
in `apps/renode-test/src/main.c`.

On `native_sim` it runs for a fixed time and exits:

```bash
apps/mcp_demo/build_native_sim/zephyr/zephyr.exe --stop_at=5
```

`sample.yaml` makes the app part of the existing `west twister -T apps/` run, so CI
covers it with no workflow change.

### CLAUDE.md addition

The new section is appended after "House style", and nothing above it changes:

```markdown
## Looking things up

Zephyr moves fast and memory is often a version behind. Before writing firmware code:

- **APIs and Kconfig:** ask `context7` for library `/zephyrproject-rtos/zephyr`, then
  confirm the exact signature in `zephyr-tree` under `include/`.
- **Devicetree bindings:** read the binding YAML in `zephyr-tree` under `dts/bindings/`.
  It is v4.4.0, the version this repo builds against. The Windows tree in
  `~/zephyrproject` is older, so don't use it.
- **Board files:** read them in `zephyr-tree` under `boards/` before writing an overlay.

When a build fails or behaves oddly, read what the build produced before changing code:

- `<build>/zephyr/.config` for the final Kconfig values
- `<build>/zephyr/zephyr.dts` for the merged devicetree
- `<build>/zephyr/include/generated/zephyr/devicetree_generated.h` for node identifiers
  and what `DT_ALIAS()` resolves to
```

Phase 3 checks the generated header's path against a real build before this section is
committed.

## Use cases

The demo exercises these four, smallest first. Each one becomes a section of the guide.

| # | Use case | MCP | What success looks like |
|---|---|---|---|
| U1 | Look up an API before using it | context7, then zephyr-tree | Claude quotes `GPIO_DT_SPEC_GET` and `gpio_pin_toggle_dt` from v4.4.0 `gpio.h` before writing `main.c` |
| U2 | Write an overlay from the real binding and board files | zephyr-tree | Claude reads `led/gpio-leds.yaml` and the DevKitC board DTS, and names the GPIO controller label from the file |
| U3 | Confirm what the build resolved | none, Read tool | Claude reports `CONFIG_GPIO=y` from `.config` and the `led0` node path, controller and pin from `zephyr.dts`, for both boards |
| U4 | Diagnose a broken devicetree | zephyr-tree and Read | Remove the `led0` alias on a scratch copy, build, and have Claude explain the error from the generated files and binding instead of guessing |

## Phases

The phases run as separate Claude Code sessions, because MCP servers load at session start.
Each phase ends with something that can be checked.

| Phase | Session | Work | Done when |
|---|---|---|---|
| 0 Preflight | A | Run the [build command](#build-command) on the existing `apps/emul-shell-gpio` for `native_sim/native` and `esp32s3_devkitc/esp32s3/procpu --no-sysbuild` | Both build. If ESP32 fails on blobs, note the fix |
| 1 Config | A | Ask before pulling `mcp/filesystem` (and `node:22-alpine`, only if the fallback is needed). Write `.mcp.json`. Ask before removing the user-level `zephyr-docs` entry | File written, image pulled |
| 2 MCP smoke test | B (new) | Approve the project servers. `/mcp` shows both connected. One context7 query and one `zephyr-tree` file read | Both return real content |
| 3 Build the app | B | U1 and U2, then write `apps/mcp_demo`, build both boards, run `native_sim`. Append the `CLAUDE.md` section | Both builds pass. `zephyr.exe --stop_at=5` prints about 5 toggle lines. Twister passes on `apps/mcp_demo` |
| 4 Inspect | B | U3 and U4 | The report matches the files. The U4 cause is named correctly |
| 5 Guide | C (new) | Write `docs/guides/mcp-workflow.md` from what actually ran in Phases 0 to 4. Then follow it in a fresh session as a check | A fresh session follows the guide and reaches Phase 4's result without help |

The guide is written last on purpose, so that it holds commands that ran, not this
RFC's guesses.

## Acceptance

- `west twister -T apps/mcp_demo -p native_sim -O /tmp/tw --clobber-output` passes, with
  the summary line pasted into the PR.
- `esp32s3_devkitc/esp32s3/procpu --no-sysbuild` builds.
- `/mcp` in a fresh session shows `context7` and `zephyr-tree` connected.
- `CLAUDE.md` keeps every line it had and gains only the new section.
- `docs/README.md` indexes `rfc/` and `guides/`.
- No em dashes, and no company or private repository names (house style).

## Out of scope

- Flashing real hardware. The ESP32 target is build-only, like CI.
- Adding `mcp_demo` to the `build.yml` board matrix.
- Updating `~/zephyrproject` on Windows.

## Open questions

1. Should the broken user-level `zephyr-docs` server be removed or fixed? It lives in
   `~/.claude.json`, outside this repo. I don't know what `zephyr-mcp-server` is or
   whether it is published.
2. Do you have a context7 API key, or do we start without one?
3. Should `zephyr-tree` pin v4.4.0, or follow whatever version the devcontainer uses
   through a variable? Pinning is simpler. A variable survives an image bump.
