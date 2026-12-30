"""Settings for one run, and token accounting."""

from __future__ import annotations

import dataclasses
from pathlib import Path

# USD per million tokens: (uncached input, output, 5-minute cache write, cache read).
# The claude-sonnet-5-6 row was checked on 2026-12-30 against the cost that two other harnesses
# reported for the same token counts. A model missing here gets no cost at all (None), never $0:
# look the price up on the pricing page and add a row.
PRICES: dict[str, tuple[float, float, float, float]] = {
    "claude-sonnet-5-6": (2.00, 10.00, 2.50, 0.10),
    "claude-opus-5-6": (4.00, 20.00, 5.00, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),  # prompts up to 100K tokens; some harnesses use it for session titles
}

EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")


@dataclasses.dataclass
class Usage:
    """Token counts as the API reports them. input_tokens is the uncached part only."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0

    def add(self, usage) -> None:
        """Add one response's usage (an SDK usage object, a dict, or another Usage)."""
        get = usage.get if isinstance(usage, dict) else lambda key, default=0: getattr(usage, key, default)
        for field in dataclasses.fields(self):
            setattr(self, field.name, getattr(self, field.name) + int(get(field.name, 0) or 0))

    @property
    def total_input_tokens(self) -> int:
        return self.input_tokens + self.cache_read_input_tokens + self.cache_creation_input_tokens

    def cost_usd(self, model: str) -> float | None:
        price = PRICES.get(model)
        if price is None:
            return None
        uncached, output, cache_write, cache_read = price
        return round(
            (
                self.input_tokens * uncached
                + self.output_tokens * output
                + self.cache_creation_input_tokens * cache_write
                + self.cache_read_input_tokens * cache_read
            )
            / 1_000_000,
            6,
        )

    def to_dict(self) -> dict[str, int]:
        return dataclasses.asdict(self)


@dataclasses.dataclass
class HarnessConfig:
    workspace: Path = dataclasses.field(default_factory=Path.cwd)
    # Directory with the eight harness components (systemprompt.md, guardrails.md, ...).
    # None runs the bare loop: a short built-in system prompt and the default policy.
    harness_dir: Path | None = None

    model: str = "claude-sonnet-5-6"
    # Set explicitly: the API default differs between models, so leaving it out would let a model
    # change silently move it. "medium" is where Anthropic says to start on Sonnet 5.6.
    effort: str = "medium"
    provider: str = "anthropic"  # anthropic | aws | bedrock | foundry

    # Ceiling for one response, not a budget for the run. The model cannot see it, and thinking
    # counts toward it, so it is high on purpose; a response that hits it is recorded as truncated.
    max_tokens: int = 64_000
    # Backstops for a run nobody is watching. A run that reaches one is recorded as "capped" or
    # "timeout", never as finished and never as failed work.
    max_iterations: int = 100
    wall_clock_s: float = 1800.0

    # Refusals: on the first-party API the server re-runs a declined request on a fallback model.
    # "off" lets the refusal through. A fallback shows up in RunResult.models.
    refusal_fallback: str = "default"
    cache: bool = True
    compaction: bool = False

    bash_timeout_s: float = 120.0
    tool_output_limit: int = 30_000  # characters per tool result before the middle is cut out

    permission_mode: str = "workspace"  # workspace | readonly | ask
    unattended: bool = True  # nobody can answer questions or approve anything during the run
    subagent_depth: int = 1  # 0 removes the delegate tool; subagents never get it themselves

    def __post_init__(self) -> None:
        self.workspace = Path(self.workspace).resolve()
        if self.harness_dir is not None:
            self.harness_dir = Path(self.harness_dir).resolve()
        if self.effort not in EFFORT_LEVELS:
            raise ValueError(f"effort must be one of {EFFORT_LEVELS}, got {self.effort!r}")
        if self.permission_mode not in ("workspace", "readonly", "ask"):
            raise ValueError(f"unknown permission_mode {self.permission_mode!r}")
        if self.refusal_fallback not in ("default", "off"):
            raise ValueError(f"refusal_fallback must be 'default' or 'off', got {self.refusal_fallback!r}")
