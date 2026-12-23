# Writing Zephyr firmware with Claude Code and two MCP servers

How to set up and repeat the workflow that wrote `apps/mcp_demo`: Claude Code looks up
Zephyr APIs, bindings and board files through two MCP servers before it writes code, and
reads the build output afterwards to check what the build really did.

Everything here ran on Windows 11 with Docker Desktop and Claude Code, against Zephyr
v4.4.0 and Zephyr SDK 1.0.1. Windows runs only Claude Code and Docker. The build, the
MCP server for the Zephyr tree and the formatter all run in containers.

## 1. The two servers

| Server | What it is | Use it for |
|---|---|---|
| `context7` | Hosted docs search at `https://mcp.context7.com/mcp`. Tools: `resolve-library-id`, `query-docs` | Finding the right API or doc page fast, with a pinned library ID `/zephyrproject-rtos/zephyr/v4.4.0` |
| `zephyr-tree` | The `mcp/filesystem` image, reading the Zephyr v4.4.0 tree from the `zephyr-sdks` Docker volume, read-only | Confirming the exact signature, binding or board file in the tree the build uses |

Use both, in that order. context7 is quick but does not say which version it served:
some snippets come from `blob/v4.4.0/...` URLs, others from an unversioned `llms.txt`.
`zephyr-tree` is slower to browse but is exactly what the build compiles against. A
version mismatch looks just like a correct answer, so the `zephyr-tree` check is never
skipped.

Reading build output (`.config`, `zephyr.dts`, generated headers) needs no MCP server.
The build folders are on the bind mount, so Claude Code reads them with its own tools.

## 2. One-time setup

### Docker Desktop first

Start Docker Desktop **before** starting Claude Code. `zephyr-tree` is a `docker run`
that Claude Code launches at session start, and with Docker down it fails with
"Connection closed" and nothing else.

### Images and volume

The Zephyr trees and the SDK live in the `zephyr-sdks` volume, which the devcontainer
image's setup fills (see the zephyr-devcontainer repo). Check it holds v4.4.0:

```powershell
docker run --rm -v zephyr-sdks:/s:ro python:3.12-slim ls /s
```

The list should include `v4.4.0` and `toolchains`. Then pull the images. All are public,
so no login is needed:

```powershell
docker pull ghcr.io/royyandzakiy/zephyr-devcontainer-devel:z4.4.0-sdk1.0.1
```

```powershell
docker pull mcp/filesystem
```

```powershell
docker pull python:3.12-slim
```

| Image | Used for |
|---|---|
| `ghcr.io/royyandzakiy/zephyr-devcontainer-devel:z4.4.0-sdk1.0.1` | build, run, Twister |
| `mcp/filesystem` | `zephyr-tree` server |
| `python:3.12-slim` | clang-format 20.1.8, the version CI pins |

### `.mcp.json`

Committed in the repo root, so every clone gets both servers:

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
        "/sdks/v4.4.0/zephyr"
      ]
    }
  }
}
```

`zephyr-tree` sees the whole Zephyr tree, because Kconfig files are spread over all of it.
The modules next to it are outside. Paths passed to it are container paths such as
`/sdks/v4.4.0/zephyr/include/...`, not the `/workdir/zephyr-sdks/...` paths the build
container uses.

### OpenCode

`opencode.json` holds the same two servers for OpenCode, and
`.opencode/plugins/check-kconfig.js` runs the Kconfig check from section 3 after every
file edit and shell command. Start Docker Desktop first here too. OpenCode remembers a
server that failed to start, so check with `opencode mcp list`.

### Approve the project servers

The first time Claude Code starts in this repo it asks whether to use the servers in
`.mcp.json`. Approve both. Until then they show as "Pending approval".

### Optional: a context7 API key

context7 works without a key at a low, unpublished rate limit. A free key from the
dashboard at `context7.com` gives a higher one and avoids HTTP 429. The key goes in a
local-scope entry with the same name, which overrides the keyless one for you only and
is stored in `~/.claude.json`, never in the repo. Run from the repo root:

```powershell
claude mcp add --transport http -s local context7 https://mcp.context7.com/mcp --header "Authorization: Bearer <key>"
```

Then start a new Claude Code session so it loads the entry.

### Check it

From the repo root:

```powershell
claude mcp list
```

Expect `context7: https://mcp.context7.com/mcp (HTTP) - ✔ Connected` and a
`zephyr-tree: docker run -i --rm --mount ...` line. Only one `context7` is listed even
with a key, because the local entry replaces the project one.

