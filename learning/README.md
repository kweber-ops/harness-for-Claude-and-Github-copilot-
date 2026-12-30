# Learning plan

Two goals run through this repository: getting good at harness engineering, and preparing for the Claude Certified Architect exams. They overlap more than the exam titles suggest, because both reward the same habit: choosing a structural control over a hopeful instruction, and measuring instead of assuming.

Facts about the certification programme on this page come from `docs/research/claude-certification.md`, which lists its sources. They were checked on 2026-12-30; exam blueprints were revised in December 2026, so confirm the version line on page 1 of any guide you study from.

## First, the question that decides everything

Every Claude certification exam is open only to people who work at an organisation in the Claude Partner Network, registered with a company email address on that organisation's partner record. A personal address does not work, and an employer that is not in the network cannot book an exam for you. Check this before planning a date. If the answer is no, the public Claude Academy courses are still open to everyone; their completion badges are not certifications.

## The two Architect exams

| | Architect, Foundations (CCAR-F) | Architect, Professional (CCAR-P) |
| --- | --- | --- |
| Items | 60, scenario-based, on 4 of 6 published scenarios | 70 (60 scored), scenario-based, with artifacts such as diagrams, logs and configuration |
| Time, pass mark | 120 minutes, 720 of 1,000 | 120 minutes, 720 of 1,000 |
| Prerequisite | none | none; Foundations is recommended and its scope is assumed |
| Out of scope | cloud provider configuration, prompt caching details, streaming, pricing arithmetic | (deployment surface, caching and context lifecycle are in scope here) |

Foundations is the more concrete blueprint for harness work: the agent loop and stop reasons, subagents, hooks, the instruction-file hierarchy, skills, MCP configuration, headless flags. Professional adds the judgement around it: which deployment surface under which constraint, how to evaluate, where guardrails and human approval belong.

**One trap between the guides and current products.** The guides freeze identifiers at their publication date. Some no longer match what the tools do: forcing a tool with `tool_choice` returns an error on Sonnet 5.6 and the other current flagship models, the subagent tool was renamed from Task to Agent, and Claude Code reads `AGENTS.md` by itself when there is no `CLAUDE.md`. For the exam, the guide is the authority on what is asked. For building, the product documentation is.

## Where each exam domain lives in this repository

### Architect, Foundations

| Domain (weight) | Read here | Do here |
| --- | --- | --- |
| 1. Agentic architecture and orchestration (27%) | `sdk_harness/loop.py`, `patterns/README.md` | Add a stop hook that runs the project's tests and sends failures back to the model (`sdk_harness/hooks.py`). Run `patterns/lead_and_team.py` on a large and a small project and explain the difference in what the lead delegates. |
| 2. Tool design and MCP integration (18%) | `sdk_harness/tools/`, the tool descriptions in `tools/extra.py` | Write a tool with a deliberately thin description, watch the model misuse it in a trace, then fix the description. Return a structured error (what failed, whether a retry can help) and see how the model reacts. |
| 3. Claude Code configuration and workflows (20%) | `docs/structure.md`, `docs/research/claude-code.md`, `.claude/` | Add a path-scoped rule under `.claude/rules/` and confirm from captured request bodies (`python -m bench.wiretap --capture DIR -- claude -p ...`) that it is loaded only when a matching file is in play. Run Claude Code headless with a turn limit and a budget limit. |
| 4. Prompt engineering and structured output (20%) | `harness/systemprompt.md`, `harness/skills/` | Rewrite one always-on rule as explicit criteria, measure it with the benchmark, and decide whether it earned its tokens. |
| 5. Context management and reliability (15%) | `sdk_harness/context.py`, `docs/harnesses.md` | Run `python -m bench overhead` before and after moving a rule from the system prompt into a skill. Run a long task with and without subagents and compare input tokens. |

### Architect, Professional

| Domain (weight) | Read here | Do here |
| --- | --- | --- |
| 1. Solution design and architecture (18%) | `docs/research/cloud-aws-azure.md`, `harness/skills/claude-on-aws-azure/` | For one workload you know, write down the binding constraint (residency, feature availability, who operates it) and the surface that follows. Then write down what you give up. |
| 2. Models, prompting and context engineering (13%) | `sdk_harness/config.py`, `sdk_harness/context.py` | Run the same task at effort `low`, `medium` and `high` and plot pass rate against cost. Break the prompt cache on purpose (put a timestamp in the system prompt) and watch `cache_read_input_tokens` drop to zero. |
| 3. Integration (21%, the largest) | `sdk_harness/policy.py`, `sdk_harness/providers.py` | Run the SDK harness on Amazon Bedrock and on Claude Platform on AWS and list what differs. Give a tool with side effects an idempotency key. |
| 4. Evaluation, testing and optimisation (17%) | `docs/benchmark.md`, `bench/` | Add a task that the stock harness fails. Measure a change with repetitions and say whether the interval supports it. Run `patterns/attempts_and_judge.py` with and without shuffling and look for position bias. |
| 5. Governance, safety and risk (16%) | `harness/policy.toml`, `harness/scripts/guard.py`, the `injection-config-doc` task | List the layers that stop a planted instruction, from weakest to strongest. Decide which actions in your own workflow need approval before they run and which only need an audit trail. |
| 6. Stakeholder communication and lifecycle (7%) | `docs/superpowers/specs/` | Write an architecture decision record for one choice you made this month: the constraint, the options, the decision, what would change it. |
| 7. Developer productivity and enablement (8%) | `tools/sync.py`, `docs/structure.md` | Install the harness tree into a second repository with `tools/sync.py --dest`. Decide what belongs in a shared plugin and what stays per repository. |

## A possible order

1. Read `sdk_harness/loop.py` top to bottom and run one task with `--trace`. Everything else builds on knowing what the loop does.
2. Run `python -m bench wiring` and `python -m bench overhead` and read `docs/harnesses.md` next to your own numbers.
3. Change one line in `harness/`, sync, and measure it as `v2`. Read the traces of whatever moved.
4. Work through the Foundations table above, one domain a week, doing the exercise before reading more.
5. Run the Harness² demo, then read what its improver would change in your tree (`harness2_bridge/README.md`).
6. Work through the Professional table with a real workload of your own in mind.

## Checking yourself

`assessments/01-baseline.md` is a first test of fifteen questions across harness fundamentals, the tools and architect scenarios. Answer it before opening `assessments/01-baseline-key.md`. The questions are written for this repository and are not taken from any exam.
