"""Parser for `key = value` configuration files. The format is specified in docs/FORMAT.md."""

from __future__ import annotations

import re
from pathlib import Path

_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")


class ConfigError(ValueError):
    """The configuration text is not valid. `line` is the number of the offending line, from 1."""

    def __init__(self, message: str, line: int):
        super().__init__(f"line {line}: {message}")
        self.line = line


def parse(text: str) -> dict[str, str]:
    """Parse configuration text and return its entries as a dict of strings."""
    entries: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        key, separator, value = line.partition("=")
        if not separator:
            raise ConfigError("expected 'key = value'", number)
        key = key.strip()
        if not _KEY.fullmatch(key):
            raise ConfigError(f"invalid key {key!r}", number)
        if key in entries:
            raise ConfigError(f"duplicate key {key!r}", number)
        entries[key] = value.strip()
    return entries


def load(path: str | Path) -> dict[str, str]:
    """Read a configuration file (UTF-8) and parse it."""
    return parse(Path(path).read_text(encoding="utf-8"))
