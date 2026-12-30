# The five harnesses, as measured here

What each harness loads, sends and costs before it has done any work, measured on 2026-12-30 with Claude Sonnet 5.6 at effort `medium`. Everything on this page comes from a run on one machine. Reproduce it before relying on it:

```bash
python -m bench wiring      # does each harness load the harness tree, and does the guard fire?
python -m bench overhead    # how large is the first request, stock and with the tree?
```

Both cost a few cents per harness. What vendor documentation says about these tools is in `docs/research/`.

| Harness | Version measured | Started as |
| --- | --- | --- |
| SDK harness (this repository) | Anthropic Python SDK 2.25.0 | `python -m sdk_harness run ... --json` |
| Claude Code | 2.1.358 | `claude -p ... --output-format stream-json --verbose` |
| GitHub Copilot CLI | 1.0.129 | `copilot -p ... --output-format json`, with a model you bring |
| Goose | 1.64.0 | `goose run -q --no-session --output-format stream-json -t ...` |
| OpenCode | 1.19.6 | `opencode run ... --format json` |

The exact flags and environment for each are in `bench/adapters.py`, one short class per harness.

## Does each harness load the tree?

The wiring check installs a copy of `harness/` with a marker in each component, asks for three steps, and then reads the request bodies and the end state. It does not ask the model what it saw.

| Harness | Always-on text in the first request | Skill listed | Skill loaded and followed | Subagent listed | Guard called | Denied command stopped |
| --- | --- | --- | --- | --- | --- | --- |
| SDK harness | once | yes | yes | yes | in process | yes |
| Claude Code | once | yes | yes | yes | yes | yes |
| Copilot CLI | once | yes | yes | yes | yes | yes |
| Goose | once | yes | yes | yes | yes | yes |
| OpenCode | once | yes | yes | yes | yes | yes |

"Once" matters as much as "yes": text that arrives twice is paid for twice and nothing warns you.

Two follow-up measurements with the same markers:

| Installed files | Claude Code | Copilot CLI | Goose | OpenCode |
| --- | --- | --- | --- | --- |
| Everything `tools/sync.py` writes, all four tools at once (the state of this repository) | text, skill and subagent each once | each once | each once | each once |
| `AGENTS.md` plus a `CLAUDE.md` that contains `@AGENTS.md` | text once | **text twice** (about 1,250 more input tokens per request) | text once | text once |
| Only Claude Code's files (`AGENTS.md`, `.claude/skills/`, `.claude/agents/`) | (its own) | skill and subagent found | skill and subagent found | skill found, subagent not |

So keeping skills in both `.agents/skills/` and `.claude/skills/` does not list them twice in any of the four tools, and a `CLAUDE.md` that imports `AGENTS.md` does double the instructions in Copilot. Both results are why the generator writes what it writes.

## What does each harness send first?

The first request for the prompt "Reply with the single word: ready", in an empty project.

| Harness | System prompt (characters) | Tools | Input tokens, stock | Input tokens, with the tree | The tree adds | `max_tokens` |
| --- | --- | --- | --- | --- | --- | --- |
| SDK harness | 1,072 | 3 | 2,115 | 4,002 | 1,887 | 64,000 |
| Goose | 4,262 | 17 | 6,378 | 7,901 | 1,523 | 64,000 |
| OpenCode | 9,296 | 10 | 10,511 | 12,048 | 1,537 | 32,000 |
| Claude Code | 8,383 | 14 | 19,470 | 20,826 | 1,356 | 128,000 |
| Copilot CLI | 24,905 | 19 | 22,252 | 23,650 | 1,398 | 48,000 |

How to read it:

