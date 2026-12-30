# Personal multi-harness setup: design

Date: 2026-12-30. Status: built as a first version, open for review in the pull request that adds it.

This design was written and built in one pass, without a separate approval step, because the request was to set the environment up and work out the structure directly. The approaches below are the ones that were weighed; the pull request is the place to overrule the choice.

## What was asked for

A place to learn harness engineering by doing it, for someone who works with Claude Code, GitHub Copilot in VS Code, Goose and Google Research's Harness² as a reference, deploys mainly on AWS (with Azure, Amazon Bedrock and the Claude API in use) and is on the Claude Architect certification path. Concretely:

- set up the environment and install the harnesses,
- work out a personal harness structure in this repository,
- wire in a Claude API key and test with Claude Sonnet 5.6,
- make improvements measurable ("benchmark my improvements"),
- use the Anthropic Python SDK as a second path, a foundation of its own,
- test the owner's knowledge of harnesses against the current state of the field.

## Why (my reading)

A harness is everything around the model: instructions, tools, memory, skills, subagents, hooks, the loop. Learning to improve one needs three things that a folder of prompt files does not give: a single place where a change is made, a way to see what each tool really does with that change, and a measurement that says whether the change helped. The structure follows from those three.

## Goals

1. One source of truth for the personal harness, usable from every tool in the stack.
2. Every claim about what a harness loads or sends is checked against the wire or the end state, not taken from documentation.
3. A benchmark where "better" means hidden checks pass on the end state, with cost and time counted the same way for every harness.
4. A harness small enough to read in an afternoon, on the Anthropic SDK, that follows the same structure.
5. Nothing secret in a public repository, by construction and by check.

## Not goals

- A new general-purpose agent framework. The SDK harness is for learning and for experiments.
- A leaderboard of tools. Five harnesses run the same tasks so that their differences can be seen, not ranked for others.
- Coverage of every harness. Codex, Gemini-family tools and others can be added through the same seams.

## What would make this a failure even if it runs

- A benchmark that rewards the harness it was written next to. The tasks and the first harness tree were written in the same week by the same hands, so version 1 of the comparison is weak evidence; the repository says so wherever results are shown.
- Numbers that look precise and are not. Seven tasks and one repetition give wide intervals; the report prints them.
- A setup that only works in the session that built it. Everything is driven by commands in this repository and pinned versions.

## Constraints found while building

- The four tools read different files and speak different hook protocols. AGENTS.md is the only instruction file all of them read; skills live in `.agents/skills` for three of them and `.claude/skills` for Claude Code; each has its own subagent directory and its own hook format.
- Claude Code reads AGENTS.md only when there is no CLAUDE.md, and Copilot expands a CLAUDE.md that imports AGENTS.md, which would load the text twice. One instruction file avoids both problems.
- Sonnet 5.6 rejects request shapes that older harness code sends (fixed thinking budgets, sampling parameters, forced tool choice, edited history). The SDK harness has to be written for the current rules.
- An API key cannot be stored for the Claude API as a network secret in the cloud environment; it can only be an environment variable that every session in that environment can read. The key therefore stays out of the repository and out of every harness process (see `docs/environment.md`).
- Harness² pins OpenCode 1.14.18 and documents only a Google Vertex AI setup.

## Approaches

**A. Native-first.** Write Claude Code's files (`CLAUDE.md`, `.claude/`), and separately Copilot's, Goose's and OpenCode's. Each tool gets its best-fitting configuration. The cost is four copies of every rule, drifting apart, and no single thing to measure.

**B. Standards only.** Keep just AGENTS.md and `.agents/skills`, the parts that are shared. Nothing to generate. The cost is that hooks and subagents, the parts that enforce and delegate, are left out for most tools, and Claude Code does not read `.agents/skills`.

**C. One source tree, generated native files (chosen).** `harness/` holds eight components in the layout Harness² uses. `tools/sync.py` renders them into each tool's own files, and a check fails when the rendered files and the source disagree. The cost is a generator to maintain (about 300 lines) and the rule "never edit generated files".

**D. An existing sync tool** (rulesync, Ruler and similar). Less code to own. The cost is a fast-moving dependency in the one place that has to be understood completely, no control over the Harness² layout, and no hook wiring that matches a shared guard script.

C was chosen because it serves all three needs at once: one place to change, a layout that Harness² can also edit, and a tree that the benchmark can install or leave out to produce a clean comparison. D remains a reasonable replacement for `tools/sync.py` later, once the structure is settled.

## The design

```
harness/                 the source of truth: eight components (system prompt, guardrails, memory,
                         tool guidance, subagents, skills, scripts, plugins) plus policy.toml
tools/sync.py            renders harness/ into AGENTS.md, .claude/, .agents/, .github/, .opencode/
sdk_harness/             a readable agent harness on the Anthropic Python SDK; reads harness/ directly
bench/                   tasks with hidden checks, one adapter per harness, a wiretap, a report
harness2_bridge/         runs Harness² on the bench tasks, so its improver can edit harness/
patterns/                small runnable examples of orchestration shapes
docs/, learning/         what was measured, what was verified in primary sources, and a study plan
```

Rules that hold the parts together:

- A rule that code can check is enforced in code. `harness/policy.toml` is read by the SDK harness directly and by `harness/scripts/guard.py`, which every other tool calls from its own hook. The prose in `guardrails.md` explains the rules to the model; it is not what stops a call.
- The benchmark hands a harness a placeholder key. A local pass-through (`bench/wiretap.py`) swaps in the real key on the way out, counts tokens from the API's own usage fields and records what each request contained.
- A comparison is always "baseline" (the tool as shipped) against "v1", "v2" and so on (the same tool with `harness/` installed), on the same tasks, model and effort.

## Calls I made (not decisions the owner took)

- Python, standard library first. The only runtime dependency is the Anthropic SDK, for the SDK harness.
- The Harness² file layout for `harness/`, so that the same tree is valid input for Harness².
- One instruction file (AGENTS.md), no CLAUDE.md.
- Server-side refusal fallbacks switched on by default in the SDK harness (`--no-fallback` turns them off).
- Effort "medium" for every benchmark run, stated explicitly to every harness.
- OpenCode 1.x as the OpenCode generation to support, because Harness² drives that generation.
- Benchmark results that are worth keeping are committed under `bench/baselines/`; day-to-day output in `bench/runs/` stays local.

## Left open

- Which of the certification's domains to turn into the next benchmark tasks (see `learning/`).
- Whether the SDK harness should grow a Bedrock or Claude Platform on AWS configuration that is exercised in CI. The provider switch exists; only the Claude API path has been run.
- Harder tasks. If stock harnesses already pass most of the suite, it cannot show an improvement, only a cost.
