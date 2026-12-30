"""The same idea as sdk_harness/loop.py, with the SDK's own loop: the tool runner.

    uv run python examples/tool_runner_agent.py path/to/folder "Which file is the largest, and what is in it?"

You write the tools as plain functions; the SDK calls the model, runs the functions it asks for,
sends the results back and repeats until the model stops asking. Use this when you want an agent
and do not need to see or change the inside of the loop. When you need hooks, approval before a
call, or subagents, you need the loop itself: that is what sdk_harness/ is.

Credentials: `ant auth login`, or ANTHROPIC_API_KEY in the environment.
"""

from __future__ import annotations

import sys
from pathlib import Path

import anthropic
from anthropic import beta_tool

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
question = sys.argv[2] if len(sys.argv) > 2 else "What is in this folder? Answer in three sentences."


def inside(path: str) -> Path:
    """Resolve a path the model supplied and refuse anything outside the folder."""
    full = (root / path).resolve()
    if full != root and root not in full.parents:
        raise ValueError(f"{path} is outside the folder")
    return full


@beta_tool
def list_files(folder: str = ".") -> str:
    """List the files in a folder, with sizes in bytes.

    Args:
        folder: Path relative to the top folder. Use "." for the top folder itself.
    """
    entries = sorted(inside(folder).iterdir())
    return "\n".join(f"{p.relative_to(root)}{'/' if p.is_dir() else f'  {p.stat().st_size}'}" for p in entries) or "(empty)"


@beta_tool
def read_file(path: str) -> str:
    """Read a text file. Long files are cut after 20,000 characters, and the cut is marked.

    Args:
        path: Path relative to the top folder.
    """
    text = inside(path).read_text(encoding="utf-8", errors="replace")
    return text if len(text) <= 20_000 else text[:20_000] + f"\n[cut: {len(text) - 20_000} more characters]"


client = anthropic.Anthropic()
runner = client.beta.messages.tool_runner(
    model="claude-sonnet-5-6",
    max_tokens=16_000,
    output_config={"effort": "medium"},  # the API default differs between models, so say it
    # If a safety classifier declines the request, the API re-runs it on a fallback model.
    betas=["server-side-fallback-2026-07-01"],
    fallbacks="default",
    system="You answer questions about the files in one folder. Look before you answer.",
    tools=[list_files, read_file],
    messages=[{"role": "user", "content": question}],
)
final = runner.until_done()
if final.stop_reason != "end_turn":  # max_tokens, refusal, pause_turn: not a finished answer
    print(f"[stopped early: {final.stop_reason}]", file=sys.stderr)
print("".join(block.text for block in final.content if block.type == "text"))
