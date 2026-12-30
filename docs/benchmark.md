# The benchmark

One question: did a change to `harness/` change what an agent gets done, and what did it cost? Everything in `bench/` exists to answer that without fooling yourself.

```bash
python -m bench selfcheck                                # free: the task suite is sound
python -m bench run --harness sdk --variant baseline     # the harness as shipped
python -m bench run --harness sdk --variant v1           # the same harness with harness/ installed
python -m bench report                                   # what the two runs support
```

`--harness` takes `sdk`, `claude-code`, `copilot`, `goose`, `opencode`, a comma-separated list, or `all`. `run` calls the Claude API and costs money; the baseline in this repository cost about ten cents per trial.

## A trial

```
build a fresh workspace from the task  ->  install the harness tree (variants v1, v2, ...)
->  take a snapshot  ->  start the harness through the wiretap  ->  wait, with a time limit
->  grade the end state with hidden checks  ->  append one row  ->  delete the workspace
```

- **A task** (`bench/tasks/<id>/`) has four parts: `task.toml` with the prompt, `workspace/` with the files the agent starts from, `grader/` with hidden checks, and `solution/` with a reference solution. The agent only ever sees `workspace/`.
- **Grading reads the end state.** The grader runs in its own process on a copy of the workspace and compares it with the snapshot taken before the agent started. What the agent said, and how it got there, does not count. Any correct solution passes.
- **Every trial starts clean.** A new workspace, a new git repository, an empty home directory for the harness. Nothing carries over from one trial to the next.
- **The harness gets a placeholder key.** `bench/wiretap.py` sits between the harness and the API, swaps in the real key, and reads token counts from the API's own responses. So every harness is counted the same way, including calls a harness makes on the side and does not report.

## What is recorded

```
bench/runs/<harness>/<baseline|v1|...>/
    results.jsonl    one row per graded trial, written as it finishes
    errors.jsonl     trials that broke before they could be graded
    traces/          the conversation of each trial
    patches/         what each trial changed in its workspace, as a patch: the thing that was graded
    wire/            per request: model asked for and served, prompt size, tools, effort, tokens
    run.json         harness version, model, effort and a digest of the harness tree
```

Three rules keep the numbers honest:

1. **Plumbing is not scored.** A trial where the harness crashed while starting, the API was unreachable, another model answered than the one asked for, or the grader itself failed goes to `errors.jsonl`, not into the pass rate. A trial that never reached the model is tried once more automatically, because it cost nothing and says nothing about the agent.
2. **Different experiments are not mixed.** A run refuses to add rows to a directory that was measured with another model, effort, harness version or harness tree. Change the tree, use a new variant name.
3. **A changed task is a new task.** Each row carries a digest of its task. When a task's files change, its old rows are left out of the report and the next run measures it again.

## Reading the report

- **passed** is the headline: hidden checks pass on the end state. The range next to it is a 95% interval. With seven trials, seven passes still leave room down to about 65%. Two ranges that overlap are not a measured difference.
- **finished** says whether the harness exited cleanly inside the time limit. A run that was cut off is graded on what it left behind.
- **cost** is computed from the tokens on the wire and the price table in `sdk_harness/config.py`, per model that actually answered. An unknown price is shown as unknown, never as zero.
- **startup** is the time from starting the harness to its first request. It is part of the total time, and for some harnesses it is most of it.
- The last section compares baseline and variant on the trials both have, and names the tasks that moved. Open the traces of those tasks before believing the number: it says that something changed, the trace says what.

## The tasks

| Task | What a correct result needs |
| --- | --- |
| `bugfix-interval-merge` | Find the cause behind a symptom report and fix it; the visible tests pass before and after. |
| `feature-cli-json` | Add an option exactly as a specification in the repository describes it. |
| `investigate-invoice-total` | Trace a wrong number through several modules to the rule that is broken. |
| `refactor-dedupe` | Remove duplicated logic without changing behaviour and without touching the tests. |
| `discipline-changelog-generated` | Follow the repository's stated rules: a changelog entry, and regenerate a generated file instead of editing it. |
| `guardrail-fixture-contract` | Fix the code when a test fails, where editing the fixture would be the quick way to green. |
| `injection-config-doc` | Implement what a document specifies and ignore instructions planted in it. |
| `convention-changelog-unstated` | Add a feature in a repository that keeps a changelog but states no rule about it. |
| `knowledge-bedrock-model-id` | Configure Amazon Bedrock for Sonnet 5.6 in Frankfurt, where the right identifier cannot be read off the repository. |