`zephyr-tree` can still show "⏸ Pending approval" here after a session has approved and
used it, because the approval is recorded per client. Inside a session, `/mcp` is the
check that counts: both servers must show as connected. As a last check, ask Claude to
call `list_allowed_directories` on `zephyr-tree`; it should print
`/sdks/v4.4.0/zephyr`.

## 3. Commands

All commands run from the repo root. Build folders are named `build_<something>` inside
the app, which `.gitignore` already ignores (`apps/**/build*/`).

### Set up the shell

The build container needs the repo mounted, the SDK volume mounted and three variables,
because the image does not set `ZEPHYR_BASE` itself. Define it once per shell.

PowerShell:

```powershell
$Z = @(
  'run', '--rm',
  '-v', "${PWD}:/workspaces/zephyr-docs-workspace-mcp",
  '-v', 'zephyr-sdks:/workdir/zephyr-sdks',
  '-e', 'ZEPHYR_BASE=/workdir/zephyr-sdks/v4.4.0/zephyr',
  '-e', 'ZEPHYR_SDK_INSTALL_DIR=/workdir/zephyr-sdks/toolchains/zephyr-sdk-1.0.1',
  '-e', 'ZEPHYR_TOOLCHAIN_VARIANT=zephyr',
  '-w', '/workspaces/zephyr-docs-workspace-mcp',
  'ghcr.io/royyandzakiy/zephyr-devcontainer-devel:z4.4.0-sdk1.0.1'
)
```

Then each command is `docker @Z <command>`.

Git Bash. `MSYS_NO_PATHCONV=1` stops Git Bash from turning `/workdir/...` arguments into
Windows paths, and `$(pwd -W)` gives Docker the `C:/...` form of the repo path. The repo
path must not contain spaces, since `$Z` is split on them:

```bash
export MSYS_NO_PATHCONV=1
Z="docker run --rm -v $(pwd -W):/workspaces/zephyr-docs-workspace-mcp -v zephyr-sdks:/workdir/zephyr-sdks -e ZEPHYR_BASE=/workdir/zephyr-sdks/v4.4.0/zephyr -e ZEPHYR_SDK_INSTALL_DIR=/workdir/zephyr-sdks/toolchains/zephyr-sdk-1.0.1 -e ZEPHYR_TOOLCHAIN_VARIANT=zephyr -w /workspaces/zephyr-docs-workspace-mcp ghcr.io/royyandzakiy/zephyr-devcontainer-devel:z4.4.0-sdk1.0.1"
```

Then each command is `$Z <command>`.

If the devcontainer is open, `docker exec <id> bash -lc 'cd /workspaces/zephyr-docs-workspace-mcp && <command>'`
works too, with the id from `docker ps`.

### Build for native_sim

```powershell
docker @Z west build -s apps/mcp_demo -d apps/mcp_demo/build_native_sim -p always -b native_sim/native
```

```bash
$Z west build -s apps/mcp_demo -d apps/mcp_demo/build_native_sim -p always -b native_sim/native
```

Ends with `[105/105] Running utility command for native_runner_executable` and exit
code 0.

### Run on native_sim

```powershell
docker @Z apps/mcp_demo/build_native_sim/zephyr/zephyr.exe --stop_at=5
```

```bash
$Z apps/mcp_demo/build_native_sim/zephyr/zephyr.exe --stop_at=5
```

```
*** Booting Zephyr OS build v4.4.0 ***
[00:00:00.000,000] <inf> mcp_demo: Blinking gpio_emul pin 10 on native_sim/native
[00:00:00.000,000] <inf> mcp_demo: LED on
[00:00:01.010,000] <inf> mcp_demo: LED off
[00:00:02.020,000] <inf> mcp_demo: LED on
[00:00:03.030,000] <inf> mcp_demo: LED off
[00:00:04.040,000] <inf> mcp_demo: LED on

Stopped at 5.010s
```

The real output has ANSI colour codes around each log line.

### Build for the ESP32-S3 DevKitC

Build only, like CI. `--no-sysbuild` skips MCUboot.

```powershell
docker @Z west build -s apps/mcp_demo -d apps/mcp_demo/build_esp32s3 -p always -b esp32s3_devkitc/esp32s3/procpu --no-sysbuild
```

