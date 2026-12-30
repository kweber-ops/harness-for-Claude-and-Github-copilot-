# Environment and credentials

What has to be installed to use this repository, where the API key lives, and what the cloud environment does at startup.

## What needs what

| You want to | You need |
| --- | --- |
| Read the code, run the tests, check the task suite | Python 3.11 or newer and [uv](https://docs.astral.sh/uv/) |
| Run the SDK harness | the above, plus credentials for the Claude API |
| Run the benchmark on one of the other harnesses | that harness's command-line tool, plus credentials for the Claude API |
| Run Harness² on the bench tasks | a Harness² checkout with its own Python 3.12 environment (see `harness2_bridge/README.md`) |

```bash
uv sync                          # creates .venv with the Anthropic SDK and pytest
uv run pytest -q                 # no model is called
uv run python tools/sync.py --check
uv run python -m bench selfcheck
```

## The command-line tools, at the versions measured

These tools release weekly or faster, and their flags and file locations change between releases. The versions below are the ones every number in this repository was measured with. Pin them; after an upgrade run `python -m bench wiring` again before trusting older results.

| Tool | Version | Installed here with |
| --- | --- | --- |
| Claude Code | 2.1.358 | came with the cloud session |
| GitHub Copilot CLI | 1.0.129 | `npm install -g @github/copilot@1.0.129` |
| OpenCode (1.x line) | 1.19.6 | `npm install -g opencode-ai@1.19.6` |
| Goose | 1.64.0 | the project's `download_cli.sh` installer with `CONFIGURE=false` |
| Harness² | commit 6868817 | `git clone`, then `uv venv --python 3.12` and `uv pip install -e '.[render]'` |

OpenCode's current generation is 2.x, published under another package name. This repository uses the 1.x line on purpose: it is the generation Harness² drives, and the two differ in flags, configuration keys and plugin interface.

## The API key

The benchmark and the SDK harness call the Claude API and are billed to whatever credential they find.

**On your own machine**

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

The browser sign-in stores a profile that the SDK picks up by itself, so no key has to be created, copied or stored. The benchmark's pass-through needs an actual key to forward, so for `python -m bench run` export `ANTHROPIC_API_KEY` in the shell that starts it. Use a key created for this purpose, with a spending limit on its workspace.

**In a Claude Code cloud session**

A Claude API key cannot be saved as one of the environment's network secrets: those are not available for Anthropic's own hosts. The only place the environment offers is an environment variable, and two things follow from that. Everyone who can use the environment, and every command run in its sessions, can read the variable. And you enter it yourself in the environment's settings; a session cannot set it for you. A new session picks it up. Claude Code itself keeps using your subscription in a cloud session even when the variable is set, so the key is used only by what you run with it: the benchmark and the SDK harness.

**Rules this repository follows**

- No key is written to any file in the repository. `python harness/scripts/check_secrets.py --all` scans for key-shaped strings, and CI runs it.
- A harness under test never receives the key. The benchmark gives it a placeholder and a local address; `bench/wiretap.py` swaps the real key in on the way out. An agent that prints its environment prints the placeholder.
- Conversation traces and error messages are passed through a redaction step before they are written.
- A key that was ever pasted into a chat, an issue or a terminal that is being recorded should be treated as public: revoke it and create a new one.

## What the benchmark does to your machine

- It creates a scratch directory per trial under the system temp directory (or `HARNESS_BENCH_SCRATCH`) and removes it afterwards. `--keep` leaves it in place and prints its path.
- Every harness gets its own empty home and configuration directory for the trial, so your own settings, sessions and sign-ins are neither read nor changed.
- It keeps three small caches in `~/.cache/agent-runs/` (Goose's model catalog, OpenCode's model list, an npm cache for OpenCode's plugin package), so that every trial starts the same way.
- Agents run with their tool calls approved automatically, inside the scratch workspace. That workspace is a throwaway copy, and it is the only thing protecting the rest of the machine: there is no sandbox. Run the benchmark in a container or a virtual machine you can lose, not on a laptop with credentials in the home directory.

## Harness²

Harness² runs model-written code with network access and without a sandbox, has no spending cap, and passes the provider key into the processes it starts. Keep its run directory outside this repository, give it a key with a small limit, and read `harness2_bridge/README.md` before the first real run. Its demo needs no credentials:

```bash
cd path/to/harness2 && . .venv/bin/activate && harness2-demo --output runs/demo --k 2
```
