# Assessment 1: key

Read this after answering. Each answer says what a full answer contains and where to read more. Sources for facts about tools and platforms are in `docs/research/`; measurements are in `docs/harnesses.md` and `docs/baseline.md`.

Scoring: 2 points for an answer with the main point and the reason, 1 point for the main point alone or a correct answer with a wrong reason, 0 otherwise. 30 points in total.

## A. Fundamentals

**1.** Do not run it. Tools run only when the stop reason is `tool_use`. A response cut off by `max_tokens` can carry a tool call whose input is incomplete even when it parses, so running it acts on half an instruction. Record the run as truncated, and either raise `max_tokens` or continue the turn, depending on the design. (`sdk_harness/loop.py`)

**2.** Current models tie their thinking blocks to the conversation that produced them. Editing or dropping an earlier turn while thinking blocks are sent back fails a check on the history, and the request is rejected. History has to be append-only. Ways to keep context small that respect this: limit a tool's output before it enters the history; hand reading-heavy work to a subagent that returns only a report; let the server compact the conversation and keep its compaction block; load procedures on demand as skills instead of keeping them in the prompt; start a new conversation from a summary you write. Any two.

**3.** B. A rule in a prompt is a request that the model can skip; a check before the tool call is a gate. A, C and D all depend on the model choosing to comply. The complete design uses B and also explains the rule in the instructions, so the model rarely walks into the gate. (`docs/structure.md`)

**4.** About the benchmark: it is saturated. If the baseline passes everything, the suite can only measure cost, and it cannot show an improvement in outcomes. About the tree: for these tasks and this model, none of its general rules was needed, yet every request pays for them. Next: add tasks that a stock harness fails (harder work, private conventions, no network), remove or demote lines that neither make a task pass nor make one cheaper, and keep what must hold every time in code. (`docs/benchmark.md`)

**5.** The API caches by prefix, in the order tools, system prompt, messages. Anything that differs early in that order invalidates everything after it. A path in the system prompt would give every project its own cache entry; in the first user message it leaves the system prompt identical everywhere. Silent cache breakers: a date or time in the prompt, a per-run identifier or path, tools or JSON keys in a different order on each run, a tool set that changes between requests. You notice by reading `cache_read_input_tokens` in the usage of repeated requests: zero means something in the prefix moves.

## B. The tools

**6.** Claude Code reads `CLAUDE.md`, follows the import, and has the text once. (Without any `CLAUDE.md` it reads `AGENTS.md` by itself.) Copilot CLI reads both files and follows the import, so the same text is in its context twice. Measured here: once in Claude Code, twice in Copilot CLI 1.0.129, about 1,250 extra input tokens on every request. One instruction file avoids it. (`docs/harnesses.md`)

**7.** Without `-p` (`--print`), Claude Code starts an interactive session and waits for input that never comes. Add `-p`. To bound the run: `--max-turns` and `--max-budget-usd`. A full answer also mentions that a headless run cannot ask for permission, so the tools it may use have to be allowed up front, and `--output-format json` for a result a script can read.

**8.** Any three, for example: the workspace sat in a directory the harness treats specially, so its instruction file was never loaded (Claude Code and its own temp directory); the harness waited on an open standard input and the "slow" run was a hang (OpenCode); one harness ran at a different effort level than the others because defaults differ; the first request of a fresh installation went out with different settings than later ones (Goose's model catalog); a harness made extra calls to a second model that its own report leaves out (session titles); a package install at startup was counted as agent time (OpenCode's plugin package); the harness's own token report was incomplete; the API answered with a fallback model; infrastructure failures were counted as task failures; a trial inherited files from the one before it.

**9.** Always in context: the skill's name and description. On demand: its body and any files next to it. The description decides, because it is all the model sees when it chooses; it should say what the skill does and when to use it. Locations: Claude Code reads `.claude/skills/`; Copilot, Goose and OpenCode read `.agents/skills/` (they also read some other locations, including `.claude/skills/`). That difference is why this repository generates both.

**10.** System prompt, guardrails, long-term memory, tool guidance, subagents, skills, scripts, plugins. At k=1: four task runs (the starting harness, one for each of two proposed edits, one for the composed harness) and four improver sessions (two edits, one composition, one lesson). It is weak evidence because at k=1 the composed harness is adopted without being compared with the starting one; the blind selection step exists only from k=2. One run each is also a single sample, and Harness² never sees a grade while it works.

## C. Architect scenarios

**11.** C. Sonnet 5.6 is offered on Bedrock through inference profiles with the prefixes `global.`, `us.` and `in.`. There is no `eu.` profile for it, and the plain ID is rejected. From Frankfurt only `global.` works, and global routing can process a request outside the EU, which is exactly what the requirement forbids. So A does not exist, D fails, and B works technically while breaking the requirement silently. The architect's job is to surface the conflict: a model with an `eu.` profile, or a documented decision to accept global routing. (Checked 2026-12-30; `harness/skills/claude-on-aws-azure/`)

**12.** Residency decides, because it is the one requirement that cannot be traded. Deploy through the bank's own cloud provider's surface for Claude. The bank gives up same-day features (provider surfaces lag and lack some features) and a loop hosted by Anthropic: it has to run the agent loop and keep the session state itself. An answer that claims all three can be had is wrong; so is one that picks the most capable option and treats residency as negotiable.

**13.** Not yet. One task changed in one run each. The 95% interval for 6 of 7 is roughly 49% to 97%, and for 7 of 7 roughly 65% to 100%; they overlap almost completely. Needed: several repetitions per task, a comparison on the same tasks and repetitions (which tasks moved, and do they move again), more tasks, one change at a time, a threshold decided before looking, and a read of the trace of the task that flipped. And a suite at 7 of 7 has no room left to show the next improvement.

**14.** A gate belongs before actions that cannot be undone or that are expensive to get wrong: a billing change, a deletion, a message to a customer. Reversible steps run without one and are covered by other controls: narrow permissions per tool, parameters constrained in code (for example, a confirmation can only go to the address on file), an audit log, and the ability to roll back. Gating everything trains people to approve without reading.

**15.** The API returns an error: Sonnet 5.6, like the other current flagship models, rejects `tool_choice` values that force a tool. Leave tool choice on automatic, declare the tool with `strict: true` so its input must match the schema, and say in the prompt which tool to use first; or use structured outputs when the goal is a response in a fixed format. In the exam, answer what the guide teaches, because the guide defines what is asked. In production, follow the model's documentation. Knowing that the two differ is the point of the question.