```bash
$Z west build -s apps/mcp_demo -d apps/mcp_demo/build_esp32s3 -p always -b esp32s3_devkitc/esp32s3/procpu --no-sysbuild
```

The log shows `Found devicetree overlay: .../boards/esp32s3_devkitc_esp32s3_procpu.overlay`
and a memory table with `FLASH: 136400 B` (1.63%).

To add the repo's debug Kconfig to any build, append
`-- -DEXTRA_CONF_FILE=/workspaces/zephyr-docs-workspace-mcp/debug-overlay.conf`.

### Twister

Always pass `-O /tmp/<name> --clobber-output`: Twister rotates its output folder on
every run, and that fails on the Windows bind mount. `/tmp/tw` is inside the throwaway
container, so the reports go with it.

```powershell
docker @Z west twister -T apps/ -p native_sim -O /tmp/tw --clobber-output
```

```bash
$Z west twister -T apps/ -p native_sim -O /tmp/tw --clobber-output
```

Ends with `2 of 2 executed test configurations passed (100.00%)`, for
`app.emul_shell_gpio.pytest` and `app.mcp_demo.blink`. Every `sample.yaml` or
`testcase.yaml` under `apps/` joins this run, and CI's `tests.yml` runs the same.

### Format and lint

CI pins clang-format 20.1.8 and the build image has 18.1, so formatting runs in a Python
container. Format the files you changed:

```powershell
docker run --rm -v "${PWD}:/src" -w /src python:3.12-slim sh -c "pip install -q --root-user-action=ignore clang-format==20.1.8 && clang-format -i apps/mcp_demo/src/main.c"
```

```bash
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W):/src" -w /src python:3.12-slim sh -c "pip install -q --root-user-action=ignore clang-format==20.1.8 && clang-format -i apps/mcp_demo/src/main.c"
```

Then the same check `lint.yml` runs. It needs `git` for `git ls-files`, which the
image lacks, and `safe.directory` because the mount's owner is not root. A new file that
is not committed yet is not in `git ls-files`; add `git add` first or name it after
`git ls-files`.

```powershell
docker run --rm -v "${PWD}:/src" -w /src python:3.12-slim sh -c "apt-get -qq update >/dev/null && apt-get -qq install -y git >/dev/null 2>&1; git config --global --add safe.directory /src; pip install -q --root-user-action=ignore clang-format==20.1.8 && git ls-files '*.c' '*.h' '*.cpp' '*.hpp' | xargs -r clang-format --dry-run --Werror && echo LINT_OK"
```

```bash
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W):/src" -w /src python:3.12-slim sh -c "apt-get -qq update >/dev/null && apt-get -qq install -y git >/dev/null 2>&1; git config --global --add safe.directory /src; pip install -q --root-user-action=ignore clang-format==20.1.8 && git ls-files '*.c' '*.h' '*.cpp' '*.hpp' | xargs -r clang-format --dry-run --Werror && echo LINT_OK"
```

Prints `LINT_OK` when clean, and the offending lines otherwise.

### Check CONFIG_ names

A build stops on an unknown option that is set in a `.conf`. It says nothing about one in
a comment, a doc or an answer. This checks every `CONFIG_` name in the repo against the
Kconfig files of the Zephyr version in `.mcp.json`:

```powershell
python scripts/check_kconfig.py
```

It prints nothing when clean. The first run reads the `zephyr-sdks` volume and caches the
names in `.cache/`. `tests.yml` runs the same check. To see where an option is defined:

```powershell
python scripts/check_kconfig.py --show CONFIG_ASSERT
```

It proves that a name exists, not that a claim about it is right. For a default or a
dependency, open the printed file in `zephyr-tree`. A name that is right to mention but is
not a Zephyr option goes in `scripts/kconfig-allow.txt` with its reason.

## 4. Use cases

Each recipe gives the prompt, the calls Claude should make, and what a good answer
looked like for `apps/mcp_demo`. If Claude answers from memory without the calls, say so
and ask again; the point is the lookup.

### U1: look up an API before using it

Prompt:

> Before writing main.c, look up how to get the led0 LED as a gpio_dt_spec and toggle
> it. Ask context7 with library /zephyrproject-rtos/zephyr/v4.4.0, then confirm each
> signature in zephyr-tree under include/. Say which snippets came from a v4.4.0 URL.

