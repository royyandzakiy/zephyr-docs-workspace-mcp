# RFC 0001: MCP-assisted Zephyr docs lookup and build inspection

| | |
|---|---|
| Status | Implemented |
| Date | 2026-12-15 |
| Scope | this repo only, plus one user-level cleanup that needs approval |
| Zephyr | v4.4.0, Zephyr SDK 1.0.1 |

## Goal

Build one small, repeatable example of Claude Code writing Zephyr firmware with two MCP
servers: one for API docs, one for reading the Zephyr tree that the build actually uses.
The example app is `apps/mcp_demo`, a 1 Hz LED blinker that runs on `native_sim` and
builds for a real ESP32-S3 board.

The deliverable is the workflow, written down in a guide (`docs/guides/mcp-workflow.md`)
that someone can follow on a fresh machine. The app only exists to exercise it, so it
stays small.

### Constraint: Windows runs only Claude Code and Docker Desktop

Everything else runs in a container: the build, formatting, the MCP servers and any
fallback. Nothing gets installed on Windows, and no Windows Node, Python, west, clang-format
or Zephyr tree is used, even where one exists. Claude Code stays on Windows. It starts the
containers and reads build output through the bind mount with its own tools.

| Runs on Windows | Runs in Docker |
|---|---|
| Claude Code (VS Code extension or desktop app) | `west build`, Twister, `native_sim` runs |
| Docker Desktop | `zephyr-tree` filesystem MCP server |
| | `clang-format` at the version CI pins |
| | context7 fallback, if the hosted endpoint fails |

## Before you start

These are the only manual steps, all done once.

1. **Start Docker Desktop before opening Claude Code.** `zephyr-tree` is a `docker run`
   that Claude Code launches at session start. If Docker is not up, the server fails
   with "Connection closed" and gives no other reason.
2. **Claude Code is already signed in.** Nothing else needs a login. The images below are
   public, so Docker Hub and GHCR pulls work anonymously.
3. **A context7 API key is optional.** context7 works without one, at a rate limit it
   calls "low" and gives no number for. A free key allows 1,000 calls a month, then 20 a
   day once that runs out (context7.com/plans, read 2026-12-15). This demo needs a few
   dozen calls, so a key isn't needed, but it avoids HTTP 429 surprises. To add one:
   1. Create a key in the context7 dashboard at `context7.com`.
   2. Add a local-scope `context7` server that carries the key, from the repo root:
      ```powershell
      claude mcp add --transport http -s local context7 https://mcp.context7.com/mcp --header "Authorization: Bearer <key>"
      ```
      Local scope is stored in `~/.claude.json` under this project's path, so the key
      never enters the repo. It overrides the keyless `context7` in `.mcp.json` for you
      only. Everyone else still gets the keyless server.
   3. Start a new Claude Code session so that it loads the entry.
4. **Approve the pulls when Claude asks.** Phase 1 asks before each one:

   | Image | Used for | Already on this machine |
   |---|---|---|
   | `ghcr.io/royyandzakiy/zephyr-devcontainer-devel:z4.4.0-sdk1.0.1` | builds, Twister | yes |
   | `mcp/filesystem` | `zephyr-tree` server | no |
   | `python:3.12-slim` | pinned `clang-format` | no |
   | `node:22-alpine` | context7 fallback, only if needed | no |

5. **Approve the project MCP servers** the first time a session in this repo starts.
   Claude Code asks once for servers listed in `.mcp.json`.

## What the machine looks like today

Checked on 2026-12-15 with shell commands. The "Source" column says how.

