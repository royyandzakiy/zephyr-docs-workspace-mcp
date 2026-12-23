// Runs scripts/check_kconfig.py after every tool that can write a file, and hands what it
// finds to the model in that tool's own result, so a made-up CONFIG_ name is fixed at once.
import { spawnSync } from "node:child_process"
import { fileURLToPath } from "node:url"

// From this file, because OpenCode may have been opened in a subfolder.
const ROOT = fileURLToPath(new URL("../..", import.meta.url))
const WRITES = new Set(["write", "edit", "patch", "apply_patch", "shell"])

export default {
  id: "check-kconfig",
  async setup(ctx) {
    await ctx.tool.hook("execute.after", (event) => {
      if (event.status !== "completed" || !WRITES.has(event.tool)) return
      const python = process.platform === "win32" ? "python" : "python3"
      const check = spawnSync(python, ["scripts/check_kconfig.py"], {
        cwd: ROOT, encoding: "utf8", timeout: 60000, windowsHide: true,
      })
      if (check.status === 0) return
      const text = (check.status === 1
        ? "check_kconfig found names that do not exist. Look each one up with "
          + "`python scripts/check_kconfig.py --show NAME`, then fix the file and anything you say about it.\n"
        : "check_kconfig could not run, so CONFIG_ names are not checked. Tell the user.\n")
        + (check.stdout || check.stderr || String(check.error ?? ""))
      event.result = { ...event.result, content: [...(event.result.content ?? []), { type: "text", text }] }
    })
  },
}