Calls:

1. `zephyr-tree` tools load deferred, so Claude fetches them first with ToolSearch,
   for example `select:mcp__zephyr-tree__read_file,mcp__zephyr-tree__list_directory,mcp__zephyr-tree__search_files`.
2. context7 `query-docs`, `libraryId` `/zephyrproject-rtos/zephyr/v4.4.0`, `language`
   `C`, query `GPIO_DT_SPEC_GET macro and gpio_pin_toggle_dt function to blink an LED from the led0 devicetree alias`.
   No `resolve-library-id` is needed with a pinned ID.
3. `zephyr-tree` `read_file` on `/sdks/v4.4.0/zephyr/include/zephyr/drivers/gpio.h`.

A good answer:

- context7 returns `GPIO_DT_SPEC_GET(LED0_NODE, gpios)` and
  `gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE)` from
  `blob/v4.4.0/doc/hardware/peripherals/gpio.rst`, and the
  `gpio_pin_toggle_dt(&led); k_msleep(1000);` loop only from the unversioned `llms.txt`.
  So the toggle call needs the tree check.
- From `gpio.h` (v4.4.0): `struct gpio_dt_spec` at line 296 (`port`, `pin`,
  `dt_flags`), `GPIO_DT_SPEC_GET` at 376, `gpio_is_ready_dt` at 854,
  `gpio_pin_configure_dt` at 1066, `int gpio_pin_toggle_dt(const struct gpio_dt_spec *spec)`
  at 1755.

`gpio.h` is 61 KB, too big to show inline, so Claude Code saves the result to a file and
greps it. `read_file` has no line range. Files much bigger than that, like `kernel.h`, are
easier to grep on the volume directly:

```powershell
docker run --rm -v zephyr-sdks:/s:ro python:3.12-slim grep -n "static inline int32_t k_msleep" /s/v4.4.0/zephyr/include/zephyr/kernel.h
```

`search_files` matches file names, not content: `path`
`/sdks/v4.4.0/zephyr/include/zephyr/logging`, `pattern` `log.h` finds `log.h`.

### U2: write an overlay from the real binding and board files

Prompt:

> Write boards/esp32s3_devkitc_esp32s3_procpu.overlay with a led0 alias on GPIO14.
> Read the gpio-leds binding and the DevKitC board DTS in zephyr-tree first, and take the
> GPIO controller label from the board file.

Calls:

1. `zephyr-tree` `read_file` on `/sdks/v4.4.0/zephyr/dts/bindings/led/gpio-leds.yaml`
   (it is under `led/`, not `gpio/`).
2. `list_directory` on `/sdks/v4.4.0/zephyr/boards/espressif/esp32s3_devkitc`.
3. `read_file` on `.../esp32s3_devkitc/esp32s3_devkitc_procpu.dts`.

A good answer:

- The binding is `compatible: "gpio-leds"`, and its child node requires only `gpios`, a
  `phandle-array`. `label` is allowed.
- The board DTS enables `&gpio0` and `&gpio1`, has `sw0` on `gpio0` pin 0, and defines
  no `leds` node and no `led0`. So the overlay adds both, with
  `gpios = <&gpio0 14 GPIO_ACTIVE_HIGH>`.
- If an older overlay writes `&gpio 14`, that works too: `/soc/gpio` is a `gpio-map`
  over both controllers. The board file names `gpio0`, so use that.

### U3: confirm what the build resolved

Build both boards first (section 3). Prompt:

> For build_native_sim and build_esp32s3 in apps/mcp_demo, report CONFIG_GPIO from
> .config, and the led0 alias, its node path, controller and pin from zephyr.dts. Check
> devicetree_generated.h agrees. Read the files, don't guess.

Calls: none to MCP. Claude reads `<build>/zephyr/.config`, `<build>/zephyr/zephyr.dts`
and `<build>/zephyr/include/generated/zephyr/devicetree_generated.h` with its own tools.
The same check by hand, in the build container:

```powershell
docker @Z bash -c 'cd apps/mcp_demo; for b in build_native_sim build_esp32s3; do echo "== $b"; grep -n "^CONFIG_GPIO=\|^CONFIG_GPIO_EMUL=\|^CONFIG_GPIO_ESP32=" $b/zephyr/.config; grep -n "led0 = \|led_0 {\|gpios = \|gpio_emul {\|gpio0: gpio@" $b/zephyr/zephyr.dts; grep -n "define DT_N_ALIAS_led0 \|led_0_P_gpios_IDX_0_PH \|led_0_P_gpios_IDX_0_VAL_pin " $b/zephyr/include/generated/zephyr/devicetree_generated.h; done'
```

```bash
$Z bash -c 'cd apps/mcp_demo; for b in build_native_sim build_esp32s3; do echo "== $b"; grep -n "^CONFIG_GPIO=\|^CONFIG_GPIO_EMUL=\|^CONFIG_GPIO_ESP32=" $b/zephyr/.config; grep -n "led0 = \|led_0 {\|gpios = \|gpio_emul {\|gpio0: gpio@" $b/zephyr/zephyr.dts; grep -n "define DT_N_ALIAS_led0 \|led_0_P_gpios_IDX_0_PH \|led_0_P_gpios_IDX_0_VAL_pin " $b/zephyr/include/generated/zephyr/devicetree_generated.h; done'
```

A good answer:

| | `native_sim/native` | `esp32s3_devkitc/esp32s3/procpu` |
|---|---|---|
| `.config` | `CONFIG_GPIO=y`, `CONFIG_GPIO_EMUL=y` | `CONFIG_GPIO=y`, `CONFIG_GPIO_ESP32=y` |
| `led0` alias | `led0 = &demo_led;` | `led0 = &demo_led;` |
| node | `/leds/led_0` | `/leds/led_0` |
| `gpios` | `< &emul_gpio 0xa 0x0 >` | `< &gpio0 0xe 0x0 >` |
| controller | `/gpio_emul`, `zephyr,gpio-emul` | `/soc/gpio/gpio@60004000` (`gpio0`), `espressif,esp32-gpio` |
| pin | 10 | 14 |
| generated header | `DT_N_ALIAS_led0` is `DT_N_S_leds_S_led_0`, pin 10 | `DT_N_ALIAS_led0` is `DT_N_S_leds_S_led_0`, pin 14 |

A careful answer also notices that the native_sim node reads `led0: demo_led: led_0`,
with two labels. v4.4.0 `native_sim.dts` (read it in `zephyr-tree` under
`boards/native/native_sim/`) already has `gpio0: gpio_emul`, a `led_0` on pin 0 and the
`led0` alias, so the app's overlay merges into those nodes and only moves the LED to pin
10.

### U4: diagnose a broken devicetree

Break a scratch build, never the app. Make `apps/mcp_demo/build_u4/no_led0.overlay`
(the folder is git-ignored) with:

```dts
/ {
    aliases {
        /delete-property/ led0;
    };
};
```

Build with it. The overlay path is the container path:

```powershell
docker @Z west build -s apps/mcp_demo -d apps/mcp_demo/build_u4 -b native_sim/native -- -DEXTRA_DTC_OVERLAY_FILE=/workspaces/zephyr-docs-workspace-mcp/apps/mcp_demo/build_u4/no_led0.overlay
```

```bash
$Z west build -s apps/mcp_demo -d apps/mcp_demo/build_u4 -b native_sim/native -- -DEXTRA_DTC_OVERLAY_FILE=/workspaces/zephyr-docs-workspace-mcp/apps/mcp_demo/build_u4/no_led0.overlay
```

dtc passes and the compile of `main.c` fails:

```
error: '__device_dts_ord_DT_N_ALIAS_led0_P_gpios_IDX_0_PH_ORD' undeclared here (not in a function)
error: 'DT_N_ALIAS_led0_P_gpios_IDX_0_VAL_pin' undeclared here (not in a function);
  did you mean 'DT_N_S_leds_S_led_0_P_gpios_IDX_0_VAL_pin'?
```

Prompt:

> The build in apps/mcp_demo/build_u4 fails. Explain why from build_u4/zephyr/zephyr.dts,
> the generated devicetree header and the gpio-leds binding in zephyr-tree, before
> proposing any change.

A good answer:

- `zephyr.dts` has `aliases` without `led0`, but the node `led0: demo_led: led_0` is
  still there with its `gpios`.
- `devicetree_generated.h` defines no `DT_N_ALIAS_led0` at all, while
  `DT_N_S_leds_S_led_0_P_gpios_IDX_0_VAL_pin` is 10.