| Finding | Source |
|---|---|
| The repo builds inside the `zephyr-devcontainer-devel` image. The Zephyr trees live in the `zephyr-sdks` Docker volume, which holds v4.2.2, v4.4.0 and v4.4.2 under `/workdir/zephyr-sdks/`. | `.devcontainer/devcontainer.json`, volume listing |
| The devcontainer and both CI workflows currently use `z4.4.0-sdk1.0.1`. The `z4.4.2-sdk1.0.1` tags exist for both the devel and CI images. | repo files, `docker manifest inspect` |
| v4.4.2 in the volume has its ESP32 blobs (`modules/hal/espressif/zephyr/blobs`) and uses the same SDK 1.0.1 toolchain. | volume listing |
| The `z4.4.2-sdk1.0.1` devel image has no `renode` or `renode-test`. The `z4.4.0-sdk1.0.1` one has both in `/usr/local/bin`. On v4.4.2, CI's Renode workflow failed with `renode-test: command not found` while Lint, Build and Tests passed. | `command -v` in both images, CI run of 2026-12-15 |
| The image itself does not set `ZEPHYR_BASE`. The devcontainer sets it through `containerEnv`, so a plain `docker run` must pass it with `-e`. | `docker image inspect` |
| No container for this repo is running. The one running container belongs to another project and does not mount this repo. | `docker ps`, `docker inspect` |
| A second Zephyr tree exists on Windows at `~/zephyrproject/zephyr`, but it is v4.1.99. Its docs and bindings do not match what this repo builds against. | `VERSION` file |
| The image has no Node.js, so an `npx` MCP server cannot run inside it. | `which node` |
| The image ships `clang-format` 18.1.3. CI's lint job pins 20.1.8, which can format some lines differently. | `clang-format --version`, `lint.yml` |
| `tests.yml` runs `west twister -T apps/ -p native_sim` on every push, so any `sample.yaml` or `testcase.yaml` under `apps/` joins CI. | `tests.yml` |
| `esp32s3_devkitm` does not exist in Zephyr v4.4. Only `esp32s3_devkitc` and `esp32s3_eye` do. On v4.1.99 the DevKitM defines `sw0` but no `led0`. | `ls boards/espressif` in the container (v4.4.0) |
| The repo already targets `esp32s3_devkitc/esp32s3/procpu` with an external LED on GPIO14 (`apps/emul-shell-gpio/boards/`). CI builds it with `--no-sysbuild`. | repo files, `build.yml` |
| `native_sim` with a `zephyr,gpio-emul` controller is the repo's pattern for running GPIO code without hardware. | `apps/emul-shell-gpio/boards/native_sim_native.overlay` |
| `gpio-leds.yaml` is at `dts/bindings/led/`, not `dts/bindings/gpio/`. `struct gpio_dt_spec` has `port`, `pin` and `dt_flags`, in `include/zephyr/drivers/gpio.h`. | v4.4.0 tree in the container |
| A user-level MCP server `zephyr-docs` is configured as `"command": "npx zephyr-mcp-server"` with no args. That command string cannot start on Windows, which matches the "Connection closed" error seen at session start. | `~/.claude.json` |
| `CLAUDE.md` told Claude to `cd /workspaces/zephyr-project-template`, the template's folder name. Fixed in the same commit as this revision of the RFC. | `CLAUDE.md` |

## Changes from the original plan

