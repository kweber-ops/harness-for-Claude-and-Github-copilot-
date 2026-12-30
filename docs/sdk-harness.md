# The SDK harness

`sdk_harness/` is an agent harness written directly on the Anthropic Python SDK, about 1,700 lines, meant to be read. It is the second path of this repository: the first path configures harnesses other people built, this one shows what such a harness is made of, because every part is a file you can open.

```bash
uv sync
ant auth login                  # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
uv run python -m sdk_harness run "Find out why test_x fails and fix it" --workspace path/to/project --harness-dir harness
```

Without `--harness-dir` it runs bare: a one-line system prompt, a shell tool and a file tool. That bare form is the benchmark's baseline for this harness.

## Reading order

| File | What it answers |
| --- | --- |
| `loop.py` | What is an agent loop, and what are all the ways one response can end? |
| `context.py` | What is the model told before the first request, and why in that order? |
| `tools/__init__.py`, `tools/bash.py`, `tools/editor.py` | How is a tool call carried out, limited and reported back? |
| `tools/extra.py` | How do skills, subagents and "report a problem" work as tools? |
| `policy.py`, `hooks.py` | What is refused in code, and where does code run inside the loop? |
| `providers.py` | What changes between the Claude API, Claude Platform on AWS, Bedrock and Foundry? |
| `trace.py`, `config.py` | What is recorded, and how is cost computed? |

## The loop in one paragraph

Send the conversation. If the response stops with `tool_use`, run the tools it asked for, append all results in one user message, send again. If it stops with `end_turn` and has text, the run is complete. Every other stop reason has its own branch, and each ends the run with a status that says what happened: `capped` (the iteration backstop), `timeout`, `truncated` (`max_tokens`), `refused`, `empty_reply`, `schema_failed`, `error`. Only `completed` means the model said it was done.

## Decisions worth understanding

Each of these is a place where older harness code is wrong for current models.

- **History is append-only.** Current models tie their thinking blocks to the conversation that produced them. The loop sends back `response.content` unchanged and never edits or drops an earlier turn.
- **No thinking parameter, no sampling parameters, no forced tool choice.** Sonnet 5.6 rejects a thinking budget, `temperature` and `tool_choice` set to a specific tool. Depth is set with `effort`, which the harness always sends explicitly because the API default differs between models.
- **Tools run only when the stop reason is `tool_use`.** A response cut off by `max_tokens` can carry half a tool call.
- **All tool results of one response go back in one message.** Splitting them across messages teaches the model to stop calling tools in parallel.
- **Limits are recorded, not hidden.** The loop has an iteration backstop and a wall-clock limit. Reaching either is its own status, never reported as success.
- **No rule that the model must read a file before editing it.** The edit tool refuses an edit only when the file changed on disk after the model last saw it, and says so.
- **Truncation is visible.** Long tool output is cut in the middle with a marker that says how much was removed, so the model knows to ask for less.
- **The system prompt is byte-identical between runs.** No date, no path, no random order. The project directory goes into the first user message instead. That keeps the prompt cache shared between runs; `--no-cache` shows what caching saves.
- **The agent can say that something is wrong with its environment.** In unattended runs it has a `report_problem` tool. Its first real use here reported a bug in this harness: the shell tool removed part of Git's configuration variables, which broke every git command.

## Refusal fallbacks are on by default

If a safety classifier declines a request, the API can re-run it on a fallback model. The harness asks for that (`fallbacks: "default"`, with the beta header `server-side-fallback-2026-07-01`) on the Claude API, where the feature exists, and records every model that served a response in `models_served`. Turn it off with `--no-fallback`. On the other platforms it is off, because they do not offer it.

## Policy and hooks

`policy.py` decides what is refused; `hooks.py` is where the decision is applied inside the loop.

- The file tool checks its path exactly: inside the project, not a secrets file, not a protected path, with symbolic links resolved first.
- The shell tool has no typed path, so the guard works in two steps. Before a command, it refuses blocked patterns and commands that name a secrets file. After a command, it restores any protected file the command changed and tells the model.
- `--permission-mode readonly` switches off writes and the shell. `--permission-mode ask --interactive` asks a person before each write and command. Unattended runs never pretend that somebody could approve.
- The shell gets a scrubbed environment: variables whose names look like credentials are removed before any command runs.

A harness directory can add its own hooks: every `plugin/*.py` with a `register(hooks, cfg)` function is loaded at start.

## Subagents

With a harness tree, the model has a `delegate` tool. A subagent runs the same loop with the same tools in a fresh conversation and returns only its report, so the main conversation does not fill with intermediate reading. Several `delegate` calls in one response run at the same time. Their tokens and tool calls are added to the run's totals. `--no-subagents` removes the tool.

## Other platforms

`--provider aws`, `bedrock` or `foundry` builds the matching SDK client and adjusts the model ID (Bedrock needs an inference-profile prefix such as `global.anthropic.`). Only the Claude API path has been run by this repository. Treat the other three as a starting point and read `harness/skills/claude-on-aws-azure/` before relying on one.

## The SDK's own loop

The SDK ships a loop of its own, the tool runner. `examples/tool_runner_agent.py` solves a small task with it in about 60 lines. Use it when you want an agent and do not need to see or change the inside of the loop. This harness writes the loop by hand because hooks, policy blocks and subagents live inside it, and because the point here is to read it.