- The `gpio-leds` binding is satisfied, since it only requires `gpios` and says nothing
  about aliases. So dtc has no reason to fail, and the C compiler is the first to notice.
- Cause: the missing `led0` alias, not the node, the controller or the binding. Fix:
  restore the alias, or use `DT_NODELABEL(demo_led)`, which the "did you mean" points at.

A poor answer edits `main.c` or the board overlay without reading the generated files.
Delete `apps/mcp_demo/build_u4` afterwards.

## 5. Bumping the Zephyr version

Before the bump, check two things, or stay on the current version:

1. The new devel image has Renode, which `renode.yml` needs. The `z4.4.2-sdk1.0.1` image
   did not.

   ```powershell
   docker run --rm ghcr.io/royyandzakiy/zephyr-devcontainer-devel:<new tag> sh -c "command -v renode renode-test"
   ```

   Both paths must print.
2. context7 has indexed the version. Ask Claude to call `resolve-library-id` for
   `Zephyr` and list the versions shown for `/zephyrproject-rtos/zephyr`. If the new
   tag is missing, context7 serves other docs without saying so.

Then change all of these in one commit. A missed one serves docs from one version while
the build uses another, and nothing fails loudly:

| Place | What holds the version |
|---|---|
| `.devcontainer/devcontainer.json` | image tag, `ZEPHYR_BASE` |
| `.devcontainer/macos/devcontainer.json` | image tag, `ZEPHYR_BASE` |
| `.github/workflows/build.yml` | CI image tag |
| `.github/workflows/renode.yml` | CI image tag |
| `.github/workflows/tests.yml` | CI image tag |
| `.mcp.json` | `zephyr-tree` mount path, also read by `scripts/check_kconfig.py` |
| `opencode.json` | the same mount path for OpenCode |
| `CLAUDE.md` | "Looking things up", including the context7 library ID |

Also update the commands in this guide. Then:

- Make sure the `zephyr-sdks` volume holds the new tree.
- Start a new Claude Code session so `zephyr-tree` mounts the new paths, and check
  `list_allowed_directories`.
- Run the builds, Twister and lint from section 3 locally.
- Push, and check that all four workflows pass: Lint, Build, Tests (native_sim) and
  Renode. `gh run list --limit 4` shows them.

## 6. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `zephyr-tree` fails at session start with "Connection closed" | Docker Desktop was not running when Claude Code started. Start Docker, then start a new session. |
| `zephyr-tree` shows "Pending approval" | The project server is not approved yet. Start Claude Code in the repo and approve it. `claude mcp list` can keep showing this after a session has approved it, so check with `/mcp` inside a session. |
| `zephyr-tree` returns "Access denied" or no such file | The path is outside `/sdks/v4.4.0/zephyr`, or uses `/workdir/zephyr-sdks/...` instead of `/sdks/...`. |
| A `zephyr-tree` read lands in a saved file instead of inline | The file is large, like `gpio.h`. Have Claude grep the saved file, or grep the volume directly (U1). |
| context7 does not say which version it served | It never does. Check each snippet's source URL: `blob/v4.4.0/...` is v4.4.0, `llms.txt` has no version. Confirm in `zephyr-tree`. Passing `version` changes nothing. |
| context7 returns HTTP 429 | The keyless rate limit. Add a key (section 2). |
| Auto mode blocks a shell heredoc that appends to `CLAUDE.md` or another config file | Ask Claude to make the change with its Edit tool instead, which auto mode allowed. |
| Lint in `python:3.12-slim` fails with `git: not found`, or "dubious ownership" | The image has no git, and the mount is not owned by root. Use the lint command in section 3, which installs git and sets `safe.directory`. |
| Twister fails with `OSError: [Errno 39] Directory not empty` | Twister rotating `twister-out/` on the bind mount. Pass `-O /tmp/tw --clobber-output`. |
| Git Bash passes `C:/Program Files/Git/workdir/...` to the container | Path conversion. `export MSYS_NO_PATHCONV=1` and use `$(pwd -W)`. |
| `west build` cannot find Zephyr | `ZEPHYR_BASE` is not set. The image does not set it, so pass it with `-e` as `$Z` does. |
| On a Linux host, build folders need `sudo` to delete | The container runs as root. Add `--user "$(id -u):$(id -g)"` to the `docker run`. Docker Desktop on Windows hides this. |