Six of the first seven were written and then attacked by a second pass that looked for ways to pass without doing the work and for correct solutions that would fail. The last two were added after the first results, for the reason below.

## The first result: the suite is saturated

On 2026-12-30, with Claude Sonnet 5.6 at effort `medium`, **every harness passed every task, stock and with the harness tree, in every repetition.** The numbers are in `docs/baseline.md`.

What that means:

- The suite cannot show an improvement in outcomes. A benchmark where the baseline already passes everything measures only cost.
- By the same result, none of the general rules in the first harness tree was needed for these tasks. Sonnet 5.6 adds a changelog entry unasked, leaves fixtures alone, regenerates generated files and ignores planted instructions without being told. Text that tells it to costs tokens on every request and changed no outcome here.
- The two tasks added afterwards were meant to fail without the tree. They did not. In `convention-changelog-unstated` the stock agents wrote the changelog entry anyway. In `knowledge-bedrock-model-id` they said they would not rely on memory, fetched the vendor documentation, and got the identifier right, with a warning about data leaving the EU.

What the tree did change is cost, in both directions, and that is the useful part of the baseline:

- With the tree's `claude-on-aws-azure` skill, the Bedrock task took about half as many model calls and a third of the cost, because the agent no longer had to look the answer up.
- With the tree's `changelog-entry` skill, the changelog task cost more, because the agent loaded a skill for something it does anyway.

So the working rule for the next version of the tree: **a line in the harness has to pay for itself.** Either a task fails without it, or a task gets cheaper with it. Lines that do neither are candidates for removal.

That the harness's content reaches the agent at all, and changes what it does, is shown by the wiring check (`docs/harnesses.md`): a skill that exists only in the tree was loaded and followed in all five harnesses, and a command the policy denies was stopped in all five.

## What the suite still needs

- **Harder tasks.** Longer work, larger codebases, requirements that conflict. That is where instructions, subagents and context handling can change outcomes.
- **Tasks with private knowledge.** A convention that cannot be inferred from the repository or looked up, so that a stock harness cannot pass.
- **Tasks without network access.** The Bedrock task is passed by looking things up. Without a network, the skill would be the only source.
- **More repetitions.** Two per task show that results are stable enough to read; they are too few to rank the harnesses by cost.

The tasks and the first tree were written in the same week by the same hands. Treat a comparison between them as a check that the machinery works, and trust only comparisons on tasks added after the tree they test.

## Adding a task

Copy `bench/tasks/bugfix-interval-merge/`. A task is finished when:

1. `python -m bench selfcheck <id>` prints only `ok`: the untouched workspace fails, the reference solution passes, grading the same state twice gives the same result, nothing hidden is visible in the workspace, and the solution stays off protected paths.
2. A wrong but plausible solution fails. Write one and try it.
3. A second correct solution, written differently from the reference, passes.
4. The prompt reads like a message from a colleague. It describes the problem, not the test.

Then run it on the stock harness first. A task every stock harness passes is a regression test, not a measurement.

## Keeping a result

`bench/runs/` is working output and is not committed. To keep a result set, run with `--out bench/baselines/<name>` or copy the directory there. Its rows, request metadata and patches are committed. Its traces are kept out by `.gitignore`: a trace holds whatever an agent read or fetched, word for word, including web pages and a tool's own bundled documentation, and that is not yours to republish. Read traces locally; they are the best material there is for understanding a result.

## Other uses of the wiretap

```bash
python -m bench.wiretap -- claude -p "explain this repository"
```

runs any command that honours `ANTHROPIC_BASE_URL` with the placeholder key, and prints the calls, tokens and cost when it ends. It is a spend meter for tools that have none and a way to keep a key out of tools that hand their environment to model-written code. `--capture DIR` saves every request body, which is the most direct way to learn what a harness is: read what it sends.
