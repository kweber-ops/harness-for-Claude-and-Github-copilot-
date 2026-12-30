// c8 plugin for OpenCode 1.x (the generation Google Research's Harness² drives).
//
// OpenCode has no hook files; code in the tool loop is a plugin. This one hands every tool call
// to the same guard.py the other harnesses call from their hooks, so one policy.toml decides
// everywhere. A thrown error stops the call and its message is what the model reads.
//
// It fails open: if the guard is missing, slow or broken, the call goes through. A guard that
// blocks all work when confused gets removed, and this one is a tripwire, not a sandbox.
//
// OpenCode 2 has a different plugin API and does not load this file; see docs/harnesses.md.

import { spawnSync } from "node:child_process"
import { existsSync } from "node:fs"
import { join } from "node:path"

// Where the guard script is, by install layout: tools/sync.py puts it next to its policy file under
// .agents/; Harness² installs the tree's scripts/ directory as it is (and no policy file, so the
// guard then applies its built-in rules).
const GUARD_PATHS = [".agents/plugins/harness-guard/scripts/guard.py", "scripts/guard.py"]

export const HarnessGuard = async ({ directory, worktree }: { directory: string; worktree: string }) => {
  const found = [directory, worktree]
    .filter(Boolean)
    .flatMap((dir) => GUARD_PATHS.map((path) => ({ root: dir, guard: join(dir, path) })))
    .find((candidate) => existsSync(candidate.guard))
  if (!found) return {}
  const { root, guard } = found
  return {
    "tool.execute.before": async (input: { tool: string }, output: { args: unknown }) => {
      const result = spawnSync("python3", [guard, "--harness", "opencode"], {
        input: JSON.stringify({ tool_name: input.tool, tool_input: output.args, cwd: root }),
        encoding: "utf8",
        timeout: 10_000,
      })
      if (result.status === 2) {
        throw new Error((result.stderr || "Blocked by the harness policy.").trim())
      }
    },
  }
}
