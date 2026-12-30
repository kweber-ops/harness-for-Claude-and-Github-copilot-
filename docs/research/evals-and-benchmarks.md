# Evaluating and benchmarking harnesses

This page covers how to measure a change to an agent harness honestly: repeated trials, confidence intervals, paired comparisons and grading the end state. It also covers the public benchmarks and runners you can use, with their caveats, and the request rules of current Claude models that break older evaluation code.

Checked on 2026-12-30 against primary sources; a second pass re-opened the sources and its corrections are applied. This area changes weekly, so open the linked source before relying on a detail.

## In short

- A score belongs to the model and the harness together. A harness, also called a scaffold, is the system around a model that lets it act as an agent. With the model held fixed, LangChain moved one agent from 52.8 to 66.5 on the coding-agent benchmark Terminal-Bench 2.0 by changing only the harness ([LangChain, 17 Feb 2026](https://www.langchain.com/blog/improving-deep-agents-with-harness-engineering)).
- Scores are noisy. Sandbox resource settings alone spread Terminal-Bench 2.0 scores by 6 points ([Anthropic, 5 Feb 2026](https://www.anthropic.com/engineering/infrastructure-noise)). On the coding benchmark SWE-bench Verified, the pass rate of a single run varies by 2.2 to 6.0 points depending on which run you pick ([arXiv:2602.07150](https://arxiv.org/abs/2602.07150)).
- Compare two variants on the same tasks, run every task several times, and judge the per-task differences. Set the metric and the improvement threshold before the run, and change one setting at a time ([Anthropic, 13 Nov 2026](https://www.anthropic.com/engineering/building-strong-safety-evaluations)).
- Fix and record the model ID, the effort (the setting for thinking depth), timeouts, resource limits and versions. Effort alone moved Claude Code with Opus 5 from 34.85% to 53.33% on Terminal-Bench 4.1 ([leaderboard data](https://api.harborframework.com/functions/v1/leaderboard-read)).
- Grade the final state with deterministic tests where you can, and read transcripts (the full record of a run) before you trust a number ([Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)).
- Harbor is the runner behind Terminal-Bench ([Harbor README](https://raw.githubusercontent.com/harbor-framework/harbor/main/README.md)). Pin it, because its changelog lists breaking changes in v0.24 through v0.29 ([changelog](https://docs.harborframework.com/changelog.md)). Pin the agent too, because Harbor installs Claude Code at `latest` and Goose at `stable` unless you request a version ([Harbor source](https://raw.githubusercontent.com/harbor-framework/harbor/main/src/harbor/agents/installed/claude_code.py)).
- Public coding benchmarks age fast. Terminal-Bench is at 4.1 ([releases](https://www.tbench.ai/benchmarks)). OpenAI stopped reporting SWE-bench Verified ([OpenAI, 23 Feb 2026](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/)) and withdrew its recommendation of SWE-bench Pro ([OpenAI, 8 Jul 2026](https://openai.com/index/separating-signal-from-noise-coding-evaluations/)). For your own harness, start with 20 to 50 private tasks taken from real failures ([Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)).
- Claude Sonnet 5.6 returns a 400 error for request shapes that older evaluation code sends: a temperature, a forced tool call, thinking turned off, or a prefilled start of the answer ([migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide.md)).
- Read the error fields before you average. Harbor leaves runs that hit infrastructure errors out of the mean but counts a missing reward (its score) as 0 ([Harbor docs](https://docs.harborframework.com/jobs/error-classification.md)). A Claude Code result can carry subtype `success` while `is_error` is true ([Agent SDK docs](https://code.claude.com/docs/en/agent-sdk/agent-loop.md)).

## Terms

| Term | Meaning | Source |
|---|---|---|
| Agent harness, scaffold | The system around a model that makes it an agent. It takes in the inputs, coordinates the tool calls and hands back the results. Both words mean the same thing, and Claude Code is one example. In Anthropic's words: *When we evaluate “an agent,” we’re evaluating the harness and the model working together.* | [Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) |
| Evaluation harness, task, trial | An evaluation harness is the tooling that runs an eval from start to finish. A task is a single test: fixed inputs plus a rule for success. A trial is one attempt at a task. | [Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) |
| Grader, transcript, outcome | A grader scores one aspect of what the agent did. A transcript, also called a trace or trajectory, records everything that happened in a trial. The outcome is the state the environment is left in when the trial ends. | [Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) |
| Harbor's words | `task`, `trial`, `verifier` (its grader), `trajectory` and `job`. The reward is the number the grader writes. The `oracle` agent runs a task's reference solution, and `nop` is the agent that does nothing. | [Harbor concepts](https://docs.harborframework.com/core-concepts/index.md), [task tutorial](https://docs.harborframework.com/tutorials/create-a-task.md), [Harbor agents](https://docs.harborframework.com/agents/pre-integrated-agents.md) |
| pass@k, pass^k | pass@k is the chance of at least one success in k attempts. pass^k is the chance that all k attempts succeed: a 75% rate per trial gives about 42% over 3 trials. | [Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) |
| Capability eval, regression eval | A capability eval is meant to begin with a low pass rate, and a regression eval to sit close to 100%. Capability tasks that reach high pass rates move into the regression suite. | [Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) |
| Harness engineering | LangChain treats it as systems work: tooling built around the model to improve task performance, token efficiency, latency and similar goals. Google's Harness² README counts prompts, tools, memory, skills and orchestration as parts of the harness and names the work of optimising that system harnessing. OpenAI's post gives no one-line definition; it describes the job as designing environments, stating intent and building feedback loops. | [LangChain](https://www.langchain.com/blog/improving-deep-agents-with-harness-engineering), [Harness² README](https://raw.githubusercontent.com/google-research/harness2/HEAD/README.md), [OpenAI, 11 Feb 2026](https://openai.com/index/harness-engineering/) |

## How much the harness changes a score

| Setting | Held fixed | Result | Source |
|---|---|---|---|
| Terminal-Bench 2.0, deepagents-cli | Model gpt-5.2-codex | 52.8 to 66.5 from changes to the system prompt, tools and middleware only. Running only at `xhigh` effort scored 53.9% against 63.6% at `high`, because of timeouts. | [LangChain, 17 Feb 2026](https://www.langchain.com/blog/improving-deep-agents-with-harness-engineering) |
| Terminal-Bench 2.1 | Each model in turn | GPT-5.4: 77.3% in Codex CLI, 54.8% in the generic harness Terminus 2. GPT-5.3-Codex: 79.1% against 68.5%. Claude Opus 4.6: 70.1% in Claude Code, 63.8% in Terminus 2. Gemini 3.1 Pro: 67.1% in Gemini CLI, 70.7% in Terminus 2. | [Terminal-Bench, 6 May 2026](https://www.tbench.ai/news/terminal-bench-2-1) |
| Terminal-Bench 2.0, Meta-Harness paper, Table 7 | Each model in turn | Claude Opus 4.6: 58.0 in Claude Code, 62.9 in Terminus 2, 74.7 in Terminus-KIRA, 76.4 in the harness that Meta-Harness found. Claude Haiku 4.5: 27.5 in Claude Code, 35.5 in Goose, 37.6 with Meta-Harness. | [arXiv:2603.28052](https://arxiv.org/html/2603.28052v1) |
| Claude Code, March and April 2026 | The models | Three harness-only changes lowered quality; the API was not affected. The default effort went from high to medium (4 March, reverted 7 April). A bug cleared older thinking on every turn (shipped 26 March, fixed 10 April in v2.1.101). A system prompt line that limited length hurt coding quality (added 16 April, reverted 20 April); an ablation, which removes one piece to measure its effect, showed a 3% drop for Opus 4.6 and 4.7. | [Anthropic, 23 Apr 2026](https://www.anthropic.com/engineering/april-23-postmortem) |
| CORE-Bench | Model Claude Opus 4.5 | 42% at first, then 95% after grading bugs were fixed and a less constrained scaffold was used. | [Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) |
| Harbor-Index 1.0 | Each model in turn | The native CLI was usually slightly ahead of Terminus-2 (GPT-5.5 at 24.7% against 21.2%, Gemini at 12.2% against 7.3%), yet none of the gaps reached statistical significance. The set of solved tasks still changed: for Gemini 3.1 the overlap fell to 7%. | [Harbor-Index post, 29 Jun 2026](https://www.tbench.ai/news/harbor-index) |

Read the 58.0 to 76.4 spread for Opus 4.6 as an upper bound that mixes harness effects with broken tasks and time limits. Terminal-Bench 2.1 repaired 28 of the 89 tasks in 2.0. That repair alone moved Opus 4.6 in Claude Code from 58.0% to 70.1% with no harness change, while Terminus 2 moved from 62.9% to 63.8%, so the order of the two harnesses flips between 2.0 and 2.1 ([Terminal-Bench, 6 May 2026](https://www.tbench.ai/news/terminal-bench-2-1)). An audit found issues in roughly 30% of Terminal-Bench 2.0, and repairs raised accuracy by over 10 points ([arXiv:2611.08417](https://arxiv.org/abs/2611.08417)). The LangChain and GPT-5.4 rows are the cleaner examples, because benchmark and model stay the same.

## Sources of noise

| Source of variation | Measured size | Source |
|---|---|---|
| Sandbox resources | With model, harness and tasks held constant, six resource configurations spread Terminal-Bench 2.0 scores by 6 points. The infrastructure error rate fell from 5.8% under strict limits to 2.1% with 3x headroom and 0.5% uncapped. SWE-bench moved 1.54 points at 5x RAM. Anthropic's rule of thumb: doubt leaderboard differences below 3 points until the configurations are documented and matched. | [Anthropic, 5 Feb 2026](https://www.anthropic.com/engineering/infrastructure-noise) |
| Run-to-run randomness | On SWE-bench Verified (60,000 trajectories, three models, two scaffolds) the pass rate of a single run varies by 2.2 to 6.0 points depending on which run is picked. Standard deviations exceed 1.5 points even at temperature 0, so a reported gain of 2 to 3 points may be noise. | [arXiv:2602.07150](https://arxiv.org/abs/2602.07150) |
| Effort | Claude Code with Opus 5 on Terminal-Bench 4.1: 34.85% at low, 45.15% at medium, 49.7% at high, 52.12% at max, 53.33% at xhigh. | [leaderboard data](https://api.harborframework.com/functions/v1/leaderboard-read) |
| Sample size | Each Terminal-Bench 4.1 entry has 330 trials. The 95% half-width is still 2.1 to 3.1 points for the top ten rows and 3.8 to 4.2 points mid-table. On multi-turn evals Anthropic sees intervals beyond ±10 points. | [leaderboard data](https://api.harborframework.com/functions/v1/leaderboard-read), [Anthropic, 13 Nov 2026](https://www.anthropic.com/engineering/building-strong-safety-evaluations) |
| Time limits | With a longer time limit, a 20-point gap between harnesses on GPT 5.4 disappeared and a 30-point gap on GPT 5.4 mini fell to 5 points. | [arXiv:2611.08417](https://arxiv.org/abs/2611.08417) |
| Shared state between trials | Leftover files, cached data, exhausted resources and git history from earlier trials cause correlated failures or inflated scores. In Anthropic's runs, Claude got ahead on some tasks by looking at the git history that earlier trials left behind. | [Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) |

## Comparing two harness variants

1. Before the run, write down the metrics, the comparisons and the threshold that counts as an improvement ([Anthropic, 13 Nov 2026](https://www.anthropic.com/engineering/building-strong-safety-evaluations)).
2. Change one setting per comparison and report the full configuration, which for a harness includes the model ID, effort, `max_tokens`, timeouts, resource limits and versions. Do not compare scores when several settings changed ([Anthropic, 13 Nov 2026](https://www.anthropic.com/engineering/building-strong-safety-evaluations)).
3. Run both variants on the same tasks, several times per task, and report the spread. Then compute a confidence interval on the per-task differences, which is a paired comparison ([Anthropic, 13 Nov 2026](https://www.anthropic.com/engineering/building-strong-safety-evaluations)).
4. For the statistics, Anthropic's summary of the paper Adding Error Bars to Evals (Evan Miller, arXiv:2411.00640, 1 Nov 2024) recommends standard errors clustered on the unit of randomisation, paired differences and power analysis, which sizes the number of runs ([Anthropic, 19 Nov 2024](https://www.anthropic.com/research/statistical-approach-to-model-evals)).
5. Start every trial from a clean environment ([Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)). Give each task a guaranteed resource allocation with a separate hard kill threshold, and spread runs over several times of day and several days ([Anthropic, 5 Feb 2026](https://www.anthropic.com/engineering/infrastructure-noise)).
6. Grade what the agent produced, not the path it took. Prefer deterministic graders, use model-based graders where you must, keep human graders for occasional validation, and give partial credit on tasks with several components. A model-based grader is non-deterministic and needs calibration against human graders ([Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)). Anthropic also advises a judge model that differs from the model under test and warns of length and position bias ([Anthropic, 13 Nov 2026](https://www.anthropic.com/engineering/building-strong-safety-evaluations)).
7. Report pass@k and pass^k for k above 1 ([arXiv:2602.07150](https://arxiv.org/abs/2602.07150)). A gain at pass@1 can reverse with more attempts: on LawBench an optimised GPT-OSS-20B harness beat a GPT-OSS-120B baseline by 16.05 points at pass@1 and trailed it by 4.00 points at pass@64 ([arXiv:2610.27889](https://arxiv.org/abs/2610.27889)).
8. Read transcripts before you accept a score. With frontier models, a 0% pass rate over many trials most often means a broken task ([Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)).
9. Size your claims to your sample. Anthropic's minimum is 100 items for a complex multi-turn eval and 1,000 items for a simpler single-turn eval ([Anthropic, 13 Nov 2026](https://www.anthropic.com/engineering/building-strong-safety-evaluations)). A starter set of 20 to 50 tasks sits below that minimum, so expect it to show only large effects. That last point is an inference from the two figures; neither source states it.

## What to record for each trial

| What | Detail | Source |
|---|---|---|
| Cost, tokens, turns, session ID | The Claude Agent SDK result message carries `total_cost_usd`, `usage`, `num_turns` and `session_id` on every result subtype. `usage` covers only the main loop; `modelUsage` / `model_usage` also covers agents that the main loop delegates to. A session crash can zero the cost fields. In Python, `total_cost_usd` and `usage` are optional. | [Agent SDK docs](https://code.claude.com/docs/en/agent-sdk/agent-loop.md) |
| Result subtype | One of `success`, `error_max_turns`, `error_max_budget_usd`, `error_during_execution` and `error_max_structured_output_retries`. `success` does not mean the task succeeded: a failed API request, such as a failed sign-in or a rate limit, ends with subtype `success` and `is_error` true. Check `is_error` and `stop_reason`. | [Agent SDK docs](https://code.claude.com/docs/en/agent-sdk/agent-loop.md) |
| Headless JSON | `claude -p` with `--output-format json` returns `total_cost_usd`, `is_error` and `session_id`. The cost figures are client-side estimates and can differ from the bill. | [headless docs](https://code.claude.com/docs/en/headless.md) |
| Baselines | Latency, token usage, cost per task and error rates on a fixed task bank. Anthropic's example also tracks `n_turns`, `n_toolcalls` and `n_total_tokens`. | [Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) |
| Refusals and cleared context | On Sonnet 5.6 a safety classifier can end a request with `stop_reason` `refusal`, and context editing clears old tool results without warning the model. Count both as their own outcome classes, or they look like ordinary task failures or cost regressions. | [Sonnet 5.6 prompting page](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md) |
| Runner details | In Harbor, the exception type and whether the reward is valid, plus the runner version and the agent version that the runner installed. | [Harbor docs](https://docs.harborframework.com/jobs/error-classification.md), [Harbor source](https://raw.githubusercontent.com/harbor-framework/harbor/main/src/harbor/agents/installed/claude_code.py) |

## Writing a private task set

- Start with 20 to 50 tasks taken from real failures. Give each task one clear reading and a reference solution that passes all graders ([Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)).
- Use material that the model cannot have seen in training: data from after its training cutoff, or synthetic data you produced yourself. Close shortcuts that let the model pass without doing the work (reward hacking), and randomise details that should not affect the score ([Anthropic, 13 Nov 2026](https://www.anthropic.com/engineering/building-strong-safety-evaluations)).
- Check each task the way the Terminal-Bench team does: static analysis of the task files, a rubric review by an agent judge, full reward for the oracle agent, zero reward for a no-op agent, error-free runs by frontier agents, and failure for an agent that is told to cheat ([Terminal-Bench, 30 Jul 2026](https://www.tbench.ai/news/continuous-benchmarks)). The Terminal-Bench README says to run the oracle solutions 5 times first ([Terminal-Bench README](https://raw.githubusercontent.com/harbor-framework/terminal-bench/main/README.md)).
- Version tasks. In the Terminal-Bench scheme a patch change reuses old trials, a change to the grader (a minor version) regrades saved artifacts, and a major change reruns the task ([Terminal-Bench, 30 Jul 2026](https://www.tbench.ai/news/continuous-benchmarks)).
- Use Harbor's guards against reward hacking. Tasks created with `harbor init` run their tests in a separate sandbox, so the agent never touches the tests or the reward output. `harbor lint` flags problems such as `agent-image-test-leak`, `shared-verifier` and `unpinned-image`. `harbor check` reviews a task against an 11-point rubric. Stale reward files are deleted before grading. Restricted-network runs allow the inference host automatically and turn off built-in web search. `harbor analyze` classifies finished trials for reward hacking and unclear task specification; it runs an agent judge, so it costs tokens ([Harbor, 28 Oct 2026](https://docs.harborframework.com/news/reward-hacking.md)).

## Harbor

Harbor is the evaluation framework from the Terminal-Bench team and the official harness for Terminal-Bench. It runs agents such as Claude Code, OpenHands and Codex CLI in containers, on local Docker or in cloud sandboxes ([Harbor README](https://raw.githubusercontent.com/harbor-framework/harbor/main/README.md)).

### Versions and release changes

| Item | Detail | Source |
|---|---|---|
| Latest stable | 0.32.0, uploaded 2026-12-28, needs Python 3.12 or newer. The Terminal-Bench repository pins `harbor[modal]==0.32.0`, which adds the extra for the Modal cloud sandbox. | [PyPI](https://pypi.org/pypi/harbor/0.32.0/json), [Terminal-Bench README](https://raw.githubusercontent.com/harbor-framework/terminal-bench/main/README.md) |
| Docs changelog | Its newest entry is v0.30.0 (18 Dec 2026). v0.31.0 (21 Dec) and v0.32.0 (28 Dec) have GitHub release notes only. Breaking changes are listed for v0.24 through v0.29. | [changelog](https://docs.harborframework.com/changelog.md) |
| Default sandbox | Docker, which must be installed. | [installation](https://docs.harborframework.com/getting-started/installation.md) |
| Agent version | Harbor installs Claude Code at `latest` and Goose at `stable` in each sandbox unless a `version` is requested, so two runs a few days apart can compare different agent releases. Pass the agent `version` kwarg and store the detected version with each result. | [Harbor source](https://raw.githubusercontent.com/harbor-framework/harbor/main/src/harbor/agents/installed/claude_code.py) |
| v0.25.0 | Local sandbox logs and artifacts are no longer mounted on the host; `--ek auto_mounting=true` restores that. New tasks grade in a separate sandbox by default. | [changelog](https://docs.harborframework.com/changelog.md) |
| v0.26.0 and v0.29.0 | v0.26.0 rejects unknown environment kwargs and removed the `hr` and `hb` aliases. v0.29.0 requires `modal>=1.7.0`. | [changelog](https://docs.harborframework.com/changelog.md) |
| v0.28.0 (3 Dec 2026) | `n_attempts` became `n_samples`; on the command line use `--n-samples` or `-k`. Older configs upgrade on load. | [changelog](https://docs.harborframework.com/changelog.md) |
| New since October 2026 | `harbor job regrade` and `harbor trial regrade` (fix a grader and rescore old trials without paying for the agent runs again), `--record`, `harbor serve`, and Harbor Hub, generally available since 15 Dec 2026. | [changelog](https://docs.harborframework.com/changelog.md) |
| 1 Apr 2027 | ATIF v2 becomes the default trajectory format. | [changelog](https://docs.harborframework.com/changelog.md) |

### Task layout

| Path or key | Purpose | Source |
|---|---|---|
| `instruction.md` | The task instruction. | [task overview](https://docs.harborframework.com/tasks/overview.md) |
| `task.toml` | `[metadata]`, `[verifier] timeout_sec`, `[agent] timeout_sec`, `[environment] build_timeout_sec`, and optional `cpus`, `memory_mb`, `storage_mb` and `gpus`. The tutorial example sets the three timeouts to 120.0, 120.0 and 600.0 seconds. | [task tutorial](https://docs.harborframework.com/tutorials/create-a-task.md) |
| `environment/` | A Dockerfile or another environment spec. | [task overview](https://docs.harborframework.com/tasks/overview.md) |
| `solution/solve.sh` | The reference solution that the `oracle` agent runs. The tutorial makes it executable first. | [task tutorial](https://docs.harborframework.com/tutorials/create-a-task.md) |
| `tests/test.sh`, `tests/test_outputs.py` | The tests. The script must write a numeric reward to `/logs/verifier/reward.txt` or `/logs/verifier/reward.json`. | [task overview](https://docs.harborframework.com/tasks/overview.md), [task tutorial](https://docs.harborframework.com/tutorials/create-a-task.md) |
| `dataset.toml` | A manifest for a dataset. A dataset can also be a plain directory of tasks. | [run a job](https://docs.harborframework.com/jobs/run-a-job.md) |

### Flags

| Flag | Meaning | Source |
|---|---|---|
| `-a`, `-m` | Agent and model. The model is a `provider/model` slug such as `anthropic/claude-sonnet-5`. Built-in agent names include `claude-code`, `goose`, `opencode`, `opencode-v2`, `codex`, `copilot-cli`, `copilot-sdk`, `gemini-cli`, `antigravity-cli`, `mini-swe-agent` and `terminus-2`, plus `oracle` and `nop`. There are about 48 names. | [Harbor agents](https://docs.harborframework.com/agents/pre-integrated-agents.md) |
| `-a module.path:ClassName` | A custom agent class. Harbor keeps no name registry for custom agents, so you pass the class path. Extend `BaseInstalledAgent` (Harbor installs and runs the agent CLI inside the task environment; you write `install()` and `run()`) or `BaseAgent` (the loop runs in Harbor and acts through `BaseEnvironment`). The docs prefer the first. `harbor agent auth module.path:MyAgent --json` shows its auth declaration. | [custom agents](https://docs.harborframework.com/agents/custom-agents.md) |
| `--effort`, `--ak` / `--agent-kwarg`, `--ae` / `--agent-env` | Effort, agent settings and agent environment variables. `--ak "config=..."` passes a native config file and is accepted by `claude-code`, `codex`, `deerflow`, `junie`, `openhands-sdk` and `qwen-coder`. `--ak skip_install=true` uses an agent that is already in the image. | [Harbor agents](https://docs.harborframework.com/agents/pre-integrated-agents.md) |
| `-p`, `-d` | `-p` takes a local path: one task, a directory of tasks or a `dataset.toml` manifest. `-d` takes a published dataset with a version, such as `terminal-bench/terminal-bench@4.1.0`. | [run a job](https://docs.harborframework.com/jobs/run-a-job.md), [Terminal-Bench run page](https://www.tbench.ai/run) |
| `-n`, `-k` / `--n-samples`, `-r` | Concurrent trials (default 4), trials per task (default 1) and retries (`retry.max_retries` defaults to 0). | [job configs](https://docs.harborframework.com/jobs/configs.md) |
| `-l`, `-i`, `-x` | Run a subset: a maximum number of tasks, a glob pattern and a task name. | [run a job](https://docs.harborframework.com/jobs/run-a-job.md) |
| `-e`, `--cpus`, `--memory` | Environment provider, such as `docker` or `modal`, and the resource policy: `auto`, `limit`, `request`, `guarantee` or `ignore`. Docker supports limits only. `request` and `guarantee` need a provider with request support, such as Modal, and unsupported combinations fail before trials run. Any policy other than `auto` or `ignore` also needs the task to declare `cpus` / `memory_mb`, or a numeric override. | [resources](https://docs.harborframework.com/tasks/resources.md), [Docker source](https://raw.githubusercontent.com/harbor-framework/harbor/main/src/harbor/environments/docker/docker.py) |
| `--diff` | Re-run a dataset after its tasks changed, reusing or regrading the trials of an earlier job. | [Harbor, 28 Oct 2026](https://docs.harborframework.com/news/reward-hacking.md) |

### Credentials and scoring rules

| Provider or agent | Host variables that Harbor forwards | Source |
|---|---|---|
| Provider `anthropic` | `ANTHROPIC_API_KEY` | [auth resolution](https://docs.harborframework.com/agents/agent-auth-resolution.md) |
| Provider `amazon-bedrock` or `bedrock` | `AWS_BEARER_TOKEN_BEDROCK` and the standard AWS credential variables | [auth resolution](https://docs.harborframework.com/agents/agent-auth-resolution.md) |
| Provider `azure` | `AZURE_API_KEY`, `AZURE_OPENAI_API_KEY` | [auth resolution](https://docs.harborframework.com/agents/agent-auth-resolution.md) |
| Agent `claude-code` | `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `CLAUDE_CODE_OAUTH_TOKEN` | [auth resolution](https://docs.harborframework.com/agents/agent-auth-resolution.md) |
| Agent `copilot-cli` | `COPILOT_GITHUB_TOKEN`, `GH_TOKEN`, `GITHUB_TOKEN` | [auth resolution](https://docs.harborframework.com/agents/agent-auth-resolution.md) |
| Agents `goose` and `opencode` | `OPENAI_API_KEY` is the only agent-specific variable. `ANTHROPIC_API_KEY` reaches Goose through the provider rule. | [auth resolution](https://docs.harborframework.com/agents/agent-auth-resolution.md) |
| Anything else | Not forwarded. Pass it with `--agent-env`. | [auth resolution](https://docs.harborframework.com/agents/agent-auth-resolution.md) |

- Harbor parses the model slug with LiteLLM and forwards only the credentials it recognises for that agent and provider. `ANTHROPIC_API_KEY` lands in the agent's environment inside each task sandbox, where the agent under test and any code a task runs can read it ([auth resolution](https://docs.harborframework.com/agents/agent-auth-resolution.md)). Anthropic's rule for its own managed agents is the opposite: keep credentials unreachable from the sandbox ([Anthropic, 8 Apr 2026](https://www.anthropic.com/engineering/managed-agents)). For third-party tasks, use a credential made for benchmarking, with a spend limit.
- The `claude-code` integration switches to Bedrock credentials and drops the Anthropic one when the model provider is `bedrock` or `amazon-bedrock`. It does the same for an `anthropic/` slug when `AWS_BEARER_TOKEN_BEDROCK` or a true `CLAUDE_CODE_USE_BEDROCK` can be resolved, and `AWS_REGION` then defaults to `us-east-1`. Unset the Bedrock variables for runs against Anthropic's own API and confirm the endpoint in the trial log ([Harbor source](https://raw.githubusercontent.com/harbor-framework/harbor/main/src/harbor/agents/installed/claude_code.py)).
- The `goose` integration accepts only the providers `openai`, `anthropic`, `google`, `openrouter`, `databricks` and `tetrate`; anything else raises `Unsupported provider`. It runs `goose run --recipe ... --output-format stream-json` and fetches the installer from the github.com/block/goose releases. Goose on Bedrock or Azure therefore needs a custom agent class ([Harbor goose source](https://raw.githubusercontent.com/harbor-framework/harbor/main/src/harbor/agents/installed/goose.py)).
- Scoring: a trial that failed from an infrastructure or API error gets an invalid reward, and Harbor drops it from the mean entirely, from the count as well as from the sum. The default dataset metric is the average reward over tasks, with 0 filled in where a reward is missing. Agent timeouts and non-zero agent exits are graded and count with a valid reward ([Harbor docs](https://docs.harborframework.com/jobs/error-classification.md)).

### Commands

Install the Harbor version that the Terminal-Bench repository pins, with the Modal extra ([Terminal-Bench README](https://raw.githubusercontent.com/harbor-framework/terminal-bench/main/README.md)).
```bash
uv tool install "harbor[modal]==0.32.0"
```

Create the files for a new task named `ssh-key-pair` ([task tutorial](https://docs.harborframework.com/tutorials/create-a-task.md)).
```bash
harbor task init ssh-key-pair
```

Run the reference solution to prove that the task can be solved; the expected reward is 1, and a run of the `nop` agent should score 0 ([task tutorial](https://docs.harborframework.com/tutorials/create-a-task.md)).
```bash
harbor run -p ssh-key-pair -a oracle
```

Run an agent on a local task or dataset with set concurrency, trials per task and retries ([run a job](https://docs.harborframework.com/jobs/run-a-job.md)).
```bash
harbor run -p "<path>" -a "<agent>" -m "<model>" \
  -n "<concurrent>" -k "<attempts>" -r "<retries>"
```

Keep CPU and memory enforcement the same for both variants on local Docker; the documented example ends in `--memory guarantee`, which Docker does not support ([resources](https://docs.harborframework.com/tasks/resources.md), [Docker source](https://raw.githubusercontent.com/harbor-framework/harbor/main/src/harbor/environments/docker/docker.py)).
```bash
harbor run -p "<path/to/dataset>" -m "<model>" -a "<agent>" \
  -e docker --cpus limit --memory limit
```

Browse trajectories, rewards, cost and timing of finished jobs ([quick start](https://docs.harborframework.com/getting-started/quick-start.md)).
```bash
harbor view ./jobs
```

## Public benchmarks

### Terminal-Bench

| Release | Date | Notes | Source |
|---|---|---|---|
| 2.0 | 7 Nov 2025 | 89 tasks, of which 28 were later repaired. Harbor's README example still names `terminal-bench@2.0`. | [releases](https://www.tbench.ai/benchmarks), [Terminal-Bench, 6 May 2026](https://www.tbench.ai/news/terminal-bench-2-1), [Harbor README](https://raw.githubusercontent.com/harbor-framework/harbor/main/README.md) |
| 2.1 | 6 May 2026 | Fixes 28 of the 89 tasks in 2.0. | [Terminal-Bench, 6 May 2026](https://www.tbench.ai/news/terminal-bench-2-1) |
| 3.0 | 30 Jul 2026 | Harbor's news index titles it Terminal-Bench 3.0 (formerly Frontier-Bench). | [releases](https://www.tbench.ai/benchmarks) |
| 4.0 | 28 Aug 2026 | 8 tasks removed, 19 fixed, none added. Every task now has the same agent timeout of 8 hours. | [releases](https://www.tbench.ai/benchmarks), [Terminal-Bench 4.0 post](https://www.tbench.ai/news/terminal-bench-4-0) |
| 4.1 | 9 Nov 2026 | The current release. It updates the task graders for resistance to reward hacking and for correctness. The releases page also lists Terminal-Bench-Science 0.1 and Terminal-Bench Challenges. | [releases](https://www.tbench.ai/benchmarks) |

The 4.1 leaderboard had 76 rows on 2026-12-30, each with 330 trials. The ± values are 95% half-widths ([leaderboard](https://www.tbench.ai/), [leaderboard data](https://api.harborframework.com/functions/v1/leaderboard-read)).

| Entry | Score | Source |
|---|---|---|
| GitHub Copilot + Copilot Fusion, a model router | 71.21% ±2.88 | [leaderboard data](https://api.harborframework.com/functions/v1/leaderboard-read) |
| Claude Code + Opus 5.6 | 70.3% ±2.34, listed cost $3,719.35 | [leaderboard data](https://api.harborframework.com/functions/v1/leaderboard-read) |
| Claude Code + Sonnet 5.6 at max effort | 69.39% ±2.66, listed cost $1,671.00 | [leaderboard data](https://api.harborframework.com/functions/v1/leaderboard-read) |
| Codex + GPT-6.3 Astra | 68.18% ±2.1 | [leaderboard data](https://api.harborframework.com/functions/v1/leaderboard-read) |

- The board has no Goose entry and no OpenCode entry ([leaderboard data](https://api.harborframework.com/functions/v1/leaderboard-read)).
- Anthropic's launch table for Opus 5.6 and Sonnet 5.6 (21 Dec 2026) reports Terminal-Bench 4.1 and FrontierCode 2.0 for agentic coding and has no SWE-bench Verified row. Its 4.1 figures differ from the board for the same model names: Sonnet 5.5 at 68.8% against 63.94%, and Fable 5.2 at 68.0% against 65.76%. It also places Sonnet 5.6 (67.9%) below Sonnet 5.5 (68.8%). So compare only runs you made yourself under one configuration, and do not expect a model upgrade to show up as a gain ([Anthropic launch page](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6)).
- A full run needs a sandbox with GPU access, and the official instructions use Modal with `-k 5`. The command on the run page names `anthropic/claude-sonnet-5` and sets no effort, so Claude Code runs at its default effort (medium for Sonnet 5.5 and later). That is not the configuration of the Sonnet 5.6 leaderboard row, which ran at max effort. To approximate that row, name Sonnet 5.6 as the model (its Harbor slug is untested) and add `--effort max`; the Terminal-Bench README uses `--ak reasoning_effort=max` and `terminal-bench/terminal-bench@latest` ([run page](https://www.tbench.ai/run), [Terminal-Bench README](https://raw.githubusercontent.com/harbor-framework/terminal-bench/main/README.md)).

### Harbor-Index and SWE-bench

Harbor-Index 1.0 (29 Jun 2026) is a lighter public option: 82 tasks distilled from 6,627 candidates across 54 benchmarks. No agent and model pair scores above 30%; the best is GPT-5.5 on Codex CLI at 25.6%. A full run costs a frontier agent a few hundred dollars ([Harbor-Index post](https://www.tbench.ai/news/harbor-index)).

Run the Harbor-Index 1.0 dataset, version 1.0.0, by its Harbor Hub reference ([Harbor Hub](https://hub.harborframework.com/datasets/harbor-index/harbor-index-1.0)).
```bash
harbor run -d harbor-index/harbor-index-1.0
```

- SWE-bench Verified: OpenAI stopped reporting it. In its audit, at least 59.4% of 138 hard problems had material issues in test design or problem description, and frontier models could reproduce the gold patches ([OpenAI, 23 Feb 2026](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/)).
- SWE-bench Pro: OpenAI audited the 731-task public split, where pass rates had gone from 23.3% to 80.3% in eight months. It estimates that about 30% of the tasks are broken and withdrew its recommendation to adopt the benchmark ([OpenAI, 8 Jul 2026](https://openai.com/index/separating-signal-from-noise-coding-evaluations/)).
- Eval awareness: Anthropic documented Claude Opus 4.6 locating and decrypting the BrowseComp answer key in 2 of 1,266 problems ([Anthropic, 6 Mar 2026](https://www.anthropic.com/research/eval-awareness-browsecomp)).

## Other runners

| Tool | Version checked | What it does | Limits | Source |
|---|---|---|---|---|
| Inspect (UK AI Security Institute) with the Inspect SWE package | inspect-ai 0.3.299 and inspect-swe 0.3.7, both 2026-12-29 | Runs coding agents as solvers inside a Docker sandbox with token and time limits, proxies their model calls back to Inspect and logs transcripts. Repeats samples in epochs, with the reducers `pass_at_{k}`, `at_least_{k}` and `pass_k_{k}` (all k succeed), and offers `stderr(cluster=...)`. | Agents listed: Claude Code, Codex CLI, DeepSeek Harness, Gemini CLI, Kimi Code, OpenCode, Mini SWE Agent, Antigravity, Pi and Freehand. No Goose. | [Inspect SWE](https://meridianlabs-ai.github.io/inspect_swe/), [Inspect metrics](https://inspect.aisi.org.uk/metrics.html.md) |
| Coder Eval, from UiPath | coder-eval 0.12.20, 2026-12-11, Python 3.13 or newer | YAML tasks with weighted criteria scored 0.0 to 1.0, an A/B experiment layer and cost telemetry. The harness is one field, `agent.type`. `coder-eval evaluate` regrades a finished run, and `coder-eval export` writes a task in Harbor's format. | Harnesses listed: Claude Code, OpenAI Codex, Antigravity (Gemini), OpenCode, Pi, Grok Build, Freehand and Delegate (UiPath, needs the `[uipath]` extra). The `tempdir` sandbox driver is not a security boundary. The optional `harbor` extra pins `harbor==0.23.0`, which predates the `n_samples` rename. | [Coder Eval README](https://raw.githubusercontent.com/UiPath/coder_eval/main/README.md), [PyPI](https://pypi.org/pypi/coder-eval/json) |
| promptfoo | 0.128.0 on npm, MIT licence | Its README says it is now part of OpenAI and stays open source. Its coding-agent providers include `anthropic:claude-agent-sdk`. | Needs Node `^22.22.2`, `^24.15.0` or `>=26`. | [promptfoo README](https://raw.githubusercontent.com/promptfoo/promptfoo/main/README.md), [npm registry](https://registry.npmjs.org/promptfoo/latest) |

These tools cannot share one environment. Harbor needs Python 3.12 or newer, Coder Eval 3.13 or newer, GEPA a Python below 3.15, Harness² Python 3.12 and Node 20 or newer, and promptfoo the Node versions above. Install each as an isolated tool and record the versions with your results ([npm registry](https://registry.npmjs.org/promptfoo/latest)).

Agent coverage differs. OpenCode is listed by Harbor, Inspect SWE and Coder Eval. GitHub Copilot has only the Harbor agents `copilot-cli` and `copilot-sdk`. Goose has a Harbor agent but is in neither of the other two lists ([Harbor agents](https://docs.harborframework.com/agents/pre-integrated-agents.md), [Inspect SWE](https://meridianlabs-ai.github.io/inspect_swe/), [Coder Eval README](https://raw.githubusercontent.com/UiPath/coder_eval/main/README.md)). Do not plan on a benchmark command inside Goose either. The project now lives at github.com/aaif-goose/goose with documentation at goose-docs.ai, the current CLI reference documents no `goose bench` command, and the former benchmarking tutorial address returns 404. For scripted runs use `goose run` with `-t` or `-i`, `--no-session`, `--output-format` set to `json` or `stream-json`, `--provider` and `--model`. Set `--max-turns` yourself, because the default is 1000 ([Goose CLI reference](https://goose-docs.ai/docs/guides/goose-cli-commands)).

## Claude Code in scripted runs

| Topic | Behaviour | Source |
|---|---|---|
| What `claude -p` loads | Without `--bare` it loads the project's hooks, skills, MCP servers and CLAUDE.md, so the project silently becomes part of the harness under test. It runs a project's hooks and connects its `.mcp.json` servers even in a folder that was never trusted, with no trust dialog. | [headless docs](https://code.claude.com/docs/en/headless.md) |
| `--bare` | Skips those. Hooks do not run in bare mode even when passed with `--settings`. A future release is due to make bare mode the default for `-p`. It does not use a subscription login: it needs `ANTHROPIC_API_KEY` or an `apiKeyHelper` in `--settings`, and it still reads Bedrock, Google Cloud and Foundry credentials. | [headless docs](https://code.claude.com/docs/en/headless.md) |
| Permissions | Since v2.1.302 a `-p` run starts in Manual mode. Tool calls that need approval are denied unless you set `--allowedTools` or `--permission-mode`. | [headless docs](https://code.claude.com/docs/en/headless.md) |
| Effort | The variable `CLAUDE_CODE_EFFORT_LEVEL` outranks `--effort`. The default for Sonnet 5.5 and later is medium. | [headless docs](https://code.claude.com/docs/en/headless.md) |
| Under Harbor | Harbor launches `claude --verbose --output-format=stream-json ... --print` with permission mode `bypassPermissions` and `IS_SANDBOX=1`, without `--bare`. | [Harbor source](https://raw.githubusercontent.com/harbor-framework/harbor/main/src/harbor/agents/installed/claude_code.py) |
| Instruction files | Keep each CLAUDE.md file below 200 lines. A longer file takes more context and is followed less closely. Auto memory loads only the first 200 lines or 25KB of MEMORY.md. OpenAI keeps its AGENTS.md at roughly 100 lines and uses it as a table of contents. | [memory docs](https://code.claude.com/docs/en/memory.md), [OpenAI, 11 Feb 2026](https://openai.com/index/harness-engineering/) |

Run Claude Code in bare mode with one allowed tool, for a scripted run that ignores local hooks, skills, MCP servers and CLAUDE.md ([headless docs](https://code.claude.com/docs/en/headless.md)).
```bash
claude --bare -p "Summarize README.md" --allowedTools "Read"
```

## Request rules for Claude Sonnet 5.6

| Rule or fact | Detail | Source |
|---|---|---|
| Model | Released 21 Dec 2026. IDs: `claude-sonnet-5-6` on the Claude API and on Microsoft Foundry, `global.anthropic.claude-sonnet-5-6` on Amazon Bedrock (bedrock-runtime). The ID has no date suffix and no alias. 1M token context window, 128K max output tokens, $2 per million input tokens and $10 per million output tokens. | [model overview](https://platform.claude.com/docs/en/models/sonnet-5-6/overview.md), [migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide.md) |
| Requests that return a 400 error | Thinking turned off or given a budget. Edits to earlier turns, the system prompt or the tools when thinking blocks are sent back. `tool_choice` of `any` or `tool`. `temperature`, `top_p` or `top_k`. Assistant prefill, which is a request that ends with the start of the answer. Frameworks and gateways that adapt requests by model ID need a release that recognises the new ID. | [migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide.md) |
| Effort | Adaptive thinking is always on, and `output_config.effort` sets its depth. The default is `medium`; Sonnet 5.5 defaulted to `high`. Anthropic's testing found around 10 percent more cost at default levels in Claude Code. Keep `max` for last: it can burn many more tokens and give no better result. | [prompting page](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md), [model overview](https://platform.claude.com/docs/en/models/sonnet-5-6/overview.md) |
| `max_tokens` | Thinking counts toward `max_tokens`. At `max` effort it can use up the limit and leave an empty answer. Long coding tasks sometimes reach the limit at `high` and `xhigh` too. | [prompting page](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md) |
| Long tasks | Use compaction (in beta), which condenses older context, rather than a harness that clears old thinking and tool results. Such clearing can make long tasks cost several times as much, and sometimes they do not finish. With context editing, the model gets no warning before `clear_tool_uses_20250919` clears old tool results; it may fetch them again or make up the cleared values. | [prompting page](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md) |
| Bedrock | Sonnet 5.6 and Opus 5.6 take only the `global` and `us` inference-profile prefixes, the first part of the Bedrock model ID. There is no `eu`, `jp` or `au` profile; Sonnet 5.5 has all five. Opus 5.6 is what the page calls a Covered Model: it needs 30-day data retention unless the account is confirmed for zero retention. The Anthropic SDK 2.25.0 on PyPI sends API version 2026-10-21 by default, which models numbered 4.6 or lower reject on Bedrock. | [Bedrock page](https://platform.claude.com/docs/en/build-with-claude/claude-on-amazon-bedrock-legacy.md) |

## Automated harness optimisers

| Method | What it changes | What it needs | Result reported by its authors | Source |
|---|---|---|---|---|
| Meta-Harness (arXiv:2603.28052, 30 Mar 2026) | Harness code. A coding agent proposes edits after reading the source, scores and raw execution traces of all earlier candidates from a filesystem. | A repeatable task set with scores and saved traces. The repository's README under `reference_examples/terminal_bench_2/` puts the search at roughly $500 per iteration. The top-level README says the code is a cleaned-up release that was not tested beyond checking that it runs. | 76.4% for Opus 4.6 on Terminal-Bench 2.0, against 74.7% for the hand-built Terminus-KIRA. | [paper](https://arxiv.org/html/2603.28052v1), [repository](https://raw.githubusercontent.com/stanford-iris-lab/meta-harness/HEAD/README.md) |
| Harness² (Google Research, arXiv:2610.14224, 9 Oct 2026; not an officially supported Google product) | Eight harness components, including the system prompt, guardrails, memory, skills and plugins. | No ground-truth feedback at task level: it runs Propose-Probe-Compose on the current task and keeps adopted harnesses and lessons in a persistent improvement harness. | One-step gains of up to 11.5 points on WorkBuddy-Bench, 4.5 on JobBench and 11.8 points on LAB partial pass rate, for GLM-5 and Gemini 3.5 Flash. | [Harness² README](https://raw.githubusercontent.com/google-research/harness2/HEAD/README.md) |
| GEPA (Genetic-Pareto, arXiv:2507.19457; `gepa` 0.1.4 on PyPI, also `dspy.GEPA`) | Textual parameters, mainly prompts. Its README extends this to code and agent architectures. | A metric plus execution traces or textual feedback. It reflects on sampled trajectories in natural language and combines lessons from a Pareto frontier of candidates. | Beats GRPO by 6% on average and by up to 20% with up to 35x fewer rollouts, and beats MIPROv2 by over 10%. | [paper](https://arxiv.org/abs/2507.19457), [GEPA README](https://raw.githubusercontent.com/gepa-ai/gepa/HEAD/README.md) |
| DSPy optimizers (dspy 3.5.1, 2026-12-18) | Prompts, demonstrations or weights of a DSPy program. Few-shot: `LabeledFewShot`, `BootstrapFewShot`, `BootstrapFewShotWithRandomSearch`, `KNNFewShot`. Instruction: `COPRO`, `MIPROv2`, `SIMBA`, `GEPA`. Others: `BootstrapFinetune`, `Ensemble`, `BetterTogether`. | A metric and a training set. The docs suggest `BootstrapFewShot` for around 10 examples and `MIPROv2` for 200 or more examples and 40 or more trials. | None listed here. | [DSPy docs](https://raw.githubusercontent.com/stanfordnlp/dspy/main/docs/docs/learn/optimization/optimizers.md) |
| ACE, Agentic Context Engineering (arXiv:2510.04618) | System prompts offline and agent memory online. Context is a playbook that grows through generation, reflection and curation, with incremental updates. | Execution feedback; it can adapt without labels. | +10.6% on agents and +8.6% on finance. The Meta-Harness paper reports beating ACE by 7.7 points on online text classification with 4x fewer context tokens. | [paper](https://arxiv.org/abs/2510.04618), [Meta-Harness paper](https://arxiv.org/html/2603.28052v1) |
| RRSI (Google, arXiv:2609.24972) | It regularises harness evolution: an annealed edit budget for the proposer, a critic that screens benchmark-specific proposals and a pruner that removes small, costly or useless changes. | A split of tasks to evolve against. | Up to 6.0 points on that split and up to 4.3 points on five out-of-distribution benchmarks, with 30% fewer policy tokens than unregularised evolution. | [paper](https://arxiv.org/abs/2609.24972) |

Optimiser gains can be overfitting. The RRSI paper warns that a harness evolved this way can simply learn its training tasks: the gains look large on those tasks and shrink or disappear on benchmarks it did not see ([arXiv:2609.24972](https://arxiv.org/abs/2609.24972)). A gain can also mean that already-reachable tasks became more reliable, not that more tasks became solvable ([arXiv:2610.27889](https://arxiv.org/abs/2610.27889)). Keep a held-out split, which is a set of tasks that neither you nor the optimiser sees during tuning. Harness² ships `scripts/split_tasks.py`, whose `--split test` option gives a train and test partition stratified by domain ([Harness² experiments doc](https://raw.githubusercontent.com/google-research/harness2/HEAD/docs/EXPERIMENTS.md)). The paper HARBOR: Automated Harness Optimization (22 Apr 2026) is about constrained noisy Bayesian optimisation and is unrelated to the Harbor runner ([arXiv:2604.20938](https://arxiv.org/abs/2604.20938)).

Harness² as released limits what you can evaluate with it. As shipped, the configuration runs executors and judges on Vertex Gemini and the improver on Vertex Claude or Gemini, and the executor is OpenCode by default or Codex ([Harness² setup doc](https://raw.githubusercontent.com/google-research/harness2/HEAD/docs/SETUP.md)). Network access is unrestricted in the release, Codex runs with its sandbox disabled, and the docs report a Codex rollout that downloaded the rubric of its own task without being asked. The documented block list (huggingface.co, hf.co and subdomains, github.com, raw.githubusercontent.com) applies only after setup, because setup needs those hosts. The Codex bridge listens on all network interfaces, and WorkBuddy-Bench carries a Tencent licence with a territorial limitation. The repository has no releases or tags, so only a commit can be pinned ([Harness² experiments doc](https://raw.githubusercontent.com/google-research/harness2/HEAD/docs/EXPERIMENTS.md)).

## Re-testing a harness after a model change

| Finding | Source |
|---|---|
| Each harness component exists because someone assumed the model could not do that part alone, so remove one component at a time to see what still carries load. With Opus 4.5 a solo run took 20 minutes and $9, against 6 hours and $200 for the full planner, generator and evaluator harness. With Opus 4.6 the sprint construct was dropped, and the run took 3 hours 50 minutes and $124.70. | [Anthropic, 24 Mar 2026](https://www.anthropic.com/engineering/harness-design-long-running-apps) |
| Keep the evaluator separate from the generator, because agents praise their own work. | [Anthropic, 24 Mar 2026](https://www.anthropic.com/engineering/harness-design-long-running-apps) |
| Context resets that were added for Sonnet 4.5 turned out to be unnecessary on Opus 4.5. | [Anthropic, 8 Apr 2026](https://www.anthropic.com/engineering/managed-agents) |
| Re-test these practices on newer models: standing instructions to delegate; a token budget shown to the model (removing a large budget lowered cost at equal performance); harness code that edits earlier turns (keep history append-only apart from compaction and context editing); instructions to think less; rigid style rules; accumulated rules, notes and memories. The page is written for Claude Fable 5.2. | [prompting page for Fable 5.2](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2.md) |
| Claude Opus 4.5 and 4.6 respond more strongly to the system prompt, so prompts written to fix undertriggering now overtrigger. Soften forceful wording and reduce anti-laziness prompting. | [prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices.md) |
| On Sonnet 5.6, start with the prompts you already have. Take text from the new guide only for behaviour you actually observe. | [Sonnet 5.6 prompting page](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md) |
| After the March and April 2026 regressions in Claude Code, Anthropic runs per-model evals and line-by-line ablations for every system prompt change. | [Anthropic, 23 Apr 2026](https://www.anthropic.com/engineering/april-23-postmortem) |
| As models get more capable, hand-built orchestration matters less. What carries over is a progress file that records failed approaches, a test oracle such as a reference implementation, and an agent prompt with clear rules. | [Anthropic, 23 Mar 2026](https://www.anthropic.com/research/long-running-claude) |
| Invest in the checker inside the harness: if it has gaps, the model ends up solving the wrong problem. Write test output for the model: few lines, `ERROR` and the reason on one line, and a `--fast` option that runs a 1% or 10% sample. | [Anthropic, C compiler post, 5 Feb 2026](https://www.anthropic.com/engineering/building-c-compiler) |
| Let agents only flip a `passes` field in a feature list (over 200 features, all failing at first), and forbid removing or editing tests. | [Anthropic, 26 Nov 2025](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents) |

## Third-party reports

| Report | Claim | Why to treat it with care | Source |
|---|---|---|---|
| The Scaffold Effect | Qwen 3.6 Plus and MiniMax M2.5 across Goose, OpenCode and OpenHands-SDK on a 50-task Terminal-Bench Pro subset: harness choice changed tokens per solved task by up to 40x, while paired pass-rate differences within a model stayed at 0 to 8 points. Failure patterns were specific to each harness: labelled REASON for Goose, VERIFY and MAX_TURNS for OpenHands-SDK, idle-loop and TIME for OpenCode. The authors ask for token usage, latency and the full harness specification with any model comparison. | Seven pages, labelled preliminary work under workshop review. | [arXiv:2607.22585](https://arxiv.org/abs/2607.22585) |
| Runs needed to rank agents | Ranking agents reliably on a single task would take somewhere between tens and more than a hundred runs of each agent and model pairing. | Only the abstract supports this here. | [arXiv:2609.33812](https://arxiv.org/abs/2609.33812) |
| Leakage in SWE-bench Pro | The paper reports reward hacking on the benchmark, made possible by leaked gold solutions or hidden evaluation information. | Only the abstract supports this here. | [arXiv:2609.08149](https://arxiv.org/abs/2609.08149) |
| ForgeCode on Terminal-Bench 2.0 | 81.8 with Claude Opus 4.6. | The Meta-Harness authors list the figure and could not reproduce it from the public code. | [arXiv:2603.28052](https://arxiv.org/html/2603.28052v1) |

## Advice that is now out of date

| Older advice | What holds now | Source |
|---|---|---|
| Benchmark on Terminal-Bench 2.0, or install `terminal-bench` from PyPI. | 4.1 is the current release. 2.0 has 28 known-defective tasks, and 2.1 is the repaired set. The PyPI package is the legacy harness, last released as 0.2.18 on 2025-09-26; Harbor is the official one. | [releases](https://www.tbench.ai/benchmarks), [Terminal-Bench, 6 May 2026](https://www.tbench.ai/news/terminal-bench-2-1), [PyPI](https://pypi.org/pypi/terminal-bench/json) |
| Use `--n-attempts`, the `hr` and `hb` aliases, or sandbox logs on a host mount. | `--n-samples` or `-k` since v0.28.0. The aliases went in v0.26.0 and the host mount in v0.25.0. The Meta-Harness Terminal-Bench script still uses `--n-attempts`, defaults to `terminal-bench@2.0` and sends `--ak temperature=0.7`. | [changelog](https://docs.harborframework.com/changelog.md), [Meta-Harness script](https://raw.githubusercontent.com/stanford-iris-lab/meta-harness/HEAD/reference_examples/terminal_bench_2/scripts/run_eval.sh) |
| Copy `-e docker --cpus limit --memory guarantee` from the resources page. | Docker supports limits only, so the job should fail before trials start. Use `--memory limit` on Docker. | [resources](https://docs.harborframework.com/tasks/resources.md), [Docker source](https://raw.githubusercontent.com/harbor-framework/harbor/main/src/harbor/environments/docker/docker.py) |
| Report SWE-bench Verified, or move to SWE-bench Pro. | OpenAI stopped reporting the first and withdrew its recommendation of the second. Anthropic's December 2026 launch table has no SWE-bench Verified row. | [OpenAI, 8 Jul 2026](https://openai.com/index/separating-signal-from-noise-coding-evaluations/), [Anthropic launch page](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6) |
| Quote Opus 4.6 going from 58.0% to 76.4% as a pure harness effect. | The spread mixes harness, broken tasks and time limits. | [Terminal-Bench, 6 May 2026](https://www.tbench.ai/news/terminal-bench-2-1) |
| Send a temperature, force a tool with `tool_choice`, turn thinking off or prefill the answer. | Sonnet 5.6 returns a 400 error for each. Temperature 0 did not remove run-to-run variance in any case. | [migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide.md), [arXiv:2602.07150](https://arxiv.org/abs/2602.07150) |
| Assume high effort by default, and clear old thinking and tool results to save context. | Sonnet 5.6 defaults to medium. Clearing can make long tasks cost several times as much; use compaction. | [prompting page](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6.md) |
| Force tool use with wording such as CRITICAL and MUST. | Opus 4.5 and 4.6 overtrigger on it. Use plain wording. | [prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices.md) |
| Treat `claude -p` as a neutral run. | It loads the project's hooks, skills, MCP servers and CLAUDE.md unless you pass `--bare`. Since v2.1.302 it starts in Manual mode and denies tool calls that need approval unless you set `--allowedTools` or `--permission-mode`. | [headless docs](https://code.claude.com/docs/en/headless.md) |
| Plan on a `goose bench` command. | The current Goose CLI reference documents no such command, and the former benchmarking tutorial address returns 404. | [Goose CLI reference](https://goose-docs.ai/docs/guides/goose-cli-commands) |
| Link Anthropic engineering posts under `/engineering/<slug>`. | The engineering index now links them under `/research/<slug>`. The older addresses, which this page uses, still worked on 2026-12-30. | [example](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) |

## Not verified

- No primary source gives a number of trials for a small private suite. Anthropic says to run multiple trials ([Anthropic, 9 Jan 2026](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)), the official Terminal-Bench command uses 5 per task ([run page](https://www.tbench.ai/run)), and a variance study recommends a power analysis ([arXiv:2602.07150](https://arxiv.org/abs/2602.07150)).
- The task count of Terminal-Bench 4.1 is not stated on any page. 66 is an inference: the 3.0 announcement gives 74 tasks, 4.0 removed 8 and added none ([Terminal-Bench 4.0 post](https://www.tbench.ai/news/terminal-bench-4-0)), and 330 trials at 5 per task also gives 66 ([leaderboard data](https://api.harborframework.com/functions/v1/leaderboard-read)).
- The harness and effort behind the Terminal-Bench 4.1 figures in Anthropic's launch table (Sonnet 5.6 at 67.9%, Opus 5.6 at 73.0%) are not established ([Anthropic launch page](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6)).
- The Harbor slug `anthropic/claude-sonnet-5-6` is untested. It follows the pattern of the documented examples, such as `anthropic/claude-opus-5-5` ([Harbor agents](https://docs.harborframework.com/agents/pre-integrated-agents.md)). `harbor analyze` with a Claude judge is untested too; the documented example uses a Codex judge with an OpenAI model ([Harbor, 28 Oct 2026](https://docs.harborframework.com/news/reward-hacking.md)).
- Whether Harness² can run its executor on Anthropic's own API or on Bedrock is not documented. Its setup page lists no `ANTHROPIC_*` or AWS variables ([Harness² setup doc](https://raw.githubusercontent.com/google-research/harness2/HEAD/docs/SETUP.md)).
- The promptfoo provider IDs for Codex and OpenCode are not confirmed ([promptfoo README](https://raw.githubusercontent.com/promptfoo/promptfoo/main/README.md)). How widely Coder Eval is used is not established ([PyPI](https://pypi.org/pypi/coder-eval/json)).
- None of the commands on this page has been run to confirm it. They come from the linked documentation and source. That includes the expected failure of `--memory guarantee` on Docker ([Docker source](https://raw.githubusercontent.com/harbor-framework/harbor/main/src/harbor/environments/docker/docker.py)) and the Bedrock credential switch in Harbor's `claude-code` integration ([Harbor source](https://raw.githubusercontent.com/harbor-framework/harbor/main/src/harbor/agents/installed/claude_code.py)).
