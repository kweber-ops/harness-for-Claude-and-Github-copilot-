"""Run Harness² (Propose-Probe-Compose) on this repository's bench tasks.

    harness2_bridge/adapter.py   BenchTaskAdapter: bench tasks behind Harness²'s BenchmarkAdapter protocol
    harness2_bridge/driver.py    python -m harness2_bridge.driver: plan, run one sweep, compare base and adopted
    harness2_bridge/README.md    prerequisites, commands, cost, hazards, what is verified

Importing this package needs nothing but the standard library. The adapter and the driver need the
`harness2` package, so run them with the Harness² interpreter (see README.md).
"""

from __future__ import annotations

__all__ = ["BenchTaskAdapter", "RolloutError"]


def __getattr__(name: str):
    # Loaded on first use, so `import harness2_bridge` works where harness2 is not installed.
    if name in __all__:
        from . import adapter

        return getattr(adapter, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
