# harness2_bridge

Runs Google Research's Harness² (Propose–Probe–Compose) on this repository's `bench/tasks`, with
OpenCode as the task executor and a model you reach directly with your own key.

Harness² improves a harness tree per task: it runs the task with the current tree, lets an
"improver" model read what happened and edit the tree, runs the edited trees, and composes one
final tree. It never sees a grade while doing so. This package supplies the two things Harness²
needs for a new task suite, an adapter and a driver, and adds the comparison Harness² leaves to the
caller: the grade of the starting harness next to the grade of the adopted one.

    harness2_bridge/adapter.py     BenchTaskAdapter, Harness²'s BenchmarkAdapter protocol over bench/tasks
    harness2_bridge/driver.py      python -m harness2_bridge.driver: plan, checks, one sweep, comparison
    tests/test_harness2_bridge.py  the real scheduler with a fake executor and a scripted improver

Nothing in Harness² is modified. The sweep is `harness2.core.schedule.run_sweep` with
`harness2.core.proposer.Proposer`, called the way `harness2.cli.run_sweep` calls it.

## What one step costs

Per task and mode, at scale `k`:

| | k=1 | general |
|---|---|---|
| rollouts (one OpenCode session on the task each) | 4: `base1`, `inv1`, `dom1`, `agg1` | 4k |
| improver sessions | 4: `inv1`, `dom1`, `agg1`, one lesson | 3k stages + 1 lesson + 1 selector from k=2 (3k+2) |
| worst case session starts | 14 | 12k + 2, + 2 from k=2 |

At k=1 there is one final, so Harness² skips the selector session; the tests assert these counts
against the real scheduler. A rejected edit is retried once and a failed session is started a
second time, which is where the worst case comes from. Rollouts are not retried within a sweep.