| Original plan | Problem | This RFC |
|---|---|---|
| Point a filesystem MCP server at a Windows `ZEPHYR_BASE` | The only Windows tree is v4.1.99, and the real trees live in a Docker volume Windows cannot read directly | Run the filesystem server as a Docker container that mounts the `zephyr-sdks` volume read-only |
| Include the repo folder in the filesystem server | Claude Code reads repo files with its own tools already | Leave the repo out of the server. It serves only the Zephyr tree |
| `context7` through `cmd /c npx` | Needs Node on Windows, which breaks the Docker-only constraint | Use context7's hosted HTTP endpoint. The fallback runs `npx` in a `node` container |
| Board `esp32s3_devkitm` | Not in v4.4, and has no `led0` | `esp32s3_devkitc/esp32s3/procpu`, reusing the repo's GPIO14 overlay |
| `qemu_x86` fallback | Has no `led0`, so `DT_ALIAS(led0)` fails to compile | `native_sim/native` with `gpio-emul`, which the repo already uses and which actually runs |
| "`led0` alias or `zephyr,user`" | Each needs different code | `led0` alias only, matching the other apps |
| `west build` with no `-d` | Output lands wherever it is run from, but the checks look in `apps/mcp_demo/build` | Always pass `-d apps/mcp_demo/build_<board>` |
| Steps 1 to 5 in one session | `.mcp.json` servers load at session start, so Step 5 could never see them | Split into sessions, see [Phases](#phases) |
| Verify `gpio_dt_spec` fields in `gpio-leds.yaml` | The struct is in `gpio.h`. The YAML only defines the binding properties | Check each in its own file |
| `debug-overlay.conf` mentioned but unused | Unclear whether it goes into the build | Not used for the demo. The guide shows it as an optional `-DEXTRA_CONF_FILE` |

## Design

### Zephyr version

The repo stays on v4.4.0. A move to v4.4.2 was tried in Phase 0. The apps built and
Twister passed, but the `z4.4.2-sdk1.0.1` images ship without Renode, so the Renode
workflow failed. v4.4.0 also has an exact context7 index, and v4.4.2 has none, so on
v4.4.0 context7 and `zephyr-tree` serve the same version. The patch fixes in v4.4.2 are
not needed by anything in this repo.

Move to a newer version once its image has Renode and context7 has indexed it. Check both
before the bump, and run all four CI workflows after it.

The version is written in seven places, and a bump has to change all of them in one
commit:

| Place | What holds the version |
|---|---|
| `.devcontainer/devcontainer.json` | image tag, `ZEPHYR_BASE` |
| `.devcontainer/macos/devcontainer.json` | image tag, `ZEPHYR_BASE` |
| `.github/workflows/build.yml` | CI image tag |
| `.github/workflows/renode.yml` | CI image tag |
| `.github/workflows/tests.yml` | CI image tag |
| `.mcp.json` | `zephyr-tree` mount paths |
| `CLAUDE.md` | the "Looking things up" section, including the context7 library ID, which follows the closest indexed tag |

The guide repeats this table as its bump checklist. A missed entry serves docs from one
version while the build uses another, and nothing fails loudly when that happens.

### MCP servers

`.mcp.json` in the repo root, committed:

```json
{
  "mcpServers": {
    "context7": {
      "type": "http",
      "url": "https://mcp.context7.com/mcp"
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
- The committed `context7` entry has no key, so it works for anyone who clones the repo.
  A key goes in a local-scope entry with the same name, as described in
  [Before you start](#before-you-start). The header format is
  `Authorization: Bearer <key>`, from the `upstash/context7` README.
- `mcp/filesystem` is the reference filesystem server published on Docker Hub.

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

### Why both servers

context7 is quick to search and covers the whole Zephyr docs site. Its tools are
`resolve-library-id` and `query-docs`. A version can be asked for in the library ID. If
that tag isn't indexed, context7 still answers, from "a newer release of the same line,
or the library's current documentation", and reports which version it served
(context7.com/docs/api-guide, read 2026-12-15).

A search on 2026-12-15 showed `/zephyrproject-rtos/zephyr` with `main` as its default
branch and these versions indexed: v4.5.0, v4.4.0, v4.3.0, v4.2.1, v4.1.0, v4_0_0 and
v3_7_0. v4.4.0 is among them, so the pinned ID `/zephyrproject-rtos/zephyr/v4.4.0`
matches the build exactly. An unindexed version could fall through to newer docs, which
is one reason the repo stays on v4.4.0.

`zephyr-tree` is slower to browse but is exactly the tree the build uses. The rule is to
ask context7 with the pinned ID, then confirm the signature, binding or board file in
`zephyr-tree`. Keep the second step even when context7 looks certain, because a version
mismatch looks exactly like a correct answer. When the repo bumps Zephyr, recheck the
indexed versions and update the pinned ID.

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

Twister uses the same container with `west twister ... -O /tmp/tw --clobber-output`, as
`CLAUDE.md` requires, because Twister's output rotation fails on the Windows bind mount.

The build directory is on the bind mount, so Claude Code reads `build_*/zephyr/.config`
and `zephyr.dts` from Windows with its own Read tool. No MCP server is needed for that.

The container runs as root, like the devcontainer, so build output on the bind mount is
owned by root. Docker Desktop on Windows hides this. On a Linux host, add
`--user "$(id -u):$(id -g)"` or the build folders need `sudo` to delete. The guide
notes this for anyone repeating the setup on Linux.

When the devcontainer is open, `docker exec <id> bash -lc '...'` works too, as
`CLAUDE.md` says.

### Formatting command

CI checks formatting with `clang-format` 20.1.8 and the image has 18.1.3, so formatting
runs in a throwaway Python container at the pinned version:

```powershell
docker run --rm -v "${PWD}:/src" -w /src python:3.12-slim `
  sh -c "pip install -q clang-format==20.1.8 && clang-format -i apps/mcp_demo/src/main.c"
```

Phase 3 runs it after writing `main.c`, then runs the same tool with
`--dry-run --Werror`, the way `lint.yml` does.

### The demo app

```
apps/mcp_demo/
  CMakeLists.txt                                  same shape as apps/renode-test
  prj.conf                                        CONFIG_GPIO, CONFIG_LOG, CONFIG_PRINTK, board-neutral
  sample.yaml                                     Twister scenario, native_sim only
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

`sample.yaml` puts the demo in CI on purpose, through the `west twister -T apps/` run in
`tests.yml`. It restricts the scenario to `native_sim/native` with `platform_allow` and
`integration_platforms`, and uses a console harness that waits for a few toggle lines.
That keeps the CI cost to a few seconds and stops Twister from trying the ESP32 overlay.

### CLAUDE.md changes

Already done, in the same commit as this revision: the `docker exec` example now uses
`/workspaces/zephyr-docs-workspace-mcp`.

Phase 3 appends this section after "House style", and nothing above it changes:

```markdown
## Looking things up

Zephyr moves fast and memory is often a version behind. This repo builds against
v4.4.0. Before writing firmware code:

- **APIs and Kconfig:** ask `context7` for library `/zephyrproject-rtos/zephyr/v4.4.0`,
  then confirm the exact signature in `zephyr-tree` under `include/`. Check which
  version context7 says it served, because it falls back to newer docs without failing.
- **Devicetree bindings:** read the binding YAML in `zephyr-tree` under `dts/bindings/`.
  The Windows tree in `~/zephyrproject` is older, so don't use it.
- **Board files:** read them in `zephyr-tree` under `boards/` before writing an overlay.

When a build fails or behaves oddly, read what the build produced before changing code:

- `<build>/zephyr/.config` for the final Kconfig values
- `<build>/zephyr/zephyr.dts` for the merged devicetree
- `<build>/zephyr/include/generated/zephyr/devicetree_generated.h` for node identifiers
  and what `DT_ALIAS()` resolves to

Format C and C++ with the pinned clang-format container in
`docs/guides/mcp-workflow.md`, not the image's own clang-format.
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

Session A, the one that wrote this RFC, runs Phases 0 and 1 and then starts Sessions B
and C in the Claude desktop app, each with its phase's instructions. The user's part is
to approve the project MCP servers when Session B first starts, and to check each
session's result when it reports back.

| Phase | Session | Work | Done when |
|---|---|---|---|
| 0 Preflight | A | Run the [build command](#build-command) on the existing `apps/emul-shell-gpio` for `native_sim/native` and `esp32s3_devkitc/esp32s3/procpu --no-sysbuild`, and run Twister on `apps/`. Done, see [Phase 0 result](#phase-0-result) | Both builds and Twister pass on v4.4.0 |
| 1 Config | A | Done, see [Phase 1 result](#phase-1-result). Ask before each image pull in [Before you start](#before-you-start). Write `.mcp.json`. Remove the broken user-level `zephyr-docs` entry with `claude mcp remove zephyr-docs -s user` | File written, images pulled |
| 2 MCP smoke test | B (new) | Done, see [Phase 2 result](#phase-2-result). Approve the project servers. `/mcp` shows both connected. One context7 query for `/zephyrproject-rtos/zephyr/v4.4.0`, noting which version it served, and one `zephyr-tree` file read | Both return real content, and the served context7 version is recorded |
| 3 Build the app | B | Done, see [Phase 3 result](#phase-3-result). U1 and U2, then write `apps/mcp_demo`, format it, build both boards, run `native_sim`. Append the `CLAUDE.md` section | Both builds pass. `zephyr.exe --stop_at=5` prints about 5 toggle lines. Twister passes on `apps/`. The lint check passes |
| 4 Inspect | B | Done, see [Phase 4 result](#phase-4-result). U3 and U4 | The report matches the files. The U4 cause is named correctly |
| 5 Guide | C (new) | Done, see [Phase 5 result](#phase-5-result). Write `docs/guides/mcp-workflow.md` from what actually ran in Phases 0 to 4, including the version bump checklist and the Linux ownership note. Then follow it in a fresh session as a check | A fresh session follows the guide and reaches Phase 4's result without help |

The guide is written last on purpose, so that it holds commands that ran, not this
RFC's guesses.

### Phase 0 result

Phase 0 first ran as a bump to v4.4.2. Locally, `emul-shell-gpio` built for both boards
and Twister passed. After the push, CI's Renode workflow failed because the v4.4.2 image
has no Renode, so the bump was reverted. The same checks then ran again on v4.4.0, with
the results in the commit that reverted it.

### Phase 1 result

- `mcp/filesystem` (created 2025-06-16, runs `node /app/dist/index.js` as root) and
  `python:3.12-slim` are pulled.
- A direct MCP probe of the `zephyr-tree` command started the server, listed its tools
  and read `/sdks/v4.4.0/zephyr/dts/bindings/led/gpio-leds.yaml`. The server also
  offers write tools, such as `write_file` and `edit_file`, which fail on the read-only
  mount.
- `.mcp.json` is written as designed. `claude mcp list` shows `zephyr-tree` as
  "Pending approval" until a session approves it, and shows one `context7`, connected,
  which is the keyed local-scope entry.
- The user-level `zephyr-docs` server is removed with `claude mcp remove zephyr-docs -s user`.

### Phase 2 result

- Both servers were connected at session start. The `zephyr-tree` tools load deferred,
  so they are fetched with ToolSearch before the first call. `list_allowed_directories`
  shows the four `/sdks/v4.4.0/zephyr/...` folders from `.mcp.json`.
- context7 `query-docs` with `/zephyrproject-rtos/zephyr/v4.4.0` returned
  `GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios)` and `gpio_pin_configure_dt()` from
  `blob/v4.4.0/doc/hardware/peripherals/gpio.rst`, and a `gpio_pin_toggle_dt()` blink loop
  from `context7.com/zephyrproject-rtos/zephyr/llms.txt`.
- context7 does not print which version it served. The only evidence is each snippet's
  source URL: the `gpio.rst` snippets say v4.4.0, the `llms.txt` ones carry no version.
  Passing `version: v4.4.0` as well changed nothing. So the toggle call was confirmed in
  `zephyr-tree` before use.
- `zephyr-tree` read v4.4.0 `include/zephyr/drivers/gpio.h`: `struct gpio_dt_spec` at
  line 296 (`port`, `pin`, `dt_flags`), `GPIO_DT_SPEC_GET` at 376, `gpio_is_ready_dt` at
  854, `gpio_pin_configure_dt` at 1066 and `int gpio_pin_toggle_dt(const struct
  gpio_dt_spec *spec)` at 1755. The file is 61 KB, so Claude Code saved the result to a
  file and the definitions were found with `grep` on it.
- `zephyr-tree` read `dts/bindings/led/gpio-leds.yaml`: the child binding requires only
  `gpios`, a `phandle-array`.
- Every call is in `docs/notes/mcp-workflow-log.md`.

### Phase 3 result

- U1: every API in `main.c` was asked of context7 and then found in the v4.4.0 headers.
  `GPIO_DT_SPEC_GET`, `struct gpio_dt_spec`, `gpio_is_ready_dt`, `gpio_pin_configure_dt`
  and `gpio_pin_toggle_dt` are in `gpio.h`, and `LOG_MODULE_REGISTER`, `LOG_INF` and
  `LOG_ERR` in `logging/log.h`, both read through `zephyr-tree`. `k_msleep` is at
  `kernel.h:702`. `kernel.h` is too big to read usefully through `zephyr-tree`, whose
  `search_files` matches file names, not content, so it was grepped on the same volume.
- U2: `esp32s3_devkitc_procpu.dts` enables `gpio0` and `gpio1` and has no `led0`. The
  overlay uses `<&gpio0 14 GPIO_ACTIVE_HIGH>`. The older `emul-shell-gpio` overlay's
  `&gpio` also works, because `/soc/gpio` is a `gpio-map` nexus over both controllers,
  but the board file names `gpio0`.
- `apps/mcp_demo` is written as designed. clang-format 20.1.8 changed nothing, and the
  `--dry-run --Werror` check passes on every tracked C file plus `main.c`.
- Both builds pass: `native_sim/native` and `esp32s3_devkitc/esp32s3/procpu --no-sysbuild`
  (FLASH 136400 B, 1.63%). `zephyr.exe --stop_at=5` prints five toggle lines, at 0, 1.01,
  2.02, 3.03 and 4.04 s.
- Twister on `apps/`: 2 of 2 executed test configurations passed (100.00%), 0 built (not
  run), 0 failed, 0 errored, with no warnings in 33.71 seconds.
- `devicetree_generated.h` is at `<build>/zephyr/include/generated/zephyr/`, as written.
- The "Looking things up" section was blocked by auto mode in Session B, then added by
  Session A with the Edit tool. It differs from the block above in three places, from
  what Phases 2 and 3 found: context7 does not report the version it served, board node
  labels come from the board files, and it gives the pinned clang-format command.

### Phase 4 result

- U3, `native_sim/native`: `CONFIG_GPIO=y`, `led0` is `/leds/led_0`, controller
  `/gpio_emul` (`zephyr,gpio-emul`), pin 10. `esp32s3_devkitc/esp32s3/procpu`:
  `CONFIG_GPIO=y`, `led0` is `/leds/led_0`, controller `/soc/gpio/gpio@60004000`
  (`gpio0`, `espressif,esp32-gpio`), pin 14. `devicetree_generated.h` agrees for both.
- U3 also showed that v4.4.0 `native_sim.dts` already has `gpio0: gpio_emul`, a
  `/leds/led_0` on pin 0 and the `led0` alias. The overlay copied from `emul-shell-gpio`
  merges into those nodes, so all it changes is the pin, `ngpios` and the interrupt
  properties.
- U4: an extra overlay in the ignored `build_u4/` with `/delete-property/ led0;` in
  `aliases`, passed through `-DEXTRA_DTC_OVERLAY_FILE`. dtc passes and `main.c` fails to
  compile: `DT_N_ALIAS_led0_P_gpios_IDX_0_VAL_pin` and
  `__device_dts_ord_DT_N_ALIAS_led0_P_gpios_IDX_0_PH_ORD` are undeclared. The merged
  `zephyr.dts` has no `led0` in `aliases` but keeps the node, `devicetree_generated.h`
  defines no `DT_N_ALIAS_led0`, and the `gpio-leds` binding is satisfied because it does
  not cover aliases. Cause: the missing alias, not the node, controller or binding. The
  compiler's "did you mean `DT_N_S_leds_S_led_0_P_gpios_IDX_0_VAL_pin`" points at the
  intact node. `build_u4` was deleted afterwards.

### Phase 5 result

- Session C wrote `docs/guides/mcp-workflow.md`. Its usage limit stopped it after it had
  checked `claude mcp list`, one context7 query, three `zephyr-tree` calls, and the
  PowerShell forms of the `native_sim` build and run. It corrected one line, the last
  line of the build output.
- Session A ran the rest of the guide's commands as written, in their Git Bash form:
  the `native_sim` build (`[105/105]`, exit 0), the `native_sim` run (five LED lines,
  "Stopped at 5.010s"), the ESP32-S3 build (overlay found, `FLASH: 136400 B`, 1.63%),
  Twister on `apps/` (2 of 2 configurations passed), the lint check (`LINT_OK`), and
  the U3 grep (pins 10 and 14, `DT_N_ALIAS_led0` is `DT_N_S_leds_S_led_0` in both).
  Every output matched the guide, so it needed no further change.
- `docs/README.md` indexes `guides/mcp-workflow.md`.

## Acceptance

- `west twister -T apps/ -p native_sim -O /tmp/tw --clobber-output` passes on v4.4.0,
  locally, and the `tests.yml` run on GitHub passes for the same commit.
- `esp32s3_devkitc/esp32s3/procpu --no-sysbuild` builds.
- `clang-format` 20.1.8 with `--dry-run --Werror` passes on every C and C++ file.
- `/mcp` in a fresh session shows `context7` and `zephyr-tree` connected.
- `CLAUDE.md` keeps every line it had, apart from the path fix, and gains only the new
  section.
- `docs/README.md` indexes `rfc/` and `guides/`.
- No em dashes, and no company or private repository names (house style).

## Out of scope

- Flashing real hardware. The ESP32 target is build-only, like CI.
- Adding `mcp_demo` to the `build.yml` board matrix.
- Updating `~/zephyrproject` on Windows.

## Decisions

1. The broken user-level `zephyr-docs` server is removed in Phase 1, not fixed. It
   lives in `~/.claude.json`, outside this repo, and `zephyr-tree` replaces it.
2. context7 uses an API key, stored in a local-scope server entry in `~/.claude.json`
   and never in the repo. The key was checked on 2026-12-15 with a search call that
   returned HTTP 200. context7 is pinned to v4.4.0, the same version the build uses.
3. The Zephyr version stays v4.4.0 in the seven places listed under
   [Zephyr version](#zephyr-version). v4.4.2 was tried and reverted, because its images
   have no Renode.
4. Session A starts Sessions B and C itself, so the user approves and reviews but does not
   type the phase instructions. The guide from Phase 5 still has to work for someone
   driving every phase by hand.
5. The repo is on GitHub, and git pushes over SSH. CI runs on every push, so the
   Twister summary for acceptance comes from the `tests.yml` run.
