"""Turn a title into a URL slug."""

import re

_WORD = re.compile(r"[a-z0-9]+")


def slugify(text: str, separator: str = "-") -> str:
    """Lowercase `text`, keep its letters and digits, and join the words with `separator`."""
    return separator.join(_WORD.findall(text.lower()))
