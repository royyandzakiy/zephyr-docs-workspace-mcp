# Contributing

For anyone proposing a change to this template: a fix to an app, the devcontainer
config, CI or the docs.

## Getting an environment

Docker is the only prerequisite. Open the repo in VS Code and run **Dev Containers:
Reopen in Container**, see the [README](README.md#getting-started).

## Before you open a pull request

1. **Build it.** Kconfig, devicetree and the Twister harness only show up in a real
   build, so run the same command CI runs:

   ```bash
   west twister -T apps/ -p native_sim -O /tmp/tw --clobber-output
   ```

   If you touched board files, also build for that board, as in
   [`build.yml`](.github/workflows/build.yml).

2. **Format it.** CI checks this:

   ```bash
   git ls-files '*.c' '*.h' '*.cpp' '*.hpp' | xargs clang-format -i
   ```

3. **Report the numbers from the run**, not an impression of it. Paste the Twister
   summary line.

## Code style

C and C++ are 4 spaces, no tabs, 100 columns, recorded in [`.editorconfig`](.editorconfig)
and [`.clang-format`](.clang-format). That differs from Zephyr upstream, which uses tabs,
and is deliberate.

Keep each app's `prj.conf` board-neutral. Anything that only exists on some boards (RTT,
a specific driver, a pin) goes in `apps/<app>/boards/<board>.conf` or `.overlay`, so the
app still builds on native_sim.

Comments state the decision and its reason in one or two lines: what a line or setting
does, and what it is required for. No investigation history, no narration, no comments
that only restate the code. Where a line exists to avoid a specific bug, say what the
tempting wrong version does and what it costs.

## Writing docs

- **No em dashes**, anywhere, in code comments, docs or commit messages. Use a comma, a
  spaced hyphen, parentheses, or two sentences.
- **One owner per fact.** The README owns the quick start. `docs/` owns how each piece
  works in detail. Where they would overlap, the README links.
- **Keep it agnostic.** The template names no company, customer or private repository.
  Examples use placeholders such as `my-app` and `git@github.com:me/zephyr-fork.git`.
