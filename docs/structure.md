# The harness structure

A harness is everything around the model that decides what it sees and what it can do. This repository splits that into eight components, keeps them in one directory, and generates each tool's own files from it.

## The eight components

The split and the file names are the ones Google Research's Harness² uses, so `harness/` is also a tree that Harness² can read and edit.

| | Component | File in `harness/` | When the model sees it | What belongs there |
| --- | --- | --- | --- | --- |
| c1 | System prompt | `systemprompt.md` | every request | Who the agent works for and how work is done. Short. |
| c2 | Guardrails | `guardrails.md` | every request | Rules with no exceptions, each with what to do instead. |
| c3 | Long-term memory | `LongTermMEMORY.md` | every request | Dated lessons that should outlive a session. Empty at the start. |
| c4 | Tool guidance | `tool_descriptions/tool_guidance.md` | every request | How to use tools well. Only what a capable model does not already do. |
| c5 | Subagents | `sub_agents/<name>/AGENT.md` | name and description always; the body only inside the subagent | A role that works in its own context and returns a report. |
| c6 | Skills | `skills/<name>/SKILL.md` | name and description always; the body when loaded | A procedure needed only sometimes. |
| c7 | Scripts | `scripts/<name>.py` | never, unless run | Deterministic helpers. `guard.py` is the policy check every hook calls. |
| c8 | Plugins | `plugin/<name>.ts`, `plugin/<name>.py` | never | Code inside the tool loop. `.ts` files are OpenCode plugins, `.py` files are hooks for the SDK harness. |

`harness/policy.toml` is not one of the eight. It is the part of the guardrails that code can check: secret paths, protected paths and blocked command patterns.

## Three questions that place a new idea

1. **Must it hold every time, and can code check it?** Put it in `policy.toml`. A rule in a prompt is a request the model can skip; a hook is a gate. Explain the rule in `guardrails.md` as well, so the model rarely walks into the gate.
2. **Is it needed on every task?** Then it is always-on text (c1 to c4), and every line is paid for on every request of every session. The four files together are about 1,500 tokens here. Keep asking what can leave.
3. **Is it needed only sometimes?** Make it a skill (a procedure) or a subagent (a role with its own context). Only its one-line description is always sent. The description is what makes the model load it, so it says what the thing does and when to use it.

## Where each component lands

`python tools/sync.py` writes these files. They are committed, so each tool works without running anything.

| Component | Claude Code | GitHub Copilot (CLI and VS Code) | Goose | OpenCode 1.x | SDK harness |
| --- | --- | --- | --- | --- | --- |
| c1 to c4 | `AGENTS.md` | `AGENTS.md` | `AGENTS.md` | `AGENTS.md` | reads `harness/` |
| Skills | `.claude/skills/` | `.agents/skills/` | `.agents/skills/` | `.agents/skills/` | reads `harness/skills/` |
| Subagents | `.claude/agents/<name>.md` | `.github/agents/<name>.agent.md` | `.agents/agents/<name>.md` | `.opencode/agent/<name>.md` | reads `harness/sub_agents/` |
| Policy guard | hook in `.claude/settings.json` | `.github/hooks/harness-guard.json` | plugin in `.agents/plugins/harness-guard/` | `.opencode/plugin/harness-guard.ts` | `sdk_harness/policy.py`, in process |

Every hook calls the same script, `.agents/plugins/harness-guard/scripts/guard.py`, with the same `policy.toml` next to it. The script speaks each tool's protocol: exit code 2 with a reason on standard error for Claude Code, Goose and OpenCode, a JSON deny decision for Copilot. It only denies or stays silent. If it cannot understand its input it lets the call through, because a guard that blocks everything when confused gets switched off.

That all five load the tree, each instruction text exactly once, and that the guard stops a denied call in each of them was measured on 2026-12-30; see `docs/harnesses.md`.

### Why there is no CLAUDE.md

Claude Code reads `AGENTS.md` by itself when no `CLAUDE.md` exists. Copilot reads both files and follows imports, so a `CLAUDE.md` that imports `AGENTS.md` would put the same text into Copilot's context twice. One file avoids the problem. If a repository needs Claude-only instructions, add a `CLAUDE.md` whose first line is `@AGENTS.md` and accept the duplicate in Copilot, or keep the Claude-only part in `.claude/rules/`.

## Changing the harness

```bash
# 1. edit files under harness/
python tools/sync.py            # 2. regenerate what the tools read
python tools/sync.py --check    # what CI runs: fails if generated files and harness/ disagree
python -m bench selfcheck       # 3. the benchmark is sound (free)
python -m bench run --harness sdk --variant v2    # 4. measure against the baseline (costs money)
python -m bench report
```

Never edit a generated file. `AGENTS.md` is the exception with a rule: the generator owns only the block between its two marker comments, and text outside the block is kept.

To install the harness into another repository:

```bash
python tools/sync.py --dest ../other-repo --targets claude,copilot
```

## What the tree does not do

- It is not a sandbox. The guard is a tripwire for mistakes: it matches command text and file names. A determined command can be spelled another way. Whatever must never be reachable has to be kept out of the process by the environment it runs in.
- It does not install MCP servers. Each tool has its own MCP configuration file, and nothing here needs one yet.
- It does not cover OpenCode 2. That generation has a different plugin interface and does not load the plugin written here. Instructions, skills and subagents should carry over; this was not tested.
