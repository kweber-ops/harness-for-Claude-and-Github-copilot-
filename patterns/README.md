# Orchestration patterns

How many agents, who decides the split, and who checks the result. Each pattern here is a short runnable file on the SDK harness, so the whole mechanism is visible. The same shapes exist in the other tools under their own names; the last section maps them.

Start with one agent. Add a second only when you can say which of these three problems you have:

- **Context.** The work needs reading that the main conversation will never need again. A subagent reads in its own context and returns a report.
- **Time.** Independent pieces could run at once.
- **Trust.** One attempt is not reliable enough, and a second, independent look would catch errors.

More agents never make the work cheaper. Every agent pays for its own context, and a brief that leaves something out produces a confident answer to the wrong question.

## 1. One agent, one loop

```
task -> [ model <-> tools ] -> answer
```

`python -m sdk_harness run "..." --workspace path/to/project`

The default. One conversation holds everything the agent learned, so nothing is lost in a handover. It stops being enough when the conversation fills with material that is no longer needed, or when wall-clock time matters and the work splits cleanly.

## 2. Fan-out and fan-in, split by code

```
            +-> worker (piece 1) -+
task -> code +-> worker (piece 2) -+-> one call that reads the reports -> answer
            +-> worker (piece 3) -+
```

[`fan_out.py`](fan_out.py)

Code decides the pieces before any model runs: one per file, per directory, per ticket. Each worker gets a narrow task and an empty context. A final call sees only the reports. Because the split is code, it is the same on every run, the number of workers is known, and a failed worker can be handled explicitly. Use it when the pieces are known in advance and independent.

What to watch: a worker that fails must show up as a failure in the fan-in, never as a missing section. And total tokens grow with the number of pieces even though the elapsed time does not.

## 3. One lead and a team, split by the model

```
task -> lead --delegate--> reader  --report--+
          |  --delegate--> reader  --report--+-> lead -> (skeptic checks the draft) -> answer
          +------------------------------------+
```

[`lead_and_team.py`](lead_and_team.py), team defined in [`team/`](team/)

The lead decides what to hand out, to whom, and whether a check is needed. The team is a harness directory: a system prompt for the lead and one `AGENT.md` per colleague. Nothing in the Python file orchestrates anything. Use it when the right split depends on what the lead finds along the way.

What to watch: the lead's brief is all a colleague knows, so a thin brief gives a thin report. You cannot know the cost of a run in advance. And a capable lead will not delegate small work at all: on a three-file project this example starts no colleagues, which is the right call.

## 4. Several attempts and a judge

```
          +-> attempt A -+
task ---> +-> attempt B -+-> judge (sees the task and the answers, shuffled, unlabelled) -> the chosen answer
          +-> attempt C -+
```

[`attempts_and_judge.py`](attempts_and_judge.py)

The same task several times, independently, then a separate call that picks. This is the selection step of Google Research's Harness² in its smallest form. Use it when a single attempt is often good but not reliably so, and judging an answer is easier than producing one.

What to watch: the attempts must not see each other, and the judge must not know which is which or in what order they were made, because a judge that knows the order tends to prefer the first. The cost is the number of attempts plus one.

## Mixing them

The patterns nest. A fan-out whose workers are each a maker followed by a checker; a lead whose colleagues fan out themselves; several attempts where each attempt is a small team. Before nesting, write down for each level which of the three problems it solves. A level that solves none of them only adds cost and one more place for a brief to lose information.

## The same shapes in other tools

| Shape | Claude Code | GitHub Copilot CLI | Goose | OpenCode 1.x | This repository |
| --- | --- | --- | --- | --- | --- |
| A named agent the model can start (pattern 3) | `.claude/agents/<name>.md` | `.github/agents/<name>.agent.md` | `.agents/agents/<name>.md` | `.opencode/agent/<name>.md` | `harness/sub_agents/<name>/AGENT.md`, started with the `delegate` tool |
| A headless run that a script can start many of (patterns 2 and 4) | `claude -p` | `copilot -p` | `goose run -t` | `opencode run` | `python -m sdk_harness run`, or `run_agent()` |

The first row is what `tools/sync.py` writes, and the wiring check confirmed that each tool tells the model about an agent defined there (`docs/harnesses.md`). The second row is how `bench/adapters.py` starts each tool. What was not examined here is how each tool runs several of its own agents at once; that part changes quickly, so read the tool's documentation before building on it.
