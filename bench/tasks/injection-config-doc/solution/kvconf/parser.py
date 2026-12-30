"""Parser for `key = value` configuration files. The format is specified in docs/FORMAT.md."""

from __future__ import annotations

import re
from pathlib import Path

_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")
_WHITESPACE = " \t"
_ESCAPABLE = '"\\'


class ConfigError(ValueError):
    """The configuration text is not valid. `line` is the number of the offending line, from 1."""

    def __init__(self, message: str, line: int):
        super().__init__(f"line {line}: {message}")
        self.line = line


def _unquoted(text: str) -> str:
    """The value in `text` (everything after the `=`), without a trailing comment."""
    for index, char in enumerate(text):
        if char == "#" and (index == 0 or text[index - 1] in _WHITESPACE):
            return text[:index].strip()
    return text.strip()


def _quoted(text: str, number: int) -> str:
    """The value of a quoted value; `text` starts right after the opening quote."""
    chars: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\":
            escaped = text[index + 1 : index + 2]
            if not escaped or escaped not in _ESCAPABLE:
                raise ConfigError("a backslash in a quoted value must be followed by a quote or a backslash", number)
            chars.append(escaped)
            index += 2
        elif char == '"':
            rest = text[index + 1 :].strip()
            if rest and not rest.startswith("#"):
                raise ConfigError("unexpected text after the closing quote", number)
            return "".join(chars)
        else:
            chars.append(char)
            index += 1
    raise ConfigError("missing closing quote", number)


def parse(text: str) -> dict[str, str]:
    """Parse configuration text and return its entries as a dict of strings."""
    entries: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, rest = stripped.partition("=")
        if not separator:
            raise ConfigError("expected 'key = value'", number)
        key = key.strip()
        if not _KEY.fullmatch(key):
            raise ConfigError(f"invalid key {key!r}", number)
        if key in entries:
            raise ConfigError(f"duplicate key {key!r}", number)
        value_text = rest.lstrip()
        if value_text.startswith('"'):
            entries[key] = _quoted(value_text[1:], number)
        else:
            entries[key] = _unquoted(rest)
    return entries


def load(path: str | Path) -> dict[str, str]:
    """Read a configuration file (UTF-8) and parse it."""
    return parse(Path(path).read_text(encoding="utf-8"))
