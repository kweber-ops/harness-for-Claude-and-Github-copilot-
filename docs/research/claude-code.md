# Claude Code as a harness

This page is a reference for running Claude Code as a harness, that is, as the program that loads instructions, runs tools and applies permission rules around a model. It covers headless use (non-interactive runs with `claude -p`), the configuration surface (instruction files, skills, subagents, hooks, settings and permissions), provider selection (Claude API, Amazon Bedrock, Claude Platform on AWS and Microsoft Foundry) and what changed in the 2.1.x line.

Checked on 2026-12-30 against primary sources; a second pass re-opened the sources and its corrections are applied. This area changes weekly, so open the linked source before relying on a detail.

## In short

- The latest release is 2.1.358 (December 24, 2026). The stable channel serves 2.1.352, which is older than the 2.1.354 that Sonnet 5.6 and Opus 5.6 need ([changelog](https://code.claude.com/docs/en/changelog), [setup](https://code.claude.com/docs/en/setup)).
- The starting permission mode, which decides how tool calls get approved, depends on how a session starts. Interactive sessions start in auto mode, where a classifier model reviews each action. A `claude -p` run, or a run through the Agent SDK (the Python and TypeScript libraries that bundle Claude Code), starts in Manual mode and denies tool calls that need approval. Set the mode explicitly and record it with every benchmark run ([permission-modes](https://code.claude.com/docs/en/permission-modes), [agent-sdk/overview](https://code.claude.com/docs/en/agent-sdk/overview)).
- `claude -p` is the headless entry point. `--bare` is a separate minimal harness with its own system prompt and three tools, so its results do not compare with a normal run. For a like-for-like baseline use `--safe-mode` or a fresh configuration directory ([headless](https://code.claude.com/docs/en/headless), [cli-reference](https://code.claude.com/docs/en/cli-reference)).
- The Agent SDK uses a minimal system prompt unless you select the `claude_code` preset, and its bundled Claude Code binary can differ from the `claude` on your `PATH`. A default SDK run and a `claude -p` run are different harnesses ([agent-sdk/modifying-system-prompts](https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts), [PyPI](https://pypi.org/project/claude-agent-sdk/)).
- With `-p`, an `ANTHROPIC_API_KEY` in the environment is always used in place of the subscription login. Bare mode does not use the subscription login at all. Cloud sessions, which run in a cloud environment instead of on your machine, always use subscription credentials ([authentication](https://code.claude.com/docs/en/authentication), [headless](https://code.claude.com/docs/en/headless)).
- A deny rule, the kind of permission rule that blocks a tool call, wins at every settings scope and in every permission mode. Bash permission rules are not a security boundary, and neither is the Bash sandbox ([permissions](https://code.claude.com/docs/en/permissions), [permission-modes](https://code.claude.com/docs/en/permission-modes), [sandboxing](https://code.claude.com/docs/en/sandboxing)).
- Hooks, the handlers that Claude Code runs at lifecycle events, fail open. A hook that crashes, times out or prints invalid JSON does not block the action unless `onFailure: "block"` is set, and exit code 2 can block on only 17 of the 35 events ([hooks](https://code.claude.com/docs/en/hooks)).
- Environment variables select the provider, and a Bedrock or Foundry switch wins over Claude Platform on AWS. Pin model IDs with the `ANTHROPIC_DEFAULT_*_MODEL` variables and set the effort level (`low` to `max`) explicitly, because the 5.6 models start at medium effort ([env-vars](https://code.claude.com/docs/en/env-vars), [model-config](https://code.claude.com/docs/en/model-config), [changelog](https://code.claude.com/docs/en/changelog)). For Bedrock, AWS lists no `eu.` inference profile (the routing prefix of a Bedrock model ID, such as `us.`) for Sonnet 5.6: see Third-party reports ([AWS model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html)).
- User settings and personal skills (procedures kept under `~/.claude/skills`) are not read in cloud sessions. A harness that must work there belongs in the repository's `.claude/` folder or in the cloud environment's setup script ([settings](https://code.claude.com/docs/en/settings), [skills](https://code.claude.com/docs/en/skills)).

## Versions and release channels

The changelog lists 2.1.358, dated December 24, 2026, as the latest release ([changelog](https://code.claude.com/docs/en/changelog)). The npm package has two release channels: `latest` at 2.1.358 and `stable` at 2.1.352. The Homebrew `claude-code` cask follows the stable channel. The stable channel can lag behind the version that a new model requires, as it does now for Sonnet 5.6 and Opus 5.6 ([setup](https://code.claude.com/docs/en/setup)). The table lists behavior that the documentation or the changelog ties to a version. It is not a full history: see Not verified.

| Version | Change | Source |
|---|---|---|
| 2.1.242 | The `modelPicker` settings key needs this version or later. | [settings](https://code.claude.com/docs/en/settings) |
| 2.1.248 | The `--restricted` flag, a restricted mode for evaluation harnesses, needs this version or later. | [cli-reference](https://code.claude.com/docs/en/cli-reference) |
| 2.1.259 | The `--permission-prompts` flag needs this version or later. | [headless](https://code.claude.com/docs/en/headless) |
| 2.1.277 | Reading `AGENTS.md` directly as project instructions needs this version or later. | [memory](https://code.claude.com/docs/en/memory) |
| 2.1.283 (Sep 25, 2026) | Interactive terminal and VS Code sessions start in auto mode. | [permission-modes](https://code.claude.com/docs/en/permission-modes) |
| 2.1.295 | The hook key `onFailure: "block"` needs this version or later, and 2.1.328 for `mcp_tool` hooks. | [hooks](https://code.claude.com/docs/en/hooks) |
| 2.1.302 (Oct 16, 2026) | `claude -p` and Agent SDK runs with no mode set start in Manual mode. | [permission-modes](https://code.claude.com/docs/en/permission-modes) |
| 2.1.318 | `claude auth status --text`, which shows when the stored claude.ai login ends, prints a line that starts with `Sign-in`. | [authentication](https://code.claude.com/docs/en/authentication) |
| 2.1.324 | `sandbox.autoAllowBashIfSandboxed` defaults to false. | [settings-reference](https://code.claude.com/docs/en/settings-reference) |
| 2.1.345 | `sandbox.autoAllowBashIfSandboxed` no longer approves commands in auto mode. From February 16, 2027, auto mode itself needs this version or later. | [settings-reference](https://code.claude.com/docs/en/settings-reference), [permission-modes](https://code.claude.com/docs/en/permission-modes) |
| 2.1.347 | Breaking: while `CLAUDE_CONFIG_DIR` is set, `~/.claude` instructions stop loading. Breaking: allow rules such as `Bash(rm *)` and `Bash(sed *)` no longer cover those commands when `xargs` runs them. Read-only Bash commands that contain shell syntax now go to the SDK `canUseTool` callback. | [changelog](https://code.claude.com/docs/en/changelog), [CHANGELOG.md](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md), [TypeScript SDK changelog](https://github.com/anthropics/claude-agent-sdk-typescript/blob/main/CHANGELOG.md) |
| 2.1.348 | Follow-up to the `xargs` change: in `claude -p` and `dontAsk` mode, Claude runs the program directly instead of giving up. | [permissions](https://code.claude.com/docs/en/permissions) |
| 2.1.349 | The default cap on subagents (agents that a conversation spawns) running at the same time in one session becomes 64, and 32 on machines with 4 GB of memory or less. Earlier versions could go as low as 20. | [env-vars](https://code.claude.com/docs/en/env-vars), [changelog](https://code.claude.com/docs/en/changelog) |
| 2.1.352 | Startup warning when a settings `env` block sets `CLAUDE_CONFIG_DIR` with `~` or `$HOME`. | [env-vars](https://code.claude.com/docs/en/env-vars) |
| 2.1.353 | The JSON output of `claude -p` gains an `earlier_results` array. `SubagentStop` hooks could block structured output, a change that was later reverted. | [headless](https://code.claude.com/docs/en/headless), [changelog](https://code.claude.com/docs/en/changelog) |
| 2.1.354 (Dec 21, 2026) | Sonnet 5.6 and Opus 5.6 ship and need this version or later. `mcp_tool` hooks retry when their server restarts instead of blocking, so they may run twice. | [changelog](https://code.claude.com/docs/en/changelog) |

## Headless use

`claude -p` (print mode) is the documented way to run Claude Code without the interactive interface. `--output-format` takes `text`, `json` or `stream-json`. The JSON result carries `result`, `session_id`, `total_cost_usd` with a cost breakdown per model, `is_error` and, when `--json-schema` is used, `structured_output`. Read `is_error` first, otherwise an error can pass for the answer in `result`. From 2.1.353, when background work starts another turn, the output also has an `earlier_results` array with the answers of the previous turns, oldest first ([headless](https://code.claude.com/docs/en/headless)).

A `-p` run with no mode set starts in Manual mode, the `default` mode. A tool call that needs approval is then denied unless an allow rule, a hook, the SDK `canUseTool` callback or `--permission-prompt-tool` approves it ([permission-modes](https://code.claude.com/docs/en/permission-modes)). Besides the flags in the table, the CLI reference lists `--json-schema`, `--disallowedTools`, `--tools`, `--mcp-config`, `--strict-mcp-config`, `--agents`, `--plugin-dir`, `--no-session-persistence`, `--system-prompt`, `--system-prompt-file`, `--append-system-prompt` and `--exclude-dynamic-system-prompt-sections` ([cli-reference](https://code.claude.com/docs/en/cli-reference)). The next section covers `--bare`, `--safe-mode` and `--restricted`.

| Flag | Effect | Source |
|---|---|---|
| `--allowedTools` | Lists tools for the run, as in `--allowedTools "Read,Edit,Bash"`. | [headless](https://code.claude.com/docs/en/headless) |
| `--permission-mode` | Sets the permission mode for one session. | [settings](https://code.claude.com/docs/en/settings) |
| `--permission-prompts none` | Denies anything that would prompt instead of waiting. Needs 2.1.259 or later. | [headless](https://code.claude.com/docs/en/headless) |
| `--dangerously-skip-permissions` | The same as `--permission-mode bypassPermissions`. | [cli-reference](https://code.claude.com/docs/en/cli-reference) |
| `--model` | Takes an alias such as `sonnet` or a full model name. | [cli-reference](https://code.claude.com/docs/en/cli-reference) |
| `--effort` | `low`, `medium`, `high`, `xhigh`, `max` or `ultracode`. | [cli-reference](https://code.claude.com/docs/en/cli-reference) |
| `--setting-sources` | Chooses among `user`, `project` and `local`. With `user` alone, Claude Code reads neither project settings nor `.mcp.json`, the project file that lists MCP servers (servers that supply extra tools). | [cli-reference](https://code.claude.com/docs/en/cli-reference), [permissions](https://code.claude.com/docs/en/permissions), [mcp](https://code.claude.com/docs/en/mcp) |
| `--settings` | Takes settings as JSON for one session and ranks just below managed settings. A `model` key passed this way pins the model without changing the saved default. | [settings](https://code.claude.com/docs/en/settings) |
| `--max-budget-usd` | Caps spend. | [cli-reference](https://code.claude.com/docs/en/cli-reference) |
| `--max-turns` | Print mode only. | [cli-reference](https://code.claude.com/docs/en/cli-reference) |

Run a one-shot task with an explicit tool allowlist ([headless](https://code.claude.com/docs/en/headless)).
```bash
claude -p "Find and fix the bug in auth.py" --allowedTools "Read,Edit,Bash"
```
Get JSON output with the result, session ID, cost and error flag ([headless](https://code.claude.com/docs/en/headless)).
```bash
claude -p "Summarize this project" --output-format json
```
Get output that is validated against a JSON Schema ([headless](https://code.claude.com/docs/en/headless)).
```bash
claude -p "Extract the main function names from auth.py" --output-format json --json-schema '{"type":"object","properties":{"functions":{"type":"array","items":{"type":"string"}}},"required":["functions"]}'
```
Run unattended in auto mode and deny anything that would prompt ([headless](https://code.claude.com/docs/en/headless)).
```bash
claude -p "Update the dependency pins and run the tests" --permission-mode auto --permission-prompts none
```

## Baselines and reproducible runs

These starting points look alike, but bare mode and a default Agent SDK run are not the same harness as a normal `claude -p` run, so their results do not compare with it ([headless](https://code.claude.com/docs/en/headless), [agent-sdk/modifying-system-prompts](https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts)).

| Start | What runs | Source |
|---|---|---|
| `claude -p` | The normal harness in print mode. | [headless](https://code.claude.com/docs/en/headless) |
| `claude --bare -p` | Minimal mode: a minimal system prompt, only the Bash, file read and file edit tools, and no hooks. | [headless](https://code.claude.com/docs/en/headless) |
| `claude --safe-mode` | Customizations off. Authentication, model, built-in tools and permissions stay unchanged. | [cli-reference](https://code.claude.com/docs/en/cli-reference) |
| Fresh `CLAUDE_CONFIG_DIR` with `--setting-sources user` | The documented clean-directory recipe. Project settings and `.mcp.json` are not read. | [cli-reference](https://code.claude.com/docs/en/cli-reference), [permissions](https://code.claude.com/docs/en/permissions) |
| `claude --restricted` | Restricted mode for evaluation harnesses. | [cli-reference](https://code.claude.com/docs/en/cli-reference) |
| Agent SDK with default options | A small system prompt that only covers tool calling. The rest of the `claude_code` preset is missing, including its security and safety instructions. | [agent-sdk/modifying-system-prompts](https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts) |

Bare mode also runs without system reminders and background tasks. Hooks never run, even when passed through `--settings` or a plugin flag, and auto-discovery of skills, subagents, MCP servers, auto memory and `CLAUDE.md` is skipped. Settings files and permission rules still load. The docs recommend bare mode for scripted calls that do not need hooks, and say it will become the default for `-p` in a future release ([headless](https://code.claude.com/docs/en/headless)). It does not read the subscription login or `CLAUDE_CODE_OAUTH_TOKEN`, so set `ANTHROPIC_API_KEY` or pass `apiKeyHelper` in the `--settings` JSON ([authentication](https://code.claude.com/docs/en/authentication), [headless](https://code.claude.com/docs/en/headless)).

| Variable | Effect on the harness | Source |
|---|---|---|
| `CLAUDE_CONFIG_DIR` | Selects the configuration directory. The docs use it in a shell alias to keep a second account apart. Since 2.1.347, `~/.claude` instructions stop loading while it is set. A settings `env` block does not expand `~` or `$HOME`, so each project gets its own configuration folder: write an absolute path there. Ignored in project and local settings. | [env-vars](https://code.claude.com/docs/en/env-vars), [authentication](https://code.claude.com/docs/en/authentication), [CHANGELOG.md](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md) |
| `CLAUDE_CODE_SIMPLE` | `1` gives a minimal system prompt and only the Bash, file read and file edit tools. The same as `--bare`. | [env-vars](https://code.claude.com/docs/en/env-vars) |
| `CLAUDE_CODE_SIMPLE_SYSTEM_PROMPT` | Controls the choice between the full and the shorter system prompt. By default Haiku 4.5, Sonnet 5, Opus 4.7 and earlier models in those families get the full prompt, and newer models get the shorter one. | [env-vars](https://code.claude.com/docs/en/env-vars) |
| `CLAUDE_CODE_ENABLE_TODO_TOOLS` | Moving `sonnet` to 5.6 on Bedrock and Claude Platform on AWS turns the to-do list off unless this is `1`. | [env-vars](https://code.claude.com/docs/en/env-vars) |
| `CLAUDE_CODE_DISABLE_AUTO_MEMORY` | `1` turns auto memory off. `0` forces it on even when `autoMemoryEnabled: false` is set. | [env-vars](https://code.claude.com/docs/en/env-vars), [memory](https://code.claude.com/docs/en/memory) |
| `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` | Changes how deep subagents can nest. `1` turns nesting off. | [subagents](https://code.claude.com/docs/en/sub-agents) |
| `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` | `1` turns on experimental agent teams, from the shell or from the settings `env` block. | [agent-teams](https://code.claude.com/docs/en/agent-teams) |
| `CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS` | Changes the default of 16 concurrent agents in a workflow. | [workflows](https://code.claude.com/docs/en/workflows) |
| `CLAUDE_CODE_DISABLE_WORKFLOWS` | `1` turns dynamic workflows off. Read at startup. | [workflows](https://code.claude.com/docs/en/workflows) |
| `ENABLE_TOOL_SEARCH` | `false` turns MCP tool search off. Claude then uses a `WaitForMcpServers` tool. | [mcp](https://code.claude.com/docs/en/mcp) |
| `CLAUDE_CODE_EXTRA_BODY` | Sonnet 5.6 returns an error if this sets thinking to `disabled` or `between_tools`. | [changelog](https://code.claude.com/docs/en/changelog) |

The harness also changes with the model. A benchmark that compares model versions compares different system prompts and tool sets too, unless `CLAUDE_CODE_SIMPLE_SYSTEM_PROMPT` and `CLAUDE_CODE_ENABLE_TODO_TOOLS` are pinned ([env-vars](https://code.claude.com/docs/en/env-vars)). In a repository you did not write, `--bare` is not enough, because it still applies the project's `env` block and helpers such as `awsAuthRefresh`. The documented controls are `--setting-sources user`, the setting `disableAllHooks: true` passed through `--settings`, and a `disabledMcpjsonServers` entry for the servers in `.mcp.json` ([permissions](https://code.claude.com/docs/en/permissions)).

Run in minimal (bare) mode. Set `ANTHROPIC_API_KEY` first ([headless](https://code.claude.com/docs/en/headless)).
```bash
claude --bare -p "Summarize README.md" --allowedTools "Read"
```
Start from a fresh configuration directory with user-level settings only ([cli-reference](https://code.claude.com/docs/en/cli-reference)).
```bash
CLAUDE_CONFIG_DIR=~/claude-clean/config claude --setting-sources user
```

## Authentication

| Rank | Credential | Notes | Source |
|---|---|---|---|
| 1 | Cloud provider credentials | | [authentication](https://code.claude.com/docs/en/authentication) |
| 2 | `ANTHROPIC_AUTH_TOKEN` | | [authentication](https://code.claude.com/docs/en/authentication) |
| 3 | `ANTHROPIC_API_KEY` | An interactive session asks once whether to use the key and remembers the answer. A `-p` run uses the key whenever it is set. Unsetting it makes Claude Code fall back to the subscription login, and `/status` shows which method is active. | [authentication](https://code.claude.com/docs/en/authentication) |
| 4 | `apiKeyHelper` | A settings key. Neither Claude Desktop nor a cloud session calls it. | [authentication](https://code.claude.com/docs/en/authentication) |
| 5 | `CLAUDE_CODE_OAUTH_TOKEN` | Holds the one-year token from `claude setup-token`, meant for CI and scripts. Bare mode does not read it. | [authentication](https://code.claude.com/docs/en/authentication) |
| 6 | Anthropic profile | Only a profile that `ANTHROPIC_PROFILE` names gets this rank. Any other profile written by `ant auth login` comes after `/login`. | [authentication](https://code.claude.com/docs/en/authentication) |
| 7 | Subscription OAuth from `/login` | The default for Pro, Max, Ultra, Team and Enterprise users. | [authentication](https://code.claude.com/docs/en/authentication) |

Claude Code uses the first credential it finds in this order, with exceptions. A company LLM-gateway sign-in replaces ranks 2 to 7. A Claude apps gateway token replaces the whole list, even when `CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX` or `CLAUDE_CODE_USE_FOUNDRY` is set. An API key saved by `/login` is used instead of profile sources when `CI` is unset ([authentication](https://code.claude.com/docs/en/authentication)). `ANTHROPIC_BASE_URL` by itself does not move Claude Code off the subscription login: that also takes a gateway credential or a company sign-in. A gateway must forward the `Authorization` header and the OAuth beta header, and on managed machines `allowedProviders` with `customEndpoint` restricts sessions to one gateway ([llm-gateway](https://code.claude.com/docs/en/llm-gateway)).

Create a one-year OAuth token for CI. The command does not save it, so copy it into `CLAUDE_CODE_OAUTH_TOKEN` ([authentication](https://code.claude.com/docs/en/authentication)).
```bash
claude setup-token
```

## Settings

| Rank | Scope | Location | Notes | Source |
|---|---|---|---|---|
| 1 | Managed | Set by administrators | A local managed file does not reach cloud sessions. Server-managed settings do. | [settings](https://code.claude.com/docs/en/settings), [permissions](https://code.claude.com/docs/en/permissions) |
| 2 | Command line | `--settings` | Applies to one session. | [settings](https://code.claude.com/docs/en/settings) |
| 3 | Project local | `.claude/settings.local.json` | Claude Code adds `**/.claude/settings.local.json` to your global git excludes only the first time it writes the file itself. A file you create by hand is not ignored, and the repository's own `.gitignore` is never changed. In a public repository, add the entry to `.gitignore` yourself. | [settings](https://code.claude.com/docs/en/settings) |
| 4 | Shared project | `.claude/settings.json` | Meant to be committed, so that every clone shares one set of permissions, hooks and plugin settings. | [settings](https://code.claude.com/docs/en/settings) |
| 5 | User | `~/.claude/settings.json` | Lowest rank. | [settings](https://code.claude.com/docs/en/settings) |

A higher rank overrides a lower one, but lists behave differently: when several files set the same list, such as `permissions.allow`, the lists are merged. Four model-related keys have rules of their own. `fallbackModel` takes its whole value from the highest-ranking file. `modelPicker` takes its whole value from managed settings, `--settings` or user settings and is ignored in project and local settings. A managed `availableModels` list applies as it is. `modelSettings` is resolved per model together with `effortLevel`. `/status` shows which settings sources are active, and `claude doctor` lists the settings entries that Claude Code rejected ([settings](https://code.claude.com/docs/en/settings)). The `statusLine` setting runs a shell command that receives session JSON on stdin, and its optional `refreshInterval` re-runs the command every N seconds, with a minimum of 1 ([statusline](https://code.claude.com/docs/en/statusline)).

## Permissions and sandboxing

The permission modes are `default` (alias `manual`), `acceptEdits`, `plan`, `auto`, `dontAsk` and `bypassPermissions`. In `auto`, a classifier model checks each action first and stops those it considers risky. In `dontAsk`, only pre-approved actions run and everything else is denied. `bypassPermissions` lets nearly everything through and is intended only for isolated containers and VMs. A deny rule still blocks in every mode, `bypassPermissions` included. Interactive terminal and VS Code sessions start in auto mode since 2.1.283, and `claude -p` and Agent SDK runs with no mode set start in Manual mode since 2.1.302 ([permission-modes](https://code.claude.com/docs/en/permission-modes)).

Auto mode is configured through `autoMode.environment`, and `claude auto-mode defaults` prints its built-in rule lists as JSON. It cuts down on permission prompts, but it is not a safety guarantee. From February 16, 2027 it needs 2.1.345 or later with server-side classifier review, and otherwise actions prompt or are denied. As `permissions.defaultMode`, the values `auto` and `bypassPermissions` have no effect in `.claude/settings.json` or `.claude/settings.local.json`: put them in user or managed settings, or pass `--permission-mode` ([permission-modes](https://code.claude.com/docs/en/permission-modes)). Administrators can set the managed-only key `allowManagedPermissionRulesOnly` to limit which developer permission rules apply. `disableBypassPermissionsMode` and `disableAutoMode` block those modes, and the first of them works from any scope ([permissions](https://code.claude.com/docs/en/permissions)).

| Topic | Rule | Source |
|---|---|---|
| Order | Deny, then ask, then allow. The first match decides. | [permissions](https://code.claude.com/docs/en/permissions) |
| Scope | A deny in one settings scope cannot be undone by an allow in another. | [permissions](https://code.claude.com/docs/en/permissions) |
| Syntax | `Tool` or `Tool(specifier)`, for example `Bash(npm run *)`, `Read(./.env)`, `WebFetch(domain:example.com)` and `mcp__server__tool`. | [permissions](https://code.claude.com/docs/en/permissions) |
| Wildcard | A rule that ends in a space and `*` also matches the command with no arguments. | [permissions](https://code.claude.com/docs/en/permissions) |
| Bash rules | Not a security boundary. A rule covers the form of invocation it names, and the same program called another way does not match. Compound commands are checked one subcommand at a time. | [permissions](https://code.claude.com/docs/en/permissions) |
| `xargs` | `Bash(grep *)` matches `xargs grep pattern` but not `xargs -n1 grep pattern`. Since 2.1.347, rules such as `Bash(rm *)` and `Bash(sed *)` do not cover those commands when `xargs` runs them: they ask, or are refused in `claude -p`. | [permissions](https://code.claude.com/docs/en/permissions), [CHANGELOG.md](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md) |

Bash sandboxing works at the operating-system level and covers the Bash, PowerShell and Monitor tools. It stays off until you enable it with `/sandbox`, and on Linux and WSL2 two packages must be installed first. The built-in Read, Edit and Write tools are not sandboxed, and the sandbox is not a security boundary ([sandboxing](https://code.claude.com/docs/en/sandboxing)). It runs on macOS, Linux and WSL2 only, and command hooks and local MCP servers run outside it. `sandbox.autoAllowBashIfSandboxed` defaults to false since 2.1.324. When it is on, it approves most sandboxed commands, not all, and since 2.1.345 it approves none in auto mode ([settings-reference](https://code.claude.com/docs/en/settings-reference)).

## Instruction files, memory and context

| File or folder | Behavior | Source |
|---|---|---|
| `CLAUDE.md` | Project instructions. Aim for under 200 lines per file: longer files use more context and are followed less well. Imports organize a long file but do not reduce its context cost. | [memory](https://code.claude.com/docs/en/memory) |
| `AGENTS.md` | Read directly as project instructions from 2.1.277, by default only when no `CLAUDE.md` or `CLAUDE.local.md` exists in the working directory or above. The project-instructions option `claude-md-and-agents-md` reads both. Where it is not read directly, put an `@AGENTS.md` import in a `CLAUDE.md` next to it, so that one file serves every tool. | [memory](https://code.claude.com/docs/en/memory) |
| `.claude/rules/` | Rules whose frontmatter (the metadata header of the file) has `paths` load only for matching files. | [memory](https://code.claude.com/docs/en/memory) |
| `MEMORY.md` | Auto memory, which Claude writes per repository. A session loads the first 200 lines or 25KB. | [memory](https://code.claude.com/docs/en/memory) |
| `~/.claude` instructions | Stop loading while `CLAUDE_CONFIG_DIR` is set. To keep them, add an `@~/.claude/CLAUDE.md` import to the `CLAUDE.md` of the new directory and link its `rules` to `~/.claude/rules`. | [CHANGELOG.md](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md) |

Anthropic's guidance separates two kinds of instruction. Text in the prompt, in `CLAUDE.md` and in skills is not deterministic. Hooks, deny rules and managed settings are carried out by Claude Code every time. When Claude keeps missing a `CLAUDE.md` line however much you stress it, move that rule into a hook, and harden the hook as the Hooks section describes. The same guidance puts team procedures in skills, with `disable-model-invocation: true` for workflows that have side effects, enforces a typecheck with a `Stop` hook that exits with code 2, and uses `/verify` to run the app and `/code-review` for a review in a fresh context ([best-practices](https://code.claude.com/docs/en/best-practices)).

For context management, `/context` shows what fills the context right now, by category, with suggestions. `/compact` accepts a focus instruction, `/rewind` offers Summarize from here, `/clear` separates unrelated tasks and `/autocompact` sets the window. After compaction, the project-root `CLAUDE.md`, unscoped rules and auto memory reload from disk. Path-scoped rules and `CLAUDE.md` files in subdirectories reload on demand. Bodies of invoked skills are added back up to a token limit, and background commands and subagents keep running ([context-window](https://code.claude.com/docs/en/context-window)).

## Skills, subagents, plugins and MCP servers

A skill is a procedure that you or Claude can invoke ([best-practices](https://code.claude.com/docs/en/best-practices), [hooks](https://code.claude.com/docs/en/hooks)). A subagent is a separate agent that keeps large reads out of the main context and can start subagents of its own ([subagents](https://code.claude.com/docs/en/sub-agents), [context-window](https://code.claude.com/docs/en/context-window)). A plugin is a directory of skills, agents, hooks, MCP servers and other components with a manifest at `.claude-plugin/plugin.json`. A marketplace is a catalog: a repository or directory whose `.claude-plugin/marketplace.json` names plugins and their sources ([plugins/overview](https://code.claude.com/docs/en/plugins/overview)). MCP servers supply extra tools, named `mcp__<server>__<tool>` ([hooks](https://code.claude.com/docs/en/hooks)). `.mcp.json` expands `${VAR}` and `${VAR:-default}` in `command`, `args`, `env`, `url` and `headers`. In the `url` and `headers` of a remote server, credential variables such as `ANTHROPIC_API_KEY` read as empty, which prevents leaks. Tool search for MCP is on by default and tells Claude which configured server failed ([mcp](https://code.claude.com/docs/en/mcp)). On January 21, 2027, MCP skills turn on by default for Team and Enterprise plans ([permission-modes](https://code.claude.com/docs/en/permission-modes)).

| Kind | Where it is defined | Notes | Source |
|---|---|---|---|
| Skills | Enterprise managed, personal `~/.claude/skills`, project `.claude/skills`, nested `.claude/skills` in subdirectories, and plugins as `/plugin-name:skill-name` | On a name collision enterprise beats personal, and personal beats project. Personal skills are available in every project on your machine. Cowork and cloud sessions do not load them. | [skills](https://code.claude.com/docs/en/skills) |
| Subagents | Managed settings, the `--agents` flag, `.claude/agents/`, `~/.claude/agents/`, plugin `agents/` | Listed from highest to lowest priority. | [subagents](https://code.claude.com/docs/en/sub-agents) |
| Plugins | User scope (every project on this computer), project scope (everyone in the repository, through the committed `.claude/settings.json`) or local scope (this repository, only for you) | | [plugins/overview](https://code.claude.com/docs/en/plugins/overview) |
| MCP servers | Local scope (the default: this project only, private to you, stored in `~/.claude.json`), project scope (`.mcp.json` in the project root, committed) or user scope (all projects, stored in `~/.claude.json`) | Add one with `claude mcp add`. `--transport` takes `http` for a remote server and `stdio` for a local one, and `--scope` sets the scope. | [mcp](https://code.claude.com/docs/en/mcp) |

Skill frontmatter fields include `name`, `description`, `when_to_use`, `argument-hint`, `arguments`, `disable-model-invocation`, `user-invocable`, `allowed-tools`, `disallowed-tools`, `model`, `effort`, `context` (`fork`), `agent`, `background`, `hooks`, `paths`, `shell` and `metadata`. Claude Code skips a field name it does not know and reports no error, so a misspelled field silently does nothing ([skills](https://code.claude.com/docs/en/skills)). Subagent frontmatter fields include `name`, `description`, `tools`, `disallowedTools`, `model`, `permissionMode`, `maxTurns`, `autoCompactWindow`, `skills`, `mcpServers`, `hooks`, `memory`, `background`, `omitClaudeMd`, `effort`, `isolation` (`worktree`), `color`, `initialPrompt` and `experimental`. The only required fields are `name` and `description` ([subagents](https://code.claude.com/docs/en/sub-agents)).

| Limit | Value | Source |
|---|---|---|
| Subagents running at once in a session | 64 by default, and 32 with 4 GB of memory or less | [env-vars](https://code.claude.com/docs/en/env-vars) |
| Subagent nesting | Three layers below the main conversation by default | [subagents](https://code.claude.com/docs/en/sub-agents) |
| Concurrent agents in a workflow | 16 by default, and fewer on a machine or in a container with few CPUs | [workflows](https://code.claude.com/docs/en/workflows) |
| Items per parallel or pipeline call in a workflow | 4,096 | [workflows](https://code.claude.com/docs/en/workflows) |
| `agent()` calls per workflow run | 1,000 | [workflows](https://code.claude.com/docs/en/workflows) |

Agent teams are an experimental feature and stay disabled until you turn them on. While they are on, a subagent that Claude names launches as a teammate. A session has one team at most, and teams cannot nest ([agent-teams](https://code.claude.com/docs/en/agent-teams)). A dynamic workflow is a script, written in JavaScript, that runs many subagents at the same time. Start one with `/deep-research`, by asking for a workflow or with the `ultracode` keyword. `/effort ultracode` turns on automatic orchestration for the current session, and the `ultracode` setting does so for every session. `/workflows` lists running and completed workflows. A workflow can use far more tokens than a normal session. Besides the environment variable, `disableWorkflows: true` in a settings file or the `/config` toggle turns workflows off, and managed settings can enforce that for an organization ([workflows](https://code.claude.com/docs/en/workflows)).

## Hooks

A hook is a shell command, HTTP endpoint, MCP tool call, LLM prompt or subagent that you define and that runs automatically at a set point in the Claude Code lifecycle. There are 35 events, among them `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, `SubagentStop`, `Stop`, `PreCompact`, `ConfigChange`, `FileChanged` and `SessionEnd`. Some events have shorter default timeouts than the first table shows. What a hook's result does depends on the event, as the second table shows ([hooks](https://code.claude.com/docs/en/hooks)).

| Handler type | Fields | Default timeout | Notes | Source |
|---|---|---|---|---|
| `command` | Exec form args, `async`, `shell` (bash or powershell) | 600 s | | [hooks](https://code.claude.com/docs/en/hooks) |
| `http` | `url`, `headers`, `allowedEnvVars` | 600 s | | [hooks](https://code.claude.com/docs/en/hooks) |
| `mcp_tool` | `server`, `tool`, `input` | 600 s | Since 2.1.354 it retries when its server restarts, so it may run twice. | [hooks](https://code.claude.com/docs/en/hooks), [changelog](https://code.claude.com/docs/en/changelog) |
| `prompt` | `prompt` with `$ARGUMENTS`, `model` | 30 s | Asks another model, so it is not deterministic. | [hooks](https://code.claude.com/docs/en/hooks) |
| `agent` | The same fields as `prompt` | 60 s | Experimental. Asks another model, so it is not deterministic. | [hooks](https://code.claude.com/docs/en/hooks) |

| Hook result | Effect | Source |
|---|---|---|
| Exit code 2 | A blocking error, with stderr as the reason. Use it to enforce a policy. It can block on 17 of the 35 events. | [hooks](https://code.claude.com/docs/en/hooks) |
| Exit code 2 on `PreToolUse` or `UserPromptSubmit` | Blocks the tool call or the prompt. | [hooks](https://code.claude.com/docs/en/hooks) |
| Exit code 2 on `Stop`, `SubagentStop`, `TeammateIdle` or `TaskCompleted` | Prevents the stop or the completion. | [hooks](https://code.claude.com/docs/en/hooks) |
| Exit code 2 on `PostToolUse` | Only shows stderr to Claude. | [hooks](https://code.claude.com/docs/en/hooks) |
| Crash, another non-zero exit code, invalid JSON or timeout | Does not block, unless `onFailure: "block"` is set. That key needs 2.1.295 or later, and 2.1.328 for `mcp_tool` hooks. A stalled hook is not a gate. | [hooks](https://code.claude.com/docs/en/hooks) |

A hook can return JSON instead of using exit codes. Use one of the two in a hook, not both. The universal fields are `continue`, `stopReason`, `suppressOutput` (documented as having no effect), `systemMessage` and `terminalSequence`. `hookSpecificOutput` needs `hookEventName` and can carry `permissionDecision`, `permissionDecisionReason`, `additionalContext` and `retry`. For `PreToolUse`, `permissionDecision` is `allow`, `deny`, `ask` or `defer`, with deny ranking over defer, defer over ask and ask over allow. `additionalContext`, `systemMessage`, `initialUserMessage` and plain stdout are each capped at 10,000 characters. Longer output is saved to a file and replaced by its path and a 2,000-character preview ([hooks](https://code.claude.com/docs/en/hooks)).

A matcher of `*`, an empty matcher or no matcher matches everything. A matcher made only of letters, digits, `|` and `,` is an exact name or a list of names. Any other character makes it an unanchored JavaScript regular expression. An `if` field takes one permission rule and no more. Hooks can be declared in `~/.claude/settings.json`, `.claude/settings.json`, `.claude/settings.local.json`, managed policy, a plugin's `hooks/hooks.json`, skill frontmatter and subagent frontmatter. Skill hooks register when the skill is first invoked and stay until you exit or leave the conversation with `/clear` or `/resume`, unless `once: true` removes them after a successful run. Subagent hooks end with the subagent, and a `Stop` hook there is converted to `SubagentStop`. Hooks in plugin subagents are ignored ([hooks](https://code.claude.com/docs/en/hooks)). To gate structured output, use a `PreToolUse` hook on `StructuredOutput` ([changelog](https://code.claude.com/docs/en/changelog)).

## Agent SDK

| | Python | TypeScript | Source |
|---|---|---|---|
| Package | `claude-agent-sdk`, imported as `claude_agent_sdk` | `@anthropic-ai/claude-agent-sdk` | [agent-sdk/python](https://code.claude.com/docs/en/agent-sdk/python), [agent-sdk/overview](https://code.claude.com/docs/en/agent-sdk/overview) |
| Entry points | `query()` for a one-off run (an async iterator) and `ClaudeSDKClient` for a persistent session with `interrupt()` | `query()` | [agent-sdk/python](https://code.claude.com/docs/en/agent-sdk/python), [agent-sdk/overview](https://code.claude.com/docs/en/agent-sdk/overview) |
| Release | 0.2.205 (December 24, 2026), Python 3.10 or later, bundles Claude Code 2.1.358 | 0.3.358, Node.js 18.14 or later | [PyPI](https://pypi.org/project/claude-agent-sdk/) |

Both SDKs bundle a native Claude Code binary, and the SDK version follows it. An SDK program can therefore run a different Claude Code version than the `claude` on your `PATH`, so pin the SDK version to pin the harness. The SDK does not load `.env` files ([PyPI](https://pypi.org/project/claude-agent-sdk/)). If you leave `system_prompt` (Python) or `systemPrompt` (TypeScript) unset, the SDK sends a small prompt that only covers tool calling. The rest of the `claude_code` preset is missing, including its security and safety instructions, and `claude -p` behaves differently. Select the `claude_code` preset to match the CLI ([agent-sdk/modifying-system-prompts](https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts)).

In Python's `ClaudeAgentOptions`, `setting_sources` defaults to `None`, which means the CLI defaults: all sources. If you set `skills` and leave `setting_sources` unset, the SDK loads user and project sources only. `setting_sources=[]` turns user, project and local settings off, but only on Python SDK releases after 0.1.59, and endpoint-managed policy loads regardless. `allowed_tools` approves the listed tools automatically and does not restrict the tool set. `max_budget_usd` is a client-side estimate, and `output_format` takes a JSON Schema (`json_schema`). Other fields include `disallowed_tools`, `hooks`, `agents`, `plugins`, `permission_mode`, the `can_use_tool` callback, `resume`, `model`, `max_turns` and `mcp_servers`. A `ResultMessage` carries `subtype`, `is_error`, `num_turns`, `duration_ms`, `session_id`, `total_cost_usd`, `usage`, `result` and `structured_output`. `usage` leaves out subagent tokens, so use `model_usage` to account for the whole tree ([agent-sdk/python](https://code.claude.com/docs/en/agent-sdk/python)). Third-party products, including agents built on the SDK, may not offer claude.ai login or rate limits without Anthropic's prior approval ([agent-sdk/overview](https://code.claude.com/docs/en/agent-sdk/overview)).

| SDK release | Breaking change | Source |
|---|---|---|
| TypeScript 0.3.142 | `TodoWrite` is replaced by `TaskCreate`, `TaskUpdate`, `TaskGet` and `TaskList` in headless and SDK sessions. The v2 session API is removed. MCP servers connect in the background. | [TypeScript SDK changelog](https://github.com/anthropics/claude-agent-sdk-typescript/blob/main/CHANGELOG.md) |
| TypeScript 0.3.327 | Hook options must be arrays. | [TypeScript SDK changelog](https://github.com/anthropics/claude-agent-sdk-typescript/blob/main/CHANGELOG.md) |
| TypeScript 0.3.333 | The default of `mcpServersDelivery` becomes `initialize`. | [TypeScript SDK changelog](https://github.com/anthropics/claude-agent-sdk-typescript/blob/main/CHANGELOG.md) |
| TypeScript 0.3.347 (Claude Code 2.1.347) | Read-only Bash commands that contain shell syntax (`$`, brackets, comments, assignments) go to `canUseTool`. `dontAsk` mode or a missing callback denies them. | [TypeScript SDK changelog](https://github.com/anthropics/claude-agent-sdk-typescript/blob/main/CHANGELOG.md) |

## Providers and models

Each provider other than the Claude API is switched on by an environment variable. If `CLAUDE_CODE_USE_BEDROCK` or `CLAUDE_CODE_USE_FOUNDRY` is also set, it takes precedence over Claude Platform on AWS, so a leftover switch in a shell profile redirects a run ([env-vars](https://code.claude.com/docs/en/env-vars)). Claude Platform on AWS is Anthropic's own Claude API reached through AWS: you authenticate with AWS, control access with IAM and pay through AWS Marketplace. It is not Amazon Bedrock ([claude-platform-on-aws](https://code.claude.com/docs/en/claude-platform-on-aws)). Regional availability of the 5.6 models on Bedrock and Foundry is under Third-party reports.

| Provider | Switch | Also set | Source |
|---|---|---|---|
| Amazon Bedrock | `CLAUDE_CODE_USE_BEDROCK=1` | `AWS_REGION`, optional if your AWS profile sets a region. Optional `AWS_BEARER_TOKEN_BEDROCK` for an API key. `awsAuthRefresh` for SSO refresh. Pinned model IDs carry a cross-region profile prefix, as in `us.anthropic.claude-opus-4-8`. | [amazon-bedrock](https://code.claude.com/docs/en/amazon-bedrock) |
| Amazon Bedrock, Mantle endpoint | `CLAUDE_CODE_USE_MANTLE` | | [env-vars](https://code.claude.com/docs/en/env-vars) |
| Claude Platform on AWS | `CLAUDE_CODE_USE_ANTHROPIC_AWS=1` | `ANTHROPIC_AWS_WORKSPACE_ID` (required, sent with every request as the `anthropic-workspace-id` header), `AWS_REGION`, and either SigV4 credentials or `ANTHROPIC_AWS_API_KEY`. | [claude-platform-on-aws](https://code.claude.com/docs/en/claude-platform-on-aws) |
| Microsoft Foundry | `CLAUDE_CODE_USE_FOUNDRY=1` | `ANTHROPIC_FOUNDRY_RESOURCE` (the resource name alone, such as `my-resource`) or `ANTHROPIC_FOUNDRY_BASE_URL`. Sign in with `ANTHROPIC_FOUNDRY_API_KEY`, Entra ID through the Azure default credential chain, or `ANTHROPIC_FOUNDRY_AUTH_TOKEN`. For each deployed model, set the matching `ANTHROPIC_DEFAULT_*_MODEL` variable to the deployment name. | [microsoft-foundry](https://code.claude.com/docs/en/microsoft-foundry) |
| Google Cloud Agent Platform (formerly Vertex AI) | `CLAUDE_CODE_USE_VERTEX=1` | `CLOUD_ML_REGION` (`global`, a multi-region or a region) and `ANTHROPIC_VERTEX_PROJECT_ID`. `/setup-vertex` is a login wizard. Unless pinned, the primary model is `claude-opus-5-6` and the small, fast model is `claude-sonnet-5-6`. Opus 5.6 is a Covered Model here: without confirmed zero retention, requests fail with a 403 error until data sharing is turned on. The documented workaround is to pin `claude-opus-5-5`. | [google-vertex-ai](https://code.claude.com/docs/en/google-vertex-ai) |
| Claude Models on Google Cloud, managed by Anthropic | `CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD` | | [env-vars](https://code.claude.com/docs/en/env-vars) |

Model aliases are `default`, `best` (the same as `opus`), `fable`, `opus`, `sonnet`, `haiku`, `sonnet[1m]`, `opus[1m]` and `opusplan` (`opus` in plan mode, `sonnet` for execution). On the Anthropic API, `opus`, `sonnet` and `haiku` resolve to Opus 5.6, Sonnet 5.6 and Haiku 5.5. `ANTHROPIC_DEFAULT_OPUS_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL` and `ANTHROPIC_DEFAULT_FABLE_MODEL` pin what an alias points to. Effort levels on newer models are `low`, `medium`, `high`, `xhigh` and `max`, set with `--effort`, `/effort`, `CLAUDE_CODE_EFFORT_LEVEL`, the `effortLevel` setting or the `effort` field of a skill or subagent. The `effortLevel` setting does not accept `max` ([model-config](https://code.claude.com/docs/en/model-config)).

| Choice | Order, first match wins | Source |
|---|---|---|
| Model | `/model` during a session, `--model`, the `ANTHROPIC_MODEL` variable, the `model` settings key, then `ANTHROPIC_DEFAULT_MODEL` for new sessions | [model-config](https://code.claude.com/docs/en/model-config) |
| Effort | `CLAUDE_CODE_EFFORT_LEVEL`, the level picked in the session, `--effort`, saved settings, then the model default | [model-config](https://code.claude.com/docs/en/model-config) |

Sonnet 5.6 and Opus 5.6 shipped with 2.1.354 on December 21, 2026 and need that version or later. Their effort starts at medium, and effort or auto-compact values saved for the 5.5 models do not carry over, so set the level yourself. On Enterprise plans both are off until an administrator turns them on. The changelog entry gives an API price of $2 / $10 per MTok. Confirm there which model and which token direction each figure applies to ([changelog](https://code.claude.com/docs/en/changelog)). Since December 17, 2026 the model list on Pro, Max and Ultra plans no longer includes Sonnet 4.6. To keep using it, start with `--model claude-sonnet-4-6` ([model-config](https://code.claude.com/docs/en/model-config)).

Pin the `sonnet` alias to Sonnet 5.6 on Foundry or Claude Platform on AWS. On Foundry the value is your deployment name ([microsoft-foundry](https://code.claude.com/docs/en/microsoft-foundry)).
```bash
export ANTHROPIC_DEFAULT_SONNET_MODEL='claude-sonnet-5-6'
```
Pin the `sonnet` alias to Sonnet 5.6 on Bedrock, where the ID carries an inference-profile prefix such as `us.` or `global.` ([microsoft-foundry](https://code.claude.com/docs/en/microsoft-foundry), [amazon-bedrock](https://code.claude.com/docs/en/amazon-bedrock)).
```bash
export ANTHROPIC_DEFAULT_SONNET_MODEL='us.anthropic.claude-sonnet-5-6'
```

## Third-party reports

The links in this section go to AWS and Microsoft pages, which document those providers' own platforms, not to Anthropic's documentation. Confirm the rows about Claude Code's own behavior on the matching Claude Code provider page ([amazon-bedrock](https://code.claude.com/docs/en/amazon-bedrock), [microsoft-foundry](https://code.claude.com/docs/en/microsoft-foundry)).

| Topic | Report | Source |
|---|---|---|
| Sonnet 5.6 on Bedrock | Listed on `bedrock-runtime` only, with `us.`, `in.` and `global.` inference profiles. There is no `eu.`, `jp.` or `au.` profile, no in-Region endpoint and no Mantle endpoint, and Count tokens is not supported. | [AWS model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html) |
| Claude Code on Bedrock | Under EU and Asia Pacific prefixes, Claude Code keeps Opus 5.5 and Sonnet 4.5 as defaults, so from an EU region `sonnet` may still mean Sonnet 4.5. `ANTHROPIC_BEDROCK_REGION_PREFIX=global` or a `global.` pin moves inference to global profiles, which affects data residency and cost. Sessions moved to Sonnet 5.6 start in auto mode when no mode is set. The small, fast model on the Invoke API is Sonnet 5.6, not Haiku. Opus 5.6 is a Covered Model that needs data retention (`aws_review`) or confirmed zero data retention. | [AWS model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-sonnet-5-6.html) |
| Sonnet 5.6 on Foundry | `claude-sonnet-5-6` is generally available: Global Standard, Data Zone Standard in the US only, and in Europe only `swedencentral`. Microsoft's own page on configuring Claude Code for Foundry still recommends `claude-sonnet-4-6`, `claude-haiku-4-5` and `claude-opus-4-6`. | [Microsoft Learn](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/claude-models) |
| Claude Code on Foundry | Foundry deployments hosted on Azure load MCP tools upfront, without tool search. Background tasks default to the primary model. | [Microsoft Learn](https://learn.microsoft.com/azure/foundry/foundry-models/concepts/claude-models) |

## Cloud sessions

- A cloud session works on a clone of the repository in a cloud environment. Your user settings and project-local settings stay on your machine and are not read there, and a repository's shared `.claude/settings.json` is read only in some configurations ([settings](https://code.claude.com/docs/en/settings)).
- Cloud sessions always use subscription credentials. `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` set in the cloud environment does not override them. Like Claude Desktop, cloud sessions use OAuth and do not call `apiKeyHelper` or read those variables. The exception is a desktop session that runs a third-party inference configuration ([authentication](https://code.claude.com/docs/en/authentication)).
- The network setting of a new environment is Limited, with Allow package managers ticked. Setup scripts run as root and are configured per environment, and they are the documented way to install packages the environment does not ship with. The docs also describe a `SessionStart` hook pattern for installing dependencies. Such a command hook times out after 600 seconds unless a timeout is set. Bun has known proxy compatibility issues when it fetches packages ([cloud-environments](https://code.claude.com/docs/en/cloud-environments)).
- Environment variables and the setup script are visible to every user of the environment, so neither is a place for a secret. The documented place for an API key is a network secret, which the agent proxy attaches per host ([cloud-environments](https://code.claude.com/docs/en/cloud-environments)).

## Advice that is now out of date

| Advice you may still find | What the sources say now | Source |
|---|---|---|
| Use `claude --bare -p` as the clean baseline. | Bare mode is a minimal harness with a different system prompt and tool set. Use `--safe-mode` or a fresh `CLAUDE_CONFIG_DIR` with `--setting-sources user`. | [headless](https://code.claude.com/docs/en/headless), [cli-reference](https://code.claude.com/docs/en/cli-reference) |
| The Agent SDK runs the same harness as the CLI. | The default SDK prompt is minimal. Select the `claude_code` preset to match the CLI. | [agent-sdk/modifying-system-prompts](https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts) |
| A session asks before it acts unless you choose otherwise. | Interactive sessions start in auto mode. `-p` and SDK runs start in Manual mode and deny what needs approval. | [permission-modes](https://code.claude.com/docs/en/permission-modes) |
| A rule in a hook always holds, and exit code 2 blocks on most events. | Hooks fail open unless `onFailure: "block"` is set. Exit code 2 blocks on 17 of 35 events. Prompt and agent hooks are not deterministic. | [hooks](https://code.claude.com/docs/en/hooks) |
| A `Bash(...)` allow rule also covers the command when `xargs` runs it. | Since 2.1.347, rules such as `Bash(rm *)` and `Bash(sed *)` do not. | [CHANGELOG.md](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md), [permissions](https://code.claude.com/docs/en/permissions) |
| `CLAUDE_CONFIG_DIR` only moves the configuration, and `~/.claude` instructions still load. | Since 2.1.347 they stop loading while it is set. | [CHANGELOG.md](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md) |
| With the sandbox on, sandboxed Bash commands run without prompts. | `sandbox.autoAllowBashIfSandboxed` is off by default since 2.1.324 and approves nothing in auto mode since 2.1.345. | [settings-reference](https://code.claude.com/docs/en/settings-reference) |
| Claude Code only reads `AGENTS.md` through an import in `CLAUDE.md`. | From 2.1.277 it reads `AGENTS.md` directly when no `CLAUDE.md` or `CLAUDE.local.md` exists. | [memory](https://code.claude.com/docs/en/memory) |
| Copy the model pins from the Foundry page example. | That example pins Opus 4.8, Sonnet 5 and Haiku 4.5. Pin `claude-sonnet-5-6` for the current Sonnet. | [microsoft-foundry](https://code.claude.com/docs/en/microsoft-foundry) |
| `.claude/settings.local.json` is always ignored by git. | Only when Claude Code created the file itself. | [settings](https://code.claude.com/docs/en/settings) |
| Skill hooks run only while the skill runs. | They stay registered until you exit or leave the conversation, unless `once: true` is set. | [hooks](https://code.claude.com/docs/en/hooks) |
| Headless and SDK sessions track tasks with `TodoWrite`. | TypeScript SDK 0.3.142 replaced it with `TaskCreate`, `TaskUpdate`, `TaskGet` and `TaskList`. | [TypeScript SDK changelog](https://github.com/anthropics/claude-agent-sdk-typescript/blob/main/CHANGELOG.md) |

## Not verified

- The Claude Code changelog was checked for December 14 to 24, 2026 only. Notes on earlier versions come from documentation pages that name a version, so changes made before December 14, 2026 may be missing ([changelog](https://code.claude.com/docs/en/changelog)).
- Worktrees, background tasks, `/loop`, scheduled tasks and `/goal` are not covered. A change of the `/goal` limit from 4,000 to 8,000 characters in 2.1.354 was noted but not confirmed ([changelog](https://code.claude.com/docs/en/changelog)).
- The full list of environment variables ([env-vars](https://code.claude.com/docs/en/env-vars)), the managed settings file locations per operating system, and the key names of the managed MCP allowlist and denylist.
- Checkpointing behind `/rewind` and the location of output-style files. Also the `updatedInput` field of `PreToolUse` hook output ([hooks](https://code.claude.com/docs/en/hooks)) and where auto memory is stored on disk ([memory](https://code.claude.com/docs/en/memory)).
- Network access levels for cloud environments other than Limited (Full, Trusted and Custom are known by name only), and whether a nested `claude --bare -p` inside a cloud session honors `ANTHROPIC_API_KEY`, which is not documented ([cloud-environments](https://code.claude.com/docs/en/cloud-environments)).
- Whether `claude -p` runs project hooks and `.mcp.json` servers in a folder you never trusted, and whether agent-team teammates start in `-p` or SDK sessions. Neither is confirmed. The pages to check are [headless](https://code.claude.com/docs/en/headless) and [agent-teams](https://code.claude.com/docs/en/agent-teams).
- Which model the price of $2 / $10 per MTok belongs to, and which figure is input and which is output. Also Python SDK changes after 0.2.194, where the SDK's changelog on GitHub stops ([PyPI](https://pypi.org/project/claude-agent-sdk/)).