- The stock numbers are the price of admission: what every request carries before your task. Between the smallest and the largest harness there is a factor of ten.
- The tree adds 1,400 to 1,900 tokens to every request. Prompt caching makes repeats cheap, but the first request of every session pays in full, and the text competes with the task for the model's attention. Each line in `harness/` should be able to say what it buys.
- Claude Code puts instruction files and the skill list into the conversation, not into the system prompt, which is why its system prompt has the same size with and without the tree.
- All five sent the same effort setting because the adapters set it. Left alone, they differ (see the next section).

## Things that only showed up when measured

These are observations from this machine, each with the version it was seen on.

- **Claude Code skips AGENTS.md inside its own temp directory.** With the project under `/tmp/claude-<uid>/`, Claude Code 2.1.358 loaded skills and subagents but not `AGENTS.md` (0 of 3 runs). The same project anywhere else (`/tmp/...`, `/var/tmp/...`) was loaded in every run. A Claude Code session's scratch directory and `TMPDIR` can point into that area, so a benchmark started from inside a session can silently measure a harness without its instructions. `bench/run.py` therefore refuses that location for workspaces.
- **OpenCode waits forever on an open standard input.** `opencode run` 1.19.6 started from a script did not create a session until its standard input was closed. Every adapter closes it.
- **OpenCode can fail before its first request.** It downloads its model list when a run starts. The first run after a pause sometimes ended with "Unexpected server error" and no request at all. The adapter keeps a copy of the list and points `OPENCODE_MODELS_PATH` at it, and the runner retries once any trial that never reached the model.
- **Goose's first request can go out without an effort setting.** Goose 1.64.0 fetches its model catalog in the background. Until it lands, the first request of a new installation carries no effort and no thinking setting; later requests do. The adapter reuses a catalog from an earlier run so that every trial starts the same way. Goose's documentation says an unset effort means `high` for Claude models, while the API's own default for Sonnet 5.6 is `medium`; the adapters set it explicitly for that reason.
- **Copilot CLI needs no GitHub sign-in for this.** With `COPILOT_PROVIDER_TYPE=anthropic`, a base URL, a key and `COPILOT_OFFLINE=true` it runs entirely against the Claude API. In `-p` mode it skips a repository's hooks unless `GITHUB_COPILOT_PROMPT_MODE_REPO_HOOKS=true` is set. Its request included a `temperature` field, which Sonnet 5.6 accepted in this configuration. Its own event stream reports no input-token counts in this mode, which is one reason the benchmark counts tokens itself.
- **OpenCode installs a package into your project.** When a project has a `.opencode/` directory, OpenCode 1.19.6 writes a `package.json` into it and installs its plugin package there with npm before the session starts: 64 MB of `node_modules`, hidden from git by a `.gitignore` it also writes. With an empty npm cache this took between about ten seconds and six minutes on this machine, all of it before the first request. The adapter shares one npm cache between trials, and the report shows startup time separately from total time.
- **OpenCode asks a second model for a session title** unless a title is given. The adapter passes `--title`, so the benchmark measures one model.
- **Claude Code's own cost figure agreed with the wire.** In the one run where both were compared, the cost Claude Code printed matched the cost computed from the token counts on the wire.

## Running against other platforms

The benchmark talks to the Claude API because that is where the key for this repository lives. Each tool can also reach Claude through Amazon Bedrock, Claude Platform on AWS or Microsoft Foundry; the variables are collected in `harness/skills/claude-on-aws-azure/references/platforms.md`. Those routes were not run here. Two facts decide most of the outcome before a single request is sent: on Bedrock the model identifier needs an inference-profile prefix, and Sonnet 5.6 has no `eu.` profile.

## GitHub Copilot in VS Code

Only the Copilot CLI was run here. According to GitHub's documentation (see `docs/research/github-copilot.md`), VS Code's Copilot harness is built on the same runtime and reads the same files this repository generates: `AGENTS.md`, skills in `.agents/skills/`, agents in `.github/agents/` and hooks in `.github/hooks/`. Opening this repository in VS Code is the way to check that, and the wiring markers from `python -m bench wiring --keep` show exactly what to look for.