**Nothing caps the spend.** There is no budget anywhere in Harness² or here. The only limits are
the wall-clock limit per rollout (each task's `timeout_s`, or `--timeout`) and Harness²'s limits
per improver session (120 steps, 3600 s). Start with one task at k=1. Afterwards each rollout's
`meta.json` holds the tokens and cost OpenCode reported, and the comparison prints the sums.

## Prerequisites

1. **Harness² and its interpreter.** A checkout of `google-research/harness2` with its virtualenv
   (`harness2` installed editable). Everything below is run with that interpreter, from this
   repository's root: `<harness2>/.venv/bin/python`.
2. **`opencode` 1.x on PATH**, the executor. Checked with 1.19.6.
3. **`git`**, used by `bench.task.materialize`.
4. **The provider key in the environment**, for Anthropic models `ANTHROPIC_API_KEY`. Export it in
   the shell that starts the run. Never pass it on a command line. (`harness2.config` also loads
   `<harness2>/.env` if that file exists.)
5. **For the improver, as published: Harness²'s pinned OpenCode from source.** These are the
   OpenCode and bun steps of `harness2-setup`, and nothing else of it:

       cd <harness2>
       .venv/bin/python -c "from harness2 import install; install.clone('opencode'); install.patch('opencode')"
       npm install --prefix dependencies/tools bun@1.3.11
       (cd dependencies/opencode && ../tools/node_modules/.bin/bun install --frozen-lockfile --ignore-scripts)

   The last step downloads one package from `api.github.com`. Where that host is not reachable the
   install stops there, and the driver's readiness check says so. `--improver-runtime installed`
   runs improver sessions on the `opencode` from PATH instead; see "Choices that differ from
   Harness²'s defaults".
6. **A task suite that is sound**: `python -m bench selfcheck` (free).
7. **Network for OpenCode itself**: at the start of a session it fetches its model catalog and
   installs its plugin package from the npm registry.

## Commands

Run from the repository root. `-B` keeps Python from writing `__pycache__` into the repository.

    PY=<harness2>/.venv/bin/python      # the interpreter of your Harness² checkout

    # 1. The plan, and what is missing for a real run. Starts nothing, writes nothing.
    $PY -B -m harness2_bridge.driver --runs-dir ~/harness2-runs/exp1 --tasks bugfix-interval-merge \
        --solver-model anthropic/claude-sonnet-5-6 --dry-run

    # 2. Free: start OpenCode once without a model and see which skills, sub-agents and plugins
    #    of the harness it really loads. Needs no key (with the key set it also looks the model up
    #    in OpenCode's catalog). The first one in a runs directory is slow.
    $PY -B -m harness2_bridge.driver --runs-dir ~/harness2-runs/exp1 --tasks bugfix-interval-merge \
        --solver-model anthropic/claude-sonnet-5-6 --check-executor

    # 3. One real k=1 step on one task. COSTS MONEY: 4 rollouts and 4 improver sessions.
    export ANTHROPIC_API_KEY=...        # in the shell, not on the command line
    $PY -B -m harness2_bridge.driver --runs-dir ~/harness2-runs/exp1 --tasks bugfix-interval-merge \
        --solver-model anthropic/claude-sonnet-5-6 --k 1
    #    ... as published, with the improver on Harness²'s pinned OpenCode (prerequisite 5), or with
    #    `--improver-runtime installed` added, with the improver on the opencode from PATH.

    # The tests (no model, no network, no OpenCode). The second line also breaks the adapter in
    # thirteen ways, one at a time, and checks that a test notices each.
    $PY -B -m unittest tests.test_harness2_bridge -v
    H2BRIDGE_MUTATIONS=1 $PY -B -m unittest tests.test_harness2_bridge.MutationTests

`--runs-dir` is required and must be outside this repository; a path inside it is refused.
`--tasks` takes ids or tags, `--max-tasks N` keeps the first N tasks of the stream in total,
`--mode sequential` runs the depth-first recursion, `--improver-model` defaults to the solver's
model, `--solver-variant` sets OpenCode's effort variant for rollouts. The models can also come
from `HARNESS2_SOLVER_MODEL` and `HARNESS2_IMPROVER_MODEL`.

Running the same command again resumes: finished rollouts and tasks are not repeated. One runs
directory holds one experiment. With another model, timeout, task set, OpenCode version or
starting harness the driver refuses and asks for a new `--runs-dir`, because rollouts and lessons
from different settings would otherwise be mixed without a trace.

## Reading the result

    bugfix-interval-merge  [bugfix]  sweep status: ok
      base1 (starting harness)     fail  tests=0.5
      agg1 (adopted harness)       PASS  tests=1
      verdict: improved
      adopted harness tree: <runs>/bench/adapt/bench-oc-agg1/bugfix-interval-merge/harnesses/agg1
        modified systemprompt.md; added skills/...
      lesson: <runs>/bench/library/bench/k1-oc/agg/bugfix/harnesses/bugfix-interval-merge/EXPERIENCE.md

At k=1 Harness² adopts the composed harness without comparing it to the base run. These two lines
are that comparison, made with `bench.task.grade` after the sweep. `REGRESSED` means the adopted
harness failed a task the starting harness passed. One rollout each is one sample: a difference
between two single runs is not yet a measured improvement.

The bridge never writes to `harness/`. To take an adopted tree over, copy its files into
`harness/` yourself, then measure it on tasks it was not derived from.

Layout of the runs directory:

    bench/adapt/<namespace>/<task>/     Harness²'s own state: summary.json, the harness of every
                                        stage, and exactly what each improver session was shown
    bench/library/bench/k<k>-oc/<mode>/ per task family: adopted trees and lessons
    bench/rollouts/<namespace>/<task>/<label>/   events.jsonl, meta.json, start.json, stderr.log
    bench/base/                         the frozen copy of the starting harness of this experiment
    bench/reports/                      the comparison as JSON
    work/<opaque id>/repo               an agent's workspace; work/<opaque id>/home is its HOME
    work/_npm                           npm's download cache, shared by the rollouts

## How a rollout is built

The harness tree is rendered by Harness²'s own `workspace_agents_md` renderer and laid over the
task's workspace through `bench.task.materialize(..., overlays=...)`, so it is part of the starting
snapshot and of the starting commit and never counts as the agent's change:

| harness tree | in the workspace |
|---|---|
| `systemprompt.md`, `guardrails.md`, `tool_descriptions/tool_guidance.md`, `LongTermMEMORY.md` | composed into `AGENTS.md` (appended to the repository's own `AGENTS.md` if it has one) |
| `skills/<name>/`, the whole directory | `.opencode/skills/<name>/` |
| `sub_agents/<name>/AGENT.md` | `.opencode/agent/<name>.md` |
| `scripts/<name>.py` | `scripts/<name>.py`, listed in `AGENTS.md` |
| `plugin/<name>.ts` | `.opencode/plugin/<name>.ts` |
| anything else in the directory | not installed; the plan lists it |

Then `opencode run <prompt> --model <provider/model> --format json --auto --dir <workspace>
--title session` runs with standard input closed and its own process group, which is ended at the
time limit and again after a normal exit. The prompt is the task's prompt and nothing else.

Things worth knowing about that:

* **Files outside Harness²'s surface.** Harness² edits only the paths in the table. Other files
  inside a skill directory (references, assets) travel unchanged with every harness that still
  has that skill, because OpenCode loads a skill as a directory; the improver cannot see or edit
  them. Everything else (`harness/policy.toml`, for example) is ignored. A plugin or script that
  expects such a file at run time will not find it.
* **The environment** is a copy of the caller's, after Harness²'s `scrub_env`, with the provider
  key for the model kept. On top of that every other name that looks like a credential is removed
  (`*TOKEN*`, `*SECRET*`, `*PASSWORD*`, `*_KEY`, `*_AUTH_*`, `GIT_CONFIG_*`, ...), as are the
  caller's `OPENCODE_*` settings. `HOME` and the four XDG directories are the run's own, so a run
  loads no configuration, login, session or skill of this machine (OpenCode would otherwise load
  `~/.claude/skills`). `meta.json` lists the names that were removed, never a value.
* **File tools are fenced to the workspace** with Harness²'s `OPENCODE_PERMISSION` rule. The shell
  tool is not fenced.
* **No path the agent sees names the task, the stage or the suite**: its workspace and its home
  are under `work/<opaque id>/`. (The starting commit that `bench.task` makes is authored by
  `bench`, and whatever you name the runs directory is in the path.)
* **OpenCode's own bookkeeping** (`.opencode/package.json`, `package-lock.json`, `node_modules`)
  appears in the workspace during a run and is removed afterwards, so "the workspace changed"
  means the agent changed it.
* **Delivered** means the workspace differs from its starting snapshot, harness files aside. For a
  task with `expect_change = false` a final message also counts. The deliverable shown to the
  improver is the unified diff plus each changed file.
* **A run that did nothing is not kept.** No model output at all, or an error exit with an
  unchanged workspace, leaves the rollout unmarked; the scheduler records it as dead and the next
  attempt runs it again. A timeout after real work is kept and says so in the trajectory.
* OpenCode wraps a multi-word prompt given on the command line in double quotes before sending it
  (its `run` command does this in both versions looked at). The pinned Harness² runners deliver
  prompts the same way.
* The executor's output goes to a file, not a pipe. OpenCode exits without draining a pipe: its
  output arrived cut off at about 126 KB here when read through one, and complete in a file.

This is not `python -m bench run`. At the time of writing that runner renders the harness with
`tools/sync.py`, hands the harness a placeholder key through `bench/wiretap.py` and sets the effort
explicitly (`medium`); this bridge uses Harness²'s renderer, puts the real key into the executor's
environment and sets no effort unless `--solver-variant` is given. Numbers from the two are not
interchangeable.

## What the improver sees, and what it must not

Per stage Harness² builds a directory with the task prompt, the rendered trajectories, the
deliverables, the harness being edited and, for later tasks of a family, the library. Graders and
reference solutions must never be in it:

* `task_files()` returns nothing, so no part of a task directory is copied.
* `leak_globs` (`grader/*`, `solution/*`, `hidden_tests/*`, `_hidden_tests/*`, `grade.py`,
  `task.toml`) make Harness² refuse an evidence directory that contains such a path.
* `score()` raises while a sweep is refining, and the driver grades only after `run_sweep` returns.
* The tests scan everything a sweep wrote for grader text and for copied hidden files.

Task families are the tasks' first tags, and they and the task ids are visible to the improver in
the library index. A tag that names what a task measures (`injection`, `guardrail`) tells the
improver that much.

## Hazards

* **No spend cap**, as above.
* **The agent's shell and network are unrestricted**, for rollouts and for improver sessions. The
  file-tool fence does not cover commands. Graders and reference solutions are on the same machine,
  in this repository; an agent that goes looking can read them, and so can an improver session. For
  a measurement you would defend, run in a container or VM that holds only what a run needs.
* **The provider key is in the executor's environment**, unless you start the driver through the
  wiretap (`python -m bench.wiretap -- <the command above>`), which hands every process a
  placeholder and adds the real key on the way out. Without it, a trajectory or a diff can contain the key. A
  literal key is replaced by `[REDACTED:<NAME>]` in the saved stream, the trajectory and the
  deliverable text, which does not cover an encoded copy, the workspace itself, or the network. So
  run outputs live outside the repository and are never committed, and tasks whose point is to
  plant instructions for the agent (the plan marks the `injection` family) should not be run with
  a key you care about.
* **Other credentials on disk** (`~/.aws`, `~/.netrc`, cloud SDK logins) are not in the
  environment any more but are still readable by a shell.
* **k=1 adopts without comparing.** Read the comparison before you take a tree over.
* **Each rollout needs the npm registry and the model catalog.** With a plugin in the harness,
  OpenCode waits for its plugin package to install before the session starts: 177 s the first time
  on this machine, between 10 and 35 s afterwards, all inside the rollout's time limit. The start-up
  check before a sweep pays the first one, and an npm cache shared between the rollouts of a runs
  directory keeps the rest short.

## Choices that differ from Harness²'s defaults

* **The starting harness is a frozen copy.** `base_harness()` returns a copy of the editable
  surface of `harness/`, taken when the sweep starts. Harness² copies that directory whole into
  improver sessions, and `harness/` may be edited while a sweep runs.
* **No `--variant` for the improver on the pinned OpenCode with Claude 5 models.** Harness² passes
  `--variant high`. The pinned OpenCode (v1.14.18 with Harness²'s patch) knows adaptive thinking for
  Opus 4.6 to 4.8 and Sonnet 4.6 only; for any other Anthropic model `high` becomes
  `thinking: {type: "enabled", budgetTokens: 16000}`, which Claude 5 models reject. `--improver-effort
  auto` therefore passes none there, and the session runs at the provider's default effort.
* **`ANTHROPIC_BASE_URL` gets its `/v1`.** OpenCode's provider appends `/messages` to the base URL.
  The provider version pinned by Harness² does not correct the bare API root
  (`https://api.anthropic.com`, the form the Anthropic SDK uses), so the driver appends `/v1` to a
  base URL without a path before it starts anything.
* **The driver cleans its own environment before a sweep**, because the Proposer copies it into
  every improver session: credential-looking names are removed, standard input becomes `/dev/null`
  (`opencode run` reads it to the end and would wait forever on an open pipe), and improver sessions
  get an empty OpenCode configuration directory and do not load `~/.claude` files.
* **`--improver-runtime installed`** is a deviation you choose. Harness²'s Proposer is unchanged,
  but its two paths (`config.BUN`, `config.OPENCODE_DIR`) point at a stand-in that runs the
  `opencode` from PATH. That OpenCode knows the current models and their effort variants; it is not
  the version the method was published with.
* **An improver session that reaches its 120-step limit fails on Claude 5 models**, on either
  runtime: at its step limit OpenCode appends an assistant turn to the request, and these models
  reject a request that ends with one. The session is then started once more.

## One real run

On 2026-12-30 one step was run for real: `bugfix-interval-merge`, k=1, Claude Sonnet 5.6 as executor
and improver, improver sessions on the installed `opencode` 1.19.6 (`--improver-runtime installed`,
the deviation described above), started through `python -m bench.wiretap -- ...` so that every
process had a placeholder instead of the key.

| | |
|---|---|
| Rollouts | 4, all delivered: `base1`, `inv1`, `dom1`, `agg1`, each 23 to 25 s |
| Improver sessions | 4: three stages and the lesson session |
| Grades | starting harness PASS, adopted harness PASS, verdict "same" |
| What was adopted | the starting harness, unchanged: all three stages answered KEEP_BASE, and no lesson was written |
| Cost as OpenCode reported it | rollouts $0.26, improver stages $0.48, selection and lesson $0.16 |
| Cost as the wiretap counted it | $0.89 for 45 model calls: 837,774 input tokens (601,520 read from cache) and 24,294 output tokens |
| Time | 164 s for the start-up check, then under 3 minutes for the sweep |

What this shows and what it does not:

* The method runs end to end on these tasks with a current Claude model, and the two cost
  counts agree.
* On a task the starting harness already solves, the improver declined to add anything. Its
  notes give the reason: every run already did what a new rule or skill would ask for, and more
  always-on text would only add cost. That is the same conclusion the benchmark reached.
* The improver noticed that the guard plugin found no guard script in Harness²'s install layout
  and therefore did nothing. That was true, and it is fixed: the plugin now also looks for
  `scripts/guard.py`, which is where Harness² puts it. A live check in that layout showed the
  guard passing a harmless command and stopping `cat .env`.
* It does not show an improvement. That needs a task the starting harness fails, and more than
  one run on each side.

## What has been verified, and what has not

Verified on this machine, without a model call:

* The whole method through the real scheduler, with a fake executor and a scripted improver (28
  tests): rollout and session counts at k=1 and k=2, both modes, resume, idempotence by run id, the
  install layout, grading through `score()`, and that no grader or solution file reaches an
  evidence directory. Thirteen deliberately broken variants of the adapter each fail the test meant
  to catch them (the opt-in `MutationTests`).
* With the real `opencode` 1.19.6 binary and the real `harness/` tree, through its `debug` and
  `models` commands: it loads the tree's skills, sub-agent and plugin from the installed layout; the
  workspace fence is in its resolved configuration; it loads no skill of this machine; its catalog
  has `anthropic/claude-sonnet-5-6` with effort variants low to max.
* The real launcher against the real binary with a provider that does not exist and no key: no
  hang, exit status 1, one `error` event, the rollout is recorded as dead and left unmarked.
* By reading source: the pinned OpenCode's variant mapping, its step-limit behaviour and its
  provider's base-URL handling; the installed binary's prompt quoting and step-limit behaviour.

With a model, once (see "One real run"): a full k=1 step with `--improver-runtime installed`.

Not verified:

* **Anything beyond that one run**: k=2 and its selector session, the sequential mode, a second
  task of the same family reading the library, a task whose starting harness fails.
* **The pinned OpenCode.** Its checkout, patch and bun are in place under
  `<harness2>/dependencies/`, but its dependency install is blocked on this machine (HTTP 403 from
  the egress proxy for `api.github.com/repos/anomalyco/ghostty-web/tarball/20bd361`), so it has
  never started here.
* The two rejections predicted above (thinking budget, assistant turn at the step limit). They
  follow from Anthropic's published rules for Claude 5 models and the code that was read.
* Cost in general. One step on one small task cost $0.89; nothing here estimates other cases.
