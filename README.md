# A personal agent harness, with the means to measure it

A harness is everything around a model that decides what it sees and what it can do: instructions, tools, memory, skills, subagents, hooks, the loop. This repository keeps one harness in one place, makes it work in five agent tools, and measures every change to it.

It is a place to learn harness engineering by doing it, built around the tools its owner works with: Claude Code, GitHub Copilot, Goose, OpenCode and Google Research's Harness², on the Claude API, AWS and Azure.

```
harness/                        one source of truth: system prompt, guardrails, memory, tool guidance,
   |                            subagents, skills, scripts, plugins, and a policy that code enforces
   |
   +-- tools/sync.py ---------> AGENTS.md, .claude/, .agents/, .github/, .opencode/
   |                            what Claude Code, Copilot, Goose and OpenCode each read
   |
   +-- sdk_harness/ ----------> a small agent harness on the Anthropic Python SDK that reads harness/
   |                            directly; written to be read
   |
   +-- harness2_bridge/ ------> lets Harness² propose edits to harness/, using this repository's tasks
   |
bench/                          the same tasks through every tool, stock and with harness/ installed:
                                hidden checks on the end state, tokens counted on the wire
```

## Start here

Nothing in this block calls a model or needs a key.

```bash
uv sync
uv run pytest -q                        # the code works
uv run python tools/sync.py --check     # the generated files match harness/
uv run python -m bench selfcheck        # every benchmark task is solvable and none passes untouched
```

Then, with credentials for the Claude API (`docs/environment.md` explains where the key lives and why it never reaches a harness under test):

```bash
uv run python -m sdk_harness run "Explain what this project does" --workspace . --permission-mode readonly
uv run python -m bench wiring           # does each installed tool really load the harness? (a few cents each)
uv run python -m bench run --harness sdk --variant baseline
uv run python -m bench run --harness sdk --variant v1
uv run python -m bench report
```

## What is where

| Path | What it is | Read |
| --- | --- | --- |
| `harness/` | The harness itself. The only place to edit. | [docs/structure.md](docs/structure.md) |
| `tools/sync.py` | Renders `harness/` into each tool's own files, and checks that they still match. | [docs/structure.md](docs/structure.md) |
| `AGENTS.md`, `.claude/`, `.agents/`, `.github/`, `.opencode/` | Generated. Committed so that each tool works without running anything. | |
| `sdk_harness/` | An agent loop, tools, policy, hooks and subagents on the Anthropic SDK, about 1,700 lines. | [docs/sdk-harness.md](docs/sdk-harness.md) |
| `bench/` | Tasks, one adapter per tool, the wiretap, the runner and the report. | [docs/benchmark.md](docs/benchmark.md) |
| `bench/baselines/` | Result sets that were kept. | [docs/baseline.md](docs/baseline.md) |
| `harness2_bridge/` | Runs Harness² on the bench tasks. | [harness2_bridge/README.md](harness2_bridge/README.md) |
| `patterns/` | Runnable orchestration shapes: fan-out, a lead with a team, several attempts and a judge. | [patterns/README.md](patterns/README.md) |
| `examples/` | The SDK's own tool runner in sixty lines, next to the hand-written loop. | |
| `docs/harnesses.md` | What each tool loads and sends, as measured here. | |
| `docs/research/` | What vendor documentation and source code say about each tool, with a source for every statement. | |
| `learning/` | A study plan mapped to the Claude Certified Architect blueprints, and a first self-assessment. | [learning/README.md](learning/README.md) |
| `docs/environment.md` | Installation, versions, credentials. | |

## What has been measured so far

All of it on 2026-12-30, with Claude Sonnet 5.6 at effort `medium`. Details and caveats are in the linked pages; numbers from one machine and two repetitions are a starting point, not a verdict.

**Every tool loads the harness, exactly once, and the policy guard stops a denied command in each** ([docs/harnesses.md](docs/harnesses.md)). This is checked on the wire and on the end state, not by asking the model.

**What a tool sends before it has done anything differs by a factor of ten.** The first request for a one-word task carries about 2,100 input tokens in the SDK harness, 6,400 in Goose, 10,500 in OpenCode, 19,500 in Claude Code and 22,300 in Copilot CLI. The harness tree adds 1,400 to 1,900 on top, on every request.

BASELINE_SUMMARY

**Harness² ran one full step on these tasks** with Sonnet 5.6 as executor and improver, through the bridge: four task runs, four improver sessions, 45 model calls, $0.89. Its improver examined the runs and kept the harness unchanged, with reasons, and it pointed out a real defect in this tree along the way (since fixed). The run and its limits are described in [harness2_bridge/README.md](harness2_bridge/README.md).

Some things only showed up when measured: Claude Code does not read `AGENTS.md` when the project sits inside its own temp directory; a `CLAUDE.md` that imports `AGENTS.md` doubles the instructions in Copilot; OpenCode installs 64 MB of packages into a project that has a `.opencode/` directory before it starts; a benchmark that names its scratch directory after the task tells the agent what is being tested. Each is in [docs/harnesses.md](docs/harnesses.md) or [docs/benchmark.md](docs/benchmark.md).

## Changing the harness

1. Edit files under `harness/`.
2. `python tools/sync.py`, then commit the source and the generated files together.
3. `python -m bench run --harness <tool> --variant v2`, and compare with the baseline in `python -m bench report`.

A line in the harness has to pay for itself: either a task fails without it, or a task gets cheaper with it. [docs/structure.md](docs/structure.md) says where a new idea belongs (always-on text, a skill, a subagent, or code that enforces it).

## Safety

- No credential belongs in this repository. A scan for key-shaped strings runs in CI (`harness/scripts/check_secrets.py`).
- The policy guard is a tripwire against mistakes. It is not a sandbox.
- The benchmark runs agents with their tool calls approved automatically. Run it in a container or virtual machine you can lose.
- Harness² executes model-written code with network access and no spending cap. Read its README section on hazards before a real run.

## Status

A first version, built in one sitting. The tasks and the first harness tree were written together, the benchmark has nine small tasks, and only the Claude API route has been run (not Bedrock, Claude Platform on AWS or Foundry). [docs/superpowers/specs/2026-12-30-personal-harness-design.md](docs/superpowers/specs/2026-12-30-personal-harness-design.md) records the approaches that were weighed and the choices made.
