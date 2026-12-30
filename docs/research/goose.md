# Goose

Goose is an open-source AI agent that runs as a command-line tool (CLI) and as a desktop app ([README](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/README.md), [context management guide](https://goose-docs.ai/docs/guides/sessions/smart-context-management.md)). This page covers where the project lives now, headless runs, configuration and isolation, context files, skills, agents, plugins and hooks, providers and models, and the known rough edges and security advisories.

Checked on 2026-12-30 against primary sources; a second pass re-opened the sources and its corrections are applied. This area changes weekly, so open the linked source before relying on a detail.

## In short

- **Location.** The code is at `github.com/aaif-goose/goose` (the old `block/goose` address resolves to it) and the docs are at `goose-docs.ai`. Goose is an Apache-2.0 project of the Agentic AI Foundation at the Linux Foundation. ([README](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/README.md), [move announcement](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/documentation/blog/2026-04-07-goose-moves-to-aaif/index.md))
- **Version.** v1.64.0 (2026-12-17) is the newest release. Minor releases ship about once a week, so pin `GOOSE_VERSION`. Do not pin below 1.61.1, which fixed three High-severity advisories. The next release, 1.65.0, removes the built-in default models, so always set the model explicitly. ([releases page](https://github.com/aaif-goose/goose/releases), [RELEASE.md](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/RELEASE.md), [security advisories](https://github.com/aaif-goose/goose/security/advisories), [PR #14184](https://github.com/aaif-goose/goose/pull/14184))
- **Headless setup.** For a non-interactive run, set `GOOSE_PROVIDER` and `GOOSE_MODEL`, pass the provider key as an environment variable (a key in `config.yaml` is ignored), set `GOOSE_DISABLE_KEYRING`, and keep `GOOSE_MODE=auto`, because `goose run` aborts when a tool call needs approval. ([config files guide](https://goose-docs.ai/docs/guides/config-files.md), [known issues](https://goose-docs.ai/docs/troubleshooting/known-issues.md), [session/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/mod.rs))
- **Machine-readable output.** Pass `-q` together with `--output-format json`. Without `-q`, v1.64.0 prints a banner ahead of the JSON. The metadata carries token counts and `cost_usd`. ([session/builder.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/builder.rs), [session/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/mod.rs))
- **No sandbox.** By default goose runs shell commands and edits files with your privileges and without approval. Run untrusted tasks in a container. `GOOSE_PATH_ROOT` alone does not isolate a run. ([Developer extension guide](https://goose-docs.ai/docs/mcp/developer-mcp.md), [skills/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/skills/mod.rs))
- **Model metadata.** Output limits, thinking settings and temperature handling come from a model catalog that goose refreshes from models.dev. A model missing from the catalog gets 4,096 output tokens and no thinking settings. `claude-sonnet-5-6` is newer than the catalog in v1.64.0, so a cold cache, or the musl build used on Alpine, hits that fallback. ([model_catalog.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/model_catalog.rs), [model.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/model.rs), [Linux build workflow](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/.github/workflows/build-cli-linux.yml))
- **Harness features.** Goose reads context files (standing instructions such as `AGENTS.md` and `.goosehints`), loads Agent Skills, runs hooks shipped in plugins, connects MCP servers (external tool servers) as extensions, runs task files called recipes, and delegates work to subagents. It reads `CLAUDE.md` only when you add that name to `CONTEXT_FILE_NAMES`. ([context files guide](https://goose-docs.ai/docs/guides/context-engineering/using-goosehints.md), [skills guide](https://goose-docs.ai/docs/guides/context-engineering/using-skills.md), [hooks guide](https://goose-docs.ai/docs/guides/context-engineering/hooks.md), [subagents guide](https://goose-docs.ai/docs/guides/context-engineering/subagents.md))
- **Stale guidance.** Lead/worker and planner models, chat mode, `.gooseignore` and `goose bench` no longer exist. The docs site also describes flags that the stable binary lacks, such as `--system-file`, which exists only on the `main` branch. ([subagents guide](https://goose-docs.ai/docs/guides/context-engineering/subagents.md), [goose_mode.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/goose_mode.rs), [import_files.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/hints/import_files.rs), [Harbor README](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/evals/harbor/README.md), [cli.rs on main](https://raw.githubusercontent.com/aaif-goose/goose/main/crates/goose-cli/src/cli.rs))

## Project location and releases

| Item | Current state | Source |
|---|---|---|
| Repository | `https://github.com/aaif-goose/goose`. The old address `https://github.com/block/goose` resolves to it. The repository also hosts oi-kit, the Rust agent components that goose is built from. | [README](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/README.md) |
| Owner, licence and governance | A project of the Agentic AI Foundation (AAIF) at the Linux Foundation, under Apache-2.0. Block donated goose, and the move to the `aaif-goose` organisation was announced on 2026-04-07. Most decisions are made by consensus in pull requests, GitHub discussions or Discord; if the maintainers cannot agree, the core maintainers decide. | [README](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/README.md), [move announcement](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/documentation/blog/2026-04-07-goose-moves-to-aaif/index.md), [GOVERNANCE.md](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/GOVERNANCE.md) |
| Documentation | `https://goose-docs.ai/`. The old site `https://block.github.io/goose/` redirects there. | [move announcement](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/documentation/blog/2026-04-07-goose-moves-to-aaif/index.md) |
| Release process | Minor releases are typically cut once a week; a GitHub Action opens the version-bump pull request every Tuesday. Patch releases are cherry-picked onto a `release/<version>` branch and tagged when ready. | [RELEASE.md](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/RELEASE.md) |

| Version | Date | Notes | Source |
|---|---|---|---|
| 1.65.0 | Not released | `main` was bumped to 1.65.0 on 2026-12-23, and release PR #14506 is open. | [PR #14184](https://github.com/aaif-goose/goose/pull/14184), [releases page](https://github.com/aaif-goose/goose/releases) |
| v1.64.0 | 2026-12-17 | The newest release and tag on 2026-12-30. | [releases page](https://github.com/aaif-goose/goose/releases), [release feed](https://github.com/aaif-goose/goose/releases.atom) |
| v1.63.0 | 2026-12-10 | | [releases page](https://github.com/aaif-goose/goose/releases) |
| v1.62.0 | 2026-12-04 | | [releases page](https://github.com/aaif-goose/goose/releases) |
| v1.61.1 | 2026-11-26 | Security patch; see Security advisories. | [releases page](https://github.com/aaif-goose/goose/releases) |
| v1.61.0 | 2026-11-25 | | [releases page](https://github.com/aaif-goose/goose/releases) |

Release 1.65.0 will include PR #14184, merged on 2026-12-17 after the v1.64.0 tag. It removes the model lists and default model ids that goose maintains; a recipe or subagent with no model configured then reports a configuration error. Also queued on `main`: `--system-file`, native Agent Client Protocol (ACP) support for Cursor Agent (#14336), a fix for a race between concurrent config writes (#12989), and a change that binds write approval to the resolved destination (#13987). ([PR #14184](https://github.com/aaif-goose/goose/pull/14184))

## Installing and pinning

| Item | Detail | Source |
|---|---|---|
| Installer | `download_cli.sh`, published as a release asset. It puts the binary in `$HOME/.local/bin` on Linux, macOS and WSL, and in `$USERPROFILE/goose` under Git Bash, MSYS2 or Cygwin. | [download_cli.sh](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/download_cli.sh) |
| `GOOSE_BIN_DIR` | Overrides the install directory. | [download_cli.sh](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/download_cli.sh) |
| `GOOSE_VERSION` | Installs one specific tag, written with or without the leading `v`, and takes precedence over `CANARY=true`. With neither set, the installer uses the moving `stable` tag. The docs recommend pinning in CI and containers: runs stay reproducible, and the `stable` tag can lack the CLI binary assets, which causes 404 errors. | [download_cli.sh](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/download_cli.sh), [CI/CD tutorial](https://goose-docs.ai/docs/tutorials/cicd.md) |
| `CONFIGURE=false` | Skips the interactive `goose configure` step. The script then leaves `PATH` alone, so add the install directory yourself. | [installation guide](https://goose-docs.ai/docs/getting-started/installation.md) |
| `GOOSE_LINUX_VARIANT` | Selects the `standard`, `vulkan` or `musl` build. | [download_cli.sh](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/download_cli.sh) |
| musl build | Chosen automatically on musl systems such as Alpine, and on Termux. It is compiled without the features `online-model-meta`, `code-mode`, `update`, `system-keyring` and `local-inference`. It therefore never refreshes its model catalog and has no Code Mode, no `goose update`, no system keyring and no local inference. | [Linux build workflow](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/.github/workflows/build-cli-linux.yml) |
| Other installers | The Homebrew formula is `block-goose-cli`. On Windows, the PowerShell script `download_cli.ps1` reads `$env:GOOSE_BIN_DIR`, `$env:GOOSE_VERSION`, `$env:CANARY` and `$env:CONFIGURE`. | [installation guide](https://goose-docs.ai/docs/getting-started/installation.md) |
| `goose update` | Moves the CLI to the newest stable release, so avoid it where the version must stay fixed. | [installation guide](https://goose-docs.ai/docs/getting-started/installation.md) |
| Container image | `ghcr.io/aaif-goose/goose`. Release images carry the tags `v1.64.0`, `1.64.0`, `1.64` and `1`. The `latest` tag is rebuilt on every push to `main`: it shared one digest with the `main` tag, published about 2026-12-24, a week after v1.64.0. Pin a version tag. | [BUILDING_DOCKER.md](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/BUILDING_DOCKER.md), [publish-docker.yml](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/.github/workflows/publish-docker.yml), [image tags](https://github.com/aaif-goose/goose/pkgs/container/goose/versions?filters%5Bversion_type%5D=tagged) |

Install a pinned version without the configure step, as the docs show for GitHub Actions; replace `REPLACE_WITH_VERSION` with a release such as `1.64.0` ([CI/CD tutorial](https://goose-docs.ai/docs/tutorials/cicd.md)):

```bash
mkdir -p /home/runner/.local/bin
curl -fsSL https://github.com/aaif-goose/goose/releases/download/stable/download_cli.sh \
  | GOOSE_VERSION=REPLACE_WITH_VERSION CONFIGURE=false GOOSE_BIN_DIR=/home/runner/.local/bin bash
echo "/home/runner/.local/bin" >> $GITHUB_PATH
```

## Headless runs

A headless run is a non-interactive `goose run`: nobody is there to answer prompts. `GOOSE_MODE` sets the approval mode and accepts `auto` (the default), `approve` and `smart_approve`. Use `auto` for headless runs. In the other two modes the run aborts as soon as a tool call needs approval, with an error that says to use auto mode. A request from an MCP server for user input (an elicitation) also aborts the run. The headless example in the docs sets `GOOSE_MODE=auto`, `GOOSE_MAX_TURNS=50` and `GOOSE_DISABLE_SESSION_NAMING=true`. ([goose_mode.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/goose_mode.rs), [session/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/mod.rs), [headless tutorial](https://goose-docs.ai/docs/tutorials/headless-goose.md))

| Purpose | `goose run` flags | Notes | Source |
|---|---|---|---|
| Input | `-t/--text`, `-i/--instructions FILE`, `--system` | `-i -` reads standard input. | [CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md) |
| Recipes | `--recipe`, `--params KEY=VALUE`, `--sub-recipe`, `--explain`, `--render-recipe` | `--explain` shows a recipe's title, description and parameters without running it. | [CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md) |
| Session | `-n/--name`, `-r/--resume`, `--path`, `--no-session`, `-s/--interactive`, `--container` | `--no-session` still creates a hidden session, so token totals are tracked. The docs point to `--container` for container isolation. | [CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md), [session/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/mod.rs), [Developer extension guide](https://goose-docs.ai/docs/mcp/developer-mcp.md) |
| Extensions | `--with-builtin`, `--with-extension`, `--with-streamable-http-extension` | Add built-in extensions or MCP servers for one run. | [CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md) |
| Limits | `--max-turns`, `--max-tool-repetitions` | `--max-turns` is the limit on the main run. It falls back to `GOOSE_MAX_TURNS` and then to 1000. A `max_turns` value inside a recipe applies to subagent tasks only. | [CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md), [recipe reference](https://goose-docs.ai/docs/guides/recipes/recipe-reference.md) |
| Output | `--output-format`, `-q/--quiet`, `--debug` | Formats are `text` (the default), `json` and `stream-json`. | [CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md) |
| Model | `--provider`, `--model` | Override the configured provider and model for one run. | [providers guide](https://goose-docs.ai/docs/getting-started/providers.md) |
| Version differences | `--no-profile`, `--stats`, `--system-file` | The first two are in the v1.64.0 source but not in the docs list. `--system-file` is in the docs but exists only on `main`. Check the help output of the pinned version before scripting a flag. | [cli.rs at v1.64.0](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/cli.rs), [cli.rs on main](https://raw.githubusercontent.com/aaif-goose/goose/main/crates/goose-cli/src/cli.rs) |

Run one task and print a single JSON result with token and cost metadata ([running tasks guide](https://goose-docs.ai/docs/guides/running-tasks.md), [session/builder.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/builder.rs)):

```bash
goose run -q --output-format json --no-session -t "automated task"
```

| Output aspect | Behaviour | Source |
|---|---|---|
| `json` format | One object with `messages` and `metadata`. The metadata holds `total_tokens`, `input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_write_input_tokens`, `cost_usd` and `status` (`completed` or `error`). | [session/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/mod.rs) |
| `stream-json` format | One JSON event per line, of type `message`, `notification` or `error`. A successful run ends with a `complete` event that carries the same counters. A failed run emits an `error` event and no `complete` event. | [session/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/mod.rs), [session/builder.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/builder.rs) |
| Banner | In v1.64.0 the session banner goes to standard output unless `-q` is set, whatever the format. Without `-q` the `json` output does not parse. For `stream-json`, pass `-q` or drop the lines that are not JSON. | [session/builder.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/builder.rs) |
| Token and cost numbers | In a test run on v1.64.0 the totals covered only the agent's own requests: the automatic session-naming call (653 tokens) was billed but not counted. `cost_usd` depends on whether the provider still had the prompt cached: it was 0.0194 on a first run and 0.0024 fifteen seconds later. It is an optional field in the source, so it can be null. Headless runs always use the 5-minute Anthropic cache lifetime. | [session/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/mod.rs), [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md) |
| Exit status | No exit-code table is documented; the docs only say to check exit codes. In the v1.64.0 source a headless run exits non-zero on a provider or stream error, on interruption, or when the last message is an error. Usage errors (a missing instruction file, no input, `--session-id` without `--resume`) exit with 1. Success exits with 0. | [session/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/mod.rs) |

## Configuration files and secrets

| Location | Holds | Source |
|---|---|---|
| `~/.config/goose/config.yaml` on macOS and Linux; `%APPDATA%\Block\goose\config\config.yaml` on Windows | The main configuration. | [config files guide](https://goose-docs.ai/docs/guides/config-files.md) |
| The same directory | `permission.yaml` (per-tool permission levels), `secrets.yaml` (API keys and secrets in plain text, present only with file-based secret storage), `permissions/tool_permissions.json` (runtime permission decisions, managed by goose) and `prompts/` (custom prompt templates). | [config files guide](https://goose-docs.ai/docs/guides/config-files.md) |
| `/etc/goose/config.yaml` | A system-wide config layer on Unix. | [config/base.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/config/base.rs) |
| `~/.local/share/goose/sessions/sessions.db` | Sessions and their token usage statistics, in SQLite. | [logs guide](https://goose-docs.ai/docs/guides/logs.md) |
| `~/.local/state/goose/logs/` | `cli/` holds CLI logs in dated folders, which are deleted after two weeks. `llm_request.*.jsonl` holds raw provider requests and responses with token usage: the 10 most recent completed requests, with `llm_request.0` the newest. | [logs guide](https://goose-docs.ai/docs/guides/logs.md) |
| `model_catalog`, in the goose data directory | The cached model catalog. | [model_catalog.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/model_catalog.rs) |

Goose stores the provider and model as `active_provider` plus `providers.<id>.model` in `config.yaml`. `GOOSE_PROVIDER` and `GOOSE_MODEL` override them for one process, and older files with flat `GOOSE_PROVIDER` and `GOOSE_MODEL` keys are still read. In the v1.64.0 source, config files form layers: the system file, then the files listed in `GOOSE_ADDITIONAL_CONFIG_FILES`, then the user file. Later files win, and goose writes changes to the last one. An environment variable named after a key in upper case beats every file. ([config files guide](https://goose-docs.ai/docs/guides/config-files.md), [config/base.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/config/base.rs))

Goose never reads a provider API key from `config.yaml`; a key placed there is ignored. It takes the key from the provider's environment variable first, then from the system keyring (the operating system's secret store), then from `secrets.yaml` when file-based storage is in use. Setting `GOOSE_DISABLE_KEYRING` to any value forces file-based storage; the name also works as a config key. If the keyring merely fails, goose may fall back to the file by itself, but only for the current process. ([config files guide](https://goose-docs.ai/docs/guides/config-files.md), [known issues](https://goose-docs.ai/docs/troubleshooting/known-issues.md), [config/base.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/config/base.rs))

To check a setup, `goose info` prints the active settings with `-v` and tests the provider connection with `--check`, and `goose doctor` checks that the setup works. The v1.64.0 CLI also has `goose gateway` and `goose roam`. The docs CLI page lacks `doctor`, `gateway` and `session import`. ([config files guide](https://goose-docs.ai/docs/guides/config-files.md), [cli.rs at v1.64.0](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/cli.rs))

## Environment variables

| Variable | Effect | Source |
|---|---|---|
| `GOOSE_PROVIDER`, `GOOSE_MODEL` | Provider and model for this process. | [config files guide](https://goose-docs.ai/docs/guides/config-files.md) |
| `GOOSE_MODE` | `auto` (the default), `approve` or `smart_approve`. | [goose_mode.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/goose_mode.rs) |
| `GOOSE_DISABLE_KEYRING` | Any value forces file-based secret storage. | [known issues](https://goose-docs.ai/docs/troubleshooting/known-issues.md) |
| `GOOSE_MAX_TURNS` | Turn limit; the default is 1000. | [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md) |
| `GOOSE_MAX_TOKENS`, `GOOSE_CONTEXT_LIMIT` | Override the output and context limits. `GOOSE_MAX_TOKENS` is applied before the catalog limit, so it always wins. | [model.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/model.rs), [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md) |
| `GOOSE_THINKING_EFFORT` | `off`, `low`, `medium`, `high` or `max`; `xhigh` is an alias of `max`. Goose reads it before the legacy `CLAUDE_THINKING_TYPE`, where `adaptive` or `enabled` means high and `disabled` means off. | [formats/anthropic.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/formats/anthropic.rs), [config/base.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/config/base.rs) |
| `GOOSE_TEMPERATURE` | Sampling temperature. Leave it unset for Claude Sonnet 5.6; see Providers and models. | [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md) |
| `GOOSE_AUTO_COMPACT_THRESHOLD`, `GOOSE_AUTO_COMPACT_TOKEN_LIMIT` | When auto-compaction (summarising the conversation near the context limit) starts; see Sessions and logs. | [context management guide](https://goose-docs.ai/docs/guides/sessions/smart-context-management.md) |
| `GOOSE_CACHE_TTL` | Prompt-cache lifetime, `5m` or `1h`. Headless runs always use `5m`. | [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md) |
| `GOOSE_SUBAGENT_PROVIDER`, `GOOSE_SUBAGENT_MODEL`, `GOOSE_SUBAGENT_MAX_TURNS`, `GOOSE_MAX_CONCURRENT_SUBAGENTS` | Subagent defaults: provider, model, turn limit, and how many may run at once (default 5). | [subagents guide](https://goose-docs.ai/docs/guides/context-engineering/subagents.md), [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md) |
| `GOOSE_DISABLE_SESSION_NAMING` | Turns off automatic session naming, which makes an extra model call. | [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md), [session/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/mod.rs) |
| `CONTEXT_FILE_NAMES` | JSON array of context file names. | [context files guide](https://goose-docs.ai/docs/guides/context-engineering/using-goosehints.md) |
| `GOOSE_PATH_ROOT` | Moves config, data and state under one root. A relative path is ignored without a warning. | [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md), [skills/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/skills/mod.rs) |
| `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` | Proxy settings; the docs state that goose honours them. | [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md), [known issues](https://goose-docs.ai/docs/troubleshooting/known-issues.md) |
| `GOOSE_CA_CERT_PATH`, `GOOSE_CLIENT_CERT_PATH`, `GOOSE_CLIENT_KEY_PATH` | A custom CA and a client certificate for provider HTTP clients. The v1.64.0 source reads them from the environment or the config; the docs do not mention them. | [config/tls.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/config/tls.rs) |
| `GOOSE_TELEMETRY_OFF` | Usage telemetry is opt-in, and `1` or `true` here is a hard off switch. The project's own Harbor adapter sets it, together with `GOOSE_TELEMETRY_ENABLED=false`. | [Harbor adapter](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/evals/harbor/agent.py) |
| `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_{SIGNAL}_EXPORTER`, `OTEL_EXPORTER_OTLP_HEADERS`, `OTEL_SDK_DISABLED` | OpenTelemetry export. The endpoint variable turns it on; the per-signal variable takes `otlp`, `console` or `none`. | [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md) |
| `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` | Gates only the `gen_ai.*` content attributes and the legacy tool output field. With it unset, traces can still carry prompts, replies and tool arguments in legacy fields, so treat any OTLP backend as a recipient of conversation content. | [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md) |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_URL` | Langfuse export; the `LANGFUSE_INIT_PROJECT_*` pair is an alternative. | [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md) |

## Isolation and safety controls

Goose has no built-in sandbox. Out of the box it runs in `auto` mode with the Developer extension's shell and file tools, so it executes commands and edits files with your privileges and without approval. A search of the v1.64.0 source found no OS-level sandbox code (seatbelt, bubblewrap or landlock). For isolation the docs point to Docker, the `--container` flag and the Container Use MCP server. ([Developer extension guide](https://goose-docs.ai/docs/mcp/developer-mcp.md))

`GOOSE_PATH_ROOT` moves config, data and state, and the plugin and agent folders of `~/.agents`, under a new root; the docs show it with a temporary directory. It does not isolate a run fully. Goose still discovers skills from the real home directory (`~/.agents/skills`, `~/.claude/skills` and `~/.config/agents/skills`), and every new root starts with a cold model catalog. Also set `HOME` to an empty directory, or run in a container, and pre-seed the catalog. Until the fix for concurrent config writes (#12989) ships, give parallel runs separate config roots. ([skills/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/skills/mod.rs), [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md), [PR #14184](https://github.com/aaif-goose/goose/pull/14184))

| Control | How it works | Limits | Source |
|---|---|---|---|
| Tool permissions | Each tool is set to Always Allow, Ask Before or Never Allow, through `goose configure`, then goose settings, then Tool Permission. | The levels apply in `approve` and `smart_approve` modes. | [tool permissions guide](https://goose-docs.ai/docs/guides/managing-tools/tool-permissions.md) |
| Prompt-injection detection | `SECURITY_PROMPT_ENABLED` turns on pattern matching over tool-call parameters. `SECURITY_PROMPT_THRESHOLD` sets the sensitivity (default 0.8; lower is stricter). `SECURITY_PROMPT_CLASSIFIER_ENABLED`, `_ENDPOINT` and `_TOKEN` add a machine-learning classifier. A flagged call pauses for an Allow Once or Deny decision. | Off unless enabled. The docs say: "These checks provide a safeguard, not a guarantee." | [prompt injection guide](https://goose-docs.ai/docs/guides/security/prompt-injection-detection.md) |
| Adversary mode | A second model reviews tool calls against plain-language rules in `~/.config/goose/adversary.md`; creating that file turns the mode on. It uses the configured provider and model. | It reviews only the `shell` tool unless a `tools:` line lists more. If the reviewer fails, the call goes through. | [adversary mode guide](https://goose-docs.ai/docs/guides/security/adversary-mode.md) |

## Context files

| Topic | Behaviour | Source |
|---|---|---|
| Names | `.goosehints` and `AGENTS.md` by default; `CLAUDE.md` is not read. `CONTEXT_FILE_NAMES` sets the list as a JSON array of names. | [context files guide](https://goose-docs.ai/docs/guides/context-engineering/using-goosehints.md), [load_hints.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/hints/load_hints.rs) |
| Global files | Read from the goose config directory, for example `~/.config/goose/.goosehints`. When `AGENTS.md` is in the list, goose also reads `~/.agents/AGENTS.md`. | [load_hints.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/hints/load_hints.rs) |
| Project files | At session start goose loads matching files from the working directory up to the root of the git repository into the system prompt. The Developer extension must be enabled. | [context files guide](https://goose-docs.ai/docs/guides/context-engineering/using-goosehints.md) |
| Nested directories | A matching file in a nested directory is delivered once, with the result of the first tool call that touches that directory. | [context files guide](https://goose-docs.ai/docs/guides/context-engineering/using-goosehints.md) |
| `@path` references | An `@path` reference inlines the named file. Limits: depth 3, 64 references, 1 MiB of expanded output, and a boundary at the git root or the working directory. Files matched by `.gitignore` are skipped. | [import_files.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/hints/import_files.rs) |

Make goose read `CLAUDE.md` and other rule files (a docs example; add `AGENTS.md` to the list if you still want it read) ([context files guide](https://goose-docs.ai/docs/guides/context-engineering/using-goosehints.md)):

```bash
export CONTEXT_FILE_NAMES='["CLAUDE.md", ".goosehints", "project_rules.txt"]'
```

## Skills

An Agent Skill is a set of instructions in a `SKILL.md` file that goose loads on demand. The Skills platform extension handles skills and is on by default. At session start goose adds the name and description of each skill it finds to its instructions; it loads the full `SKILL.md` only when needed. Installed plugins can carry skills too. `goose skills list` and the `/skills` command list the skills, with token counts and source locations. ([skills guide](https://goose-docs.ai/docs/guides/context-engineering/using-skills.md), [CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md))

| Directories | Status | Source |
|---|---|---|
| `.agents/skills/` in the project, `~/.agents/skills/` for the user | Standard locations. | [skills guide](https://goose-docs.ai/docs/guides/context-engineering/using-skills.md) |
| `.goose/skills/`, `.claude/skills/`, `~/.claude/skills/` | Discovered for compatibility. | [skills guide](https://goose-docs.ai/docs/guides/context-engineering/using-skills.md) |
| The `skills` folder of the goose config directory, `~/.config/agents/skills` | Global locations found in the source only. | [skills/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/skills/mod.rs) |

## Agents

A subagent is a child agent that a session starts for a delegated task. Goose starts one through the `delegate` tool of the Summon platform extension, from a natural-language request or from a recipe, in sequence or in parallel. ([subagents guide](https://goose-docs.ai/docs/guides/context-engineering/subagents.md))

| Property | Behaviour | Source |
|---|---|---|
| Mode and restrictions | Subagents work only in `auto` mode; manual and smart approval modes disable them. A subagent cannot start subagents or manage extensions or schedules. | [subagents guide](https://goose-docs.ai/docs/guides/context-engineering/subagents.md) |
| Concurrency and timeout | 5 concurrent subagents per parent session and a 5-minute timeout by default. | [subagents guide](https://goose-docs.ai/docs/guides/context-engineering/subagents.md) |
| Extensions | Inherited from the parent. A recipe with an explicit `extensions` block must list `summon`, or the `delegate` tool is not available. | [subagents guide](https://goose-docs.ai/docs/guides/context-engineering/subagents.md) |
| Turn limit | The first one that is set: `max_turns` of the `delegate` call, `settings.max_turns` of the recipe, `GOOSE_SUBAGENT_MAX_TURNS`, `GOOSE_MAX_TURNS`. | [subagents guide](https://goose-docs.ai/docs/guides/context-engineering/subagents.md) |
| Model | `GOOSE_SUBAGENT_PROVIDER` and `GOOSE_SUBAGENT_MODEL` set defaults; recipe settings take precedence. v1.64.0 has no lead/worker or planner settings. | [subagents guide](https://goose-docs.ai/docs/guides/context-engineering/subagents.md) |

Goose can also act as the agent for ACP clients such as the Zed editor. `goose acp` runs goose as an ACP agent over standard input and output. Zed reaches it through its ACP Registry or a custom `agent_servers` entry, and the docs list an experimental VS Code extension. The docs example for an unattended `goose acp` sets `GOOSE_DISABLE_KEYRING=1`. `goose serve` exposes ACP over HTTP and WebSocket on `127.0.0.1:3284`. It requires `GOOSE_SERVER__SECRET_KEY` unless you pass `--dangerously-unauthenticated`. ([CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md))

## Recipes

A recipe is a YAML or JSON file that packages a task: instructions, parameters, extensions and settings. The CLI accepts `.yaml` and `.json` files only; `.yml` is not supported. Templating is Jinja-style. ([recipe reference](https://goose-docs.ai/docs/guides/recipes/recipe-reference.md))

| Field | Content | Source |
|---|---|---|
| `title`, `description`, `instructions`, `prompt` | Text fields. A recipe has `instructions`, `prompt` or both, and a headless run requires `prompt`. | [recipe reference](https://goose-docs.ai/docs/guides/recipes/recipe-reference.md) |
| `parameters` | Each has `key`, `input_type`, `requirement`, `description`, `default` and `options`. | [recipe reference](https://goose-docs.ai/docs/guides/recipes/recipe-reference.md) |
| `extensions` | An explicit extension list. It must include `summon` if the recipe delegates to subagents. | [recipe reference](https://goose-docs.ai/docs/guides/recipes/recipe-reference.md), [subagents guide](https://goose-docs.ai/docs/guides/context-engineering/subagents.md) |
| `settings` | `goose_provider`, `goose_model`, `temperature` and `max_turns`. The last one limits subagent tasks that the recipe creates, not the main run. | [recipe reference](https://goose-docs.ai/docs/guides/recipes/recipe-reference.md) |
| `response.json_schema` | A schema for a structured final output. | [recipe reference](https://goose-docs.ai/docs/guides/recipes/recipe-reference.md) |
| `retry`, `sub_recipes` | `retry` has `max_retries`, `checks` of type `shell`, `on_failure` and timeouts. Each sub-recipe has `name`, `path`, `values` and `sequential_when_repeated`. | [recipe reference](https://goose-docs.ai/docs/guides/recipes/recipe-reference.md) |

The CLI looks for recipes in this order: the current directory, the directories in `GOOSE_RECIPE_PATH`, `~/.config/goose/recipes/`, `./.goose/recipes/`, then the GitHub repository named by `GOOSE_RECIPE_GITHUB_REPO`. `goose recipe list` shows them, and `goose recipe validate` checks a recipe file. ([storing recipes guide](https://goose-docs.ai/docs/guides/recipes/storing-recipes.md), [CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md))

## Plugins and hooks

A plugin is a directory that can carry skills, hooks or both. Plugins live in `~/.agents/plugins/<name>/` or `<project>/.agents/plugins/<name>/`. A hook is a local command that goose runs at a lifecycle event, and a plugin declares its hooks in `hooks/hooks.json`. Goose follows the Open Plugins hooks specification. ([hooks guide](https://goose-docs.ai/docs/guides/context-engineering/hooks.md), [CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md))

| Events | Can block | Source |
|---|---|---|
| `PreToolUse`, `Stop` | Yes | [hooks guide](https://goose-docs.ai/docs/guides/context-engineering/hooks.md) |
| `SessionStart`, `SessionEnd`, `UserPromptSubmit`, `PreToolUseResult`, `PostToolUse`, `PostToolUseFailure`, `BeforeReadFile`, `AfterFileEdit`, `BeforeShellExecution`, `AfterShellExecution` | No | [hooks guide](https://goose-docs.ai/docs/guides/context-engineering/hooks.md) |
| `SubagentStart`, `SubagentStop` | Not emitted by goose | [hooks guide](https://goose-docs.ai/docs/guides/context-engineering/hooks.md) |

A `PreToolUse` hook blocks a tool call by exiting with code 2, in which case goose takes the reason from standard error, or by printing `{"decision":"block"}` to standard output. A failing hook blocks nothing unless its `on_failure` is `block`, so set that for any policy you depend on. `goose plugin install` takes a git repository URL and puts the plugin in `~/.agents/plugins/<plugin-name>/`. Hooks run local commands, so install only plugins you trust. ([hooks guide](https://goose-docs.ai/docs/guides/context-engineering/hooks.md), [CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md))

## Extensions and MCP servers

An extension is a set of tools that goose can call. Extensions are entries under `extensions:` in `config.yaml`, of type `builtin`, `platform`, `stdio` or `streamable_http`. SSE is not supported; migrate old SSE entries to `streamable_http`. `available_tools` restricts which tools of an extension are loaded. `--with-extension` and `--with-streamable-http-extension` add a server for one run. ([config files guide](https://goose-docs.ai/docs/guides/config-files.md))

| Kind | Extensions or settings | Source |
|---|---|---|
| Built-in | Developer (on by default; tools `shell`, `write`, `edit`, `tree` and `read_image`), Computer Controller, Memory, Tutorial and Auto Visualiser. | [extensions guide](https://goose-docs.ai/docs/getting-started/using-extensions.md), [Developer extension guide](https://goose-docs.ai/docs/mcp/developer-mcp.md) |
| Platform | Analyze, Extension Manager, Skills and Summon are on by default. The others are Apps, Chat Recall, Code Mode, Todo and Top of Mind. | [extensions guide](https://goose-docs.ai/docs/getting-started/using-extensions.md) |
| MCP server over stdio | Type `stdio` with `cmd`, `args`, `envs`, `env_keys` and `timeout`. The timeout is in seconds; the examples use 300. | [config files guide](https://goose-docs.ai/docs/guides/config-files.md) |
| Remote MCP server | Type `streamable_http` with `uri` and `headers`. | [config files guide](https://goose-docs.ai/docs/guides/config-files.md) |

## Providers and models

A provider is the service that serves the model. `GOOSE_PROVIDER` takes a provider id and `GOOSE_MODEL` a model id that the provider accepts. An ACP provider runs another coding agent, such as Claude Code, behind goose, and goose passes its extensions to that agent as MCP servers. ([config files guide](https://goose-docs.ai/docs/guides/config-files.md), [ACP providers guide](https://goose-docs.ai/docs/guides/acp-providers.md))

| Provider id | Credentials and settings | Notes | Source |
|---|---|---|---|
| `anthropic` | `ANTHROPIC_API_KEY`; optional `ANTHROPIC_HOST` (default `https://api.anthropic.com`). | Lists models from `/v1/models` and uses Anthropic API model ids unchanged. The built-in default in v1.64.0 is `claude-sonnet-5-5`. | [anthropic.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-providers/src/anthropic.rs) |
| `aws_bedrock` | AWS variables, set before goose starts: `AWS_PROFILE`; or `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and `AWS_REGION`; or `AWS_BEARER_TOKEN_BEDROCK` with `AWS_REGION`, `AWS_DEFAULT_REGION` or `AWS_PROFILE`. | The default model is `us.anthropic.claude-sonnet-4-5-20250929-v1:0`. Prompt caching for Claude is off unless `BEDROCK_ENABLE_CACHING=true`, although the providers page lists Bedrock under automatic caching. `BEDROCK_DISABLE_STREAMING=true` switches to blocking Converse calls. | [providers guide](https://goose-docs.ai/docs/getting-started/providers.md), [bedrock.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/providers/bedrock.rs) |
| `azure_openai` | `AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_DEPLOYMENT_NAME`; optional `AZURE_OPENAI_API_KEY` or `AZURE_OPENAI_AD_TOKEN`. | Authentication order: Entra ID token, then API key, then the Azure CLI credential chain (`az login`). | [providers guide](https://goose-docs.ai/docs/getting-started/providers.md) |
| `azure_foundry` | `AZURE_FOUNDRY_ENDPOINT` (required); optional `AZURE_FOUNDRY_API_KEY`, `AZURE_FOUNDRY_AD_TOKEN` and `AZURE_FOUNDRY_API_VERSION`; `AZURE_FOUNDRY_MODEL` for MaaS endpoints. | Connects to Azure AI Foundry (Microsoft Foundry) deployments. Deployments published by Anthropic are routed to `/anthropic/v1/messages`. Discovered deployments carry no price. | [Azure AI Foundry guide](https://goose-docs.ai/docs/guides/azure-foundry-provider.md) |
| `github_copilot` | Login is a GitHub device flow run through `goose configure`, with no API key. The token is read from the secret `GITHUB_COPILOT_TOKEN`. | The default model is `gpt-4.1`. The known-model list uses dotted Claude names such as `claude-sonnet-4.6` and `claude-opus-4.7`, and has no Claude 5.x entry. | [githubcopilot.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/providers/githubcopilot.rs) |
| `claude-acp` | A working, authenticated `claude` CLI and the npm adapter `@agentclientprotocol/claude-agent-acp`. | Models `default`, `sonnet` and `haiku`. `GOOSE_MODE` maps to the agent's own permission mode: `auto` to `bypassPermissions`, `smart_approve` to `acceptEdits`, `approve` to `default`. The docs page also lists `codex-acp`, `amp-acp`, `pi-acp` and `cursor-agent`; native ACP for Cursor Agent (#14336) is still queued on `main`. | [ACP providers guide](https://goose-docs.ai/docs/guides/acp-providers.md), [PR #14184](https://github.com/aaif-goose/goose/pull/14184) |
| `copilot-acp` | The GitHub Copilot CLI: the `copilot` binary from the npm package `@github/copilot`, logged in. | Registered in v1.64.0 but not documented. It maps `auto`, `approve` and `smart_approve` to the same agent mode, so `GOOSE_MODE` gives no approval control. | [copilot_acp.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/providers/copilot_acp.rs) |
| `claude-code`, `codex`, `gemini-cli`, `gemini_oauth` | | Deprecated CLI pass-through providers. Use `claude-acp` or `codex-acp` in place of the first two. Gemini has no ACP successor: use the Google provider with a Gemini API key or Vertex AI. | [CLI providers guide](https://goose-docs.ai/docs/guides/cli-providers.md) |

### Model catalog and fallback

Goose takes a model's output limit, context window, thinking mode, temperature support and price from a model catalog. One copy is compiled into the binary. At startup a background task refreshes it from `https://models.dev/api.json`, with a 15-second timeout, and caches the result in the goose data directory. The catalog built into v1.64.0 ends, for Anthropic, at `claude-sonnet-5.5`, `claude-opus-5.5`, `claude-haiku-5.5` and `claude-fable-5.2`. For a Claude model, what goose sends depends on whether the catalog knows the model. ([model_catalog.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/model_catalog.rs), [canonical/registry.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/canonical/registry.rs))

| Request setting | Model in the catalog | Model not in the catalog | Source |
|---|---|---|---|
| Output tokens | The catalog value. | 4,096 (also seen in a test run). | [model.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/model.rs) |
| Context limit | The catalog value. | 128,000 (read from the source, not seen in a run). | [model.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/model.rs) |
| Thinking | Adaptive thinking with a summarised display and `output_config.effort`, which is `high` unless `GOOSE_THINKING_EFFORT` is set. | Nothing is sent, so `GOOSE_THINKING_EFFORT` has no effect. | [formats/anthropic.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/formats/anthropic.rs), [model_catalog.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/model_catalog.rs) |
| Temperature | Left out where the catalog says the model does not support it. | A configured temperature is passed through. | [formats/anthropic.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/formats/anthropic.rs) |
| Thinking-block binding | `block_binding` with `prefix_mismatch_behavior` set to `drop_block`, plus the beta header `thinking-binding-controls-2026-08-01`. | Not sent. | [formats/anthropic.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/formats/anthropic.rs) |

### Claude Sonnet 5.6 with v1.64.0

Anthropic's migration guide gives the model id `claude-sonnet-5-6` for the Claude API and for Microsoft Foundry, and `global.anthropic.claude-sonnet-5-6` for Amazon Bedrock (`bedrock-runtime`). Thinking cannot be turned off. A request that carries `temperature`, `top_p` or `top_k` gets a 400 error, even at the default values. The model is newer than v1.64.0 (see Third-party reports), so goose knows it only after a catalog refresh has succeeded. ([Sonnet 5.6 migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide), [model_catalog.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/model_catalog.rs))

- **Cold start.** A fresh container or a fresh `GOOSE_PATH_ROOT` starts with an empty cache every time, and no documented setting turns the refresh off or waits for it. In a test run on v1.64.0 with a cold cache, the first request carried `max_tokens` 4096 and no thinking settings. The next request of the same run, sent after the download had landed, carried adaptive thinking, effort `high` and `block_binding`, still with `max_tokens` 4096. A second run with a warm cache sent `max_tokens` 128000. One run can therefore mix two request configurations. To avoid this, pre-seed the `data/model_catalog` folder of the root with `models_dev_api.json` and `models_dev_api.etag`, or reuse a warmed root, and set `GOOSE_MAX_TOKENS`. ([model_catalog.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/model_catalog.rs))
- **musl build.** It has no refresh, so it never learns the model. It stays at 4,096 output tokens and a 128,000-token context, with no thinking or effort settings. Use a glibc-based image for Sonnet 5.6 work. ([Linux build workflow](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/.github/workflows/build-cli-linux.yml))
- **Temperature and effort.** Do not set `GOOSE_TEMPERATURE` or a recipe `temperature`: goose strips the value only for models that its catalog marks as not supporting it. Goose sends effort `high` when `GOOSE_THINKING_EFFORT` is unset, so set the variable explicitly to keep runs comparable across harnesses. ([formats/anthropic.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/formats/anthropic.rs), [Sonnet 5.6 migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide))
- **Changed history.** Sonnet 5.6 checks that nothing before a returned thinking block has changed. An edited system prompt, tool list or earlier message returns a 400 error unless the request sets `drop_block`. Anthropic calls `drop_block` a stopgap, because dropping blocks can raise output tokens. Goose does rewrite history, through tool-output summarising and compaction, and it sends `drop_block` only once the model is in its catalog. ([Sonnet 5.6 migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide), [formats/anthropic.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/formats/anthropic.rs))
- **Explicit limits.** The docs examples `GOOSE_MAX_TOKENS=16000` and `GOOSE_CONTEXT_LIMIT=200000` raise the limits only against the fallback of 4,096 and 128,000. Once goose knows `claude-sonnet-5-6`, the same values lower its limits, and a context limit of 200,000 moves auto-compaction from 225,000 to 160,000 tokens. Choose the values on purpose and record them with each result. ([environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md))

## Sessions and logs

Sessions and their token usage are stored in SQLite, and the most recent provider requests are kept as JSON lines; the table under Configuration files and secrets gives the paths. `goose session export` writes a session as markdown, JSON, YAML or HTML, and `goose session list` can print JSON. `goose session import` reads a session from JSON or from a Claude Code, Codex or Pi `.jsonl` file. ([logs guide](https://goose-docs.ai/docs/guides/logs.md), [CLI commands guide](https://goose-docs.ai/docs/guides/goose-cli-commands.md), [cli.rs at v1.64.0](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/cli.rs))

Auto-compaction summarises the conversation when it nears the context limit. It starts at the lower of two values: `GOOSE_AUTO_COMPACT_THRESHOLD` times the context window, and `GOOSE_AUTO_COMPACT_TOKEN_LIMIT`. The defaults are 80% and 225,000 tokens. A threshold of `0.0` turns it off, and the token limit does not turn it back on. `/compact` runs it by hand. Goose also summarises older tool outputs in the background (`GOOSE_TOOL_CALL_CUTOFF`), and a headless run summarises automatically when it still exceeds the limit. ([context management guide](https://goose-docs.ai/docs/guides/sessions/smart-context-management.md))

## Benchmarking

v1.64.0 has no `goose bench` command. The repository ships `evals/harbor`: `cmd.py`, with the subcommands `run`, `list`, `show`, `task`, `compare`, `rm` and `pull`, and `GooseBinaryAgent`, an adapter for the Harbor benchmark runner that uploads a goose binary into each task container. The host needs `uv`, Docker and `rsync`. Defaults: dataset `terminal-bench/terminal-bench-2`, model `anthropic/claude-sonnet-4-6`, extensions `developer,todo`, concurrency 4 and 100 turns at most. The README reports 50.6% for stock goose and 57.3% with Code Mode on the 89 tasks, and it mentions Harbor's own built-in Goose harness. ([Harbor README](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/evals/harbor/README.md))

The adapter shows how the maintainers set up a container run. It turns usage telemetry off, copies a host CA bundle into the container and passes it as `SSL_CERT_FILE`, and gives each task container a fresh `GOOSE_PATH_ROOT`, which means a cold model catalog for every task. ([Harbor adapter](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/evals/harbor/agent.py), [model_catalog.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/model_catalog.rs))

Run the benchmark tooling against a local goose binary, from a checkout of the goose repository ([Harbor README](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/evals/harbor/README.md)):

```bash
./evals/harbor/cmd.py run /path/to/goose --job-name my-run
```

## Security advisories

Goose has four GitHub security advisories, all rated High. Three were fixed in 1.61.1, released on 2026-11-26, so do not pin below that version. The advisories say that an upgrade does not clean sessions that were already imported, reopened or forked on an affected version. Treat session files from other people, shared recipes and cloned repositories as untrusted input. `goose session import` is the code path behind GHSA-5pvv-4hwj-j3mj, so import only your own files. v1.64.0 itself adds sanitising of Unicode tags in MCP tool definitions at discovery (#14059). ([security advisories](https://github.com/aaif-goose/goose/security/advisories), [cli.rs at v1.64.0](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/cli.rs))

| Advisory | Problem | Affected versions | Fixed in | Source |
|---|---|---|---|---|
| GHSA-422j-768j-jmgx | Template injection through recipe parameters when an ACP session loads; it runs shell commands. | 1.55.0 to 1.61.0 | 1.61.1 | [security advisories](https://github.com/aaif-goose/goose/security/advisories) |
| GHSA-5pvv-4hwj-j3mj | Forged tool approvals in an imported session run shell commands when the session is opened. | Below 1.61.1 | 1.61.1 | [security advisories](https://github.com/aaif-goose/goose/security/advisories) |
| GHSA-48cx-gcc2-3hmh | goose Desktop loads `.env` from the working directory. | 1.0.0 to 1.61.0 | 1.61.1 | [security advisories](https://github.com/aaif-goose/goose/security/advisories) |
| GHSA-r5pp-p5r8-466r (CVE-2026-72718) | `goose review` ran a git `core.fsmonitor` command set by an attacker. | Not given here | 1.44.0 | [security advisories](https://github.com/aaif-goose/goose/security/advisories) |

## Third-party reports

- models.dev lists `claude-sonnet-5-6` for Anthropic with a release date of 2026-12-21, four days after goose v1.64.0. It records reasoning with effort levels only and no on/off toggle, no temperature support, a 1,000,000-token context and a 128,000-token output limit. The models.dev repository gives the default effort as medium, while goose sends `high` by default. The site also lists the Amazon Bedrock ids `us.anthropic.claude-sonnet-5-6`, `global.anthropic.claude-sonnet-5-6` and `in.anthropic.claude-sonnet-5-6`, and the GitHub Copilot id `claude-sonnet-5.6`. The model list built into goose's `github_copilot` provider stops at `claude-opus-4.7`. ([models.dev](https://models.dev/api.json), [formats/anthropic.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/formats/anthropic.rs), [githubcopilot.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/providers/githubcopilot.rs))
- The Homebrew formula page shows `block-goose-cli` at 1.64.0 with Linux bottles as well. The formula conflicts with the `goose` and `goose-lang` formulae. ([Homebrew formula page](https://formulae.brew.sh/formula/block-goose-cli))

## Advice that is now out of date

| Older advice | What holds now | Source |
|---|---|---|
| Use `github.com/block/goose` and `block.github.io/goose`. | Both redirect. The repository is `aaif-goose/goose` and the docs are at `goose-docs.ai`. | [move announcement](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/documentation/blog/2026-04-07-goose-moves-to-aaif/index.md) |
| Set lead/worker or planner models with variables whose names start with `GOOSE_LEAD` or `GOOSE_PLANNER`. | Gone in v1.64.0. Use `GOOSE_SUBAGENT_PROVIDER` and `GOOSE_SUBAGENT_MODEL`, or recipe settings. | [subagents guide](https://goose-docs.ai/docs/guides/context-engineering/subagents.md) |
| Use chat mode. | Retired. The value is parsed as `approve`. | [goose_mode.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/oi-kit-provider-types/src/goose_mode.rs) |
| Exclude files with `.gooseignore`. | No such feature exists: the string appears nowhere in the v1.64.0 source or docs. | [import_files.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/hints/import_files.rs) |
| Benchmark with `goose bench`. | The command is gone. Use `evals/harbor`. | [Harbor README](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/evals/harbor/README.md) |
| Configure extensions of type SSE. | Not supported. Migrate to `streamable_http`. | [config files guide](https://goose-docs.ai/docs/guides/config-files.md) |
| Use the CLI pass-through providers `claude-code`, `codex`, `gemini-cli` or `gemini_oauth`. | Deprecated. Use `claude-acp` or `codex-acp`; for Gemini use the Google provider. | [CLI providers guide](https://goose-docs.ai/docs/guides/cli-providers.md) |
| Put API keys in `config.yaml`. | Ignored. Use the provider's environment variable or the secret store. | [config files guide](https://goose-docs.ai/docs/guides/config-files.md) |
| Control thinking with `CLAUDE_THINKING_TYPE`. | A legacy alias. Goose reads `GOOSE_THINKING_EFFORT` first. | [config/base.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/config/base.rs) |
| Set `GOOSE_CONTEXT_STRATEGY`, as the headless block in the docs does. | The v1.64.0 code never reads it. | [headless tutorial](https://goose-docs.ai/docs/tutorials/headless-goose.md) |
| Copy the model id `claude-sonnet-4-5-20250929` from the docs example. | Anthropic lists Claude Sonnet 4.5 as retired, except on Amazon Bedrock. Use a current id. | [environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md) |
| Rely on a built-in default model. | v1.64.0 still has defaults (`claude-sonnet-5-5`, a Bedrock default, `gpt-4.1`). PR #14184 removes them in the next release. | [PR #14184](https://github.com/aaif-goose/goose/pull/14184) |
| Pull the `latest` container image to get the stable release. | `latest` follows `main`. Pin a version tag such as `1.64.0`. | [image tags](https://github.com/aaif-goose/goose/pkgs/container/goose/versions?filters%5Bversion_type%5D=tagged) |

## Not verified

- Running `claude-sonnet-5-6` through Amazon Bedrock, Azure AI Foundry or GitHub Copilot with v1.64.0 was not tested. A 400 error from changed history, while the model is missing from the catalog, is a possible failure, not an observed one. ([Sonnet 5.6 migration guide](https://platform.claude.com/docs/en/models/sonnet-5-6/migration-guide))
- The exit status of `goose run` is not documented for three cases: the turn limit is reached, recipe retries are exhausted, or the response schema is not met. ([session/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/mod.rs))
- `GOOSE_PROVIDER__TYPE`, `GOOSE_PROVIDER__HOST` and `GOOSE_PROVIDER__API_KEY` are documented, but no reference to them was found in the v1.64.0 source. Whether they still work was not checked. ([environment variables guide](https://goose-docs.ai/docs/guides/environment-variables.md))
- It is not established which certificate variables the HTTP stack honours. `GOOSE_CA_CERT_PATH` is in the source but not in the docs, and the Harbor adapter passes `SSL_CERT_FILE`. ([config/tls.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/config/tls.rs), [Harbor adapter](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/evals/harbor/agent.py))
- It is unknown whether the JSON token totals include subagent usage, and whether sessions on ACP providers report tokens or cost at all. ([session/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose-cli/src/session/mod.rs))
- No procedure is documented for the GitHub Copilot device-flow login in an unattended container. The token is read from the `GITHUB_COPILOT_TOKEN` secret. ([githubcopilot.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/providers/githubcopilot.rs))
- The semantics of `permission.yaml` beyond the three per-tool levels are not documented. The format and loading rules of custom agent definitions were not checked; only the move of the `~/.agents` agent folder under `GOOSE_PATH_ROOT` was seen. ([tool permissions guide](https://goose-docs.ai/docs/guides/managing-tools/tool-permissions.md), [skills/mod.rs](https://raw.githubusercontent.com/aaif-goose/goose/v1.64.0/crates/goose/src/skills/mod.rs))
- A goose 2.0 consolidation (a TypeScript terminal UI, a Tauri desktop app, removal of the old Rust CLI) was reportedly announced in April 2026. Neither the announcement nor its current status was checked, so no source is linked here.
- Reported but not re-checked: a stray log line on standard output makes a hook count as no decision, and a bare `*` matcher is an invalid regex whose rule is skipped silently; every declared recipe parameter must be used, optional ones need defaults, and `retry` resets the conversation before each attempt; the `keyring: false` line in the CI tutorial's config matches no key in the v1.64.0 source. ([hooks guide](https://goose-docs.ai/docs/guides/context-engineering/hooks.md), [recipe reference](https://goose-docs.ai/docs/guides/recipes/recipe-reference.md), [CI/CD tutorial](https://goose-docs.ai/docs/tutorials/cicd.md))
