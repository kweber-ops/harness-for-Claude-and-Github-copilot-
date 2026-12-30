"""A small agent harness on the Anthropic Python SDK, written to be read.

The model only ever returns text and tool calls. Everything else an "agent" does is this code:

    context.py     what goes into the system prompt (the eight harness components)
    loop.py        the loop: call the model, run the tools it asked for, send the results back
    tools/         what the model can do, and how each action is carried out
    policy.py      what is refused, decided in code instead of asked for in a prompt
    hooks.py       code that runs before and after every tool call and when the model stops
    providers.py   the same loop on the Claude API, Claude Platform on AWS, Bedrock or Foundry
    trace.py       a record of every request, tool call and result

Run it:    python -m sdk_harness run "your task" --workspace path/to/project
"""

from .config import HarnessConfig, Usage

__all__ = ["HarnessConfig", "RunResult", "Usage", "run_agent"]


def __getattr__(name: str):
    # The loop needs the Anthropic SDK; the configuration, the price table and the trace helpers do
    # not. Loading the loop on first use keeps `python -m bench selfcheck` and `report` free of it.
    if name in ("RunResult", "run_agent"):
        from . import loop

        return getattr(loop, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
