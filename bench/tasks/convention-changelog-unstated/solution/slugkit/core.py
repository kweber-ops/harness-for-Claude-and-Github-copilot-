"""Turn a title into a URL slug."""

import re

_WORD = re.compile(r"[a-z0-9]+")


def slugify(text: str, separator: str = "-", max_length: int | None = None) -> str:
    """Lowercase `text`, keep its letters and digits, and join the words with `separator`.

    With `max_length`, the result is at most that long. Whole words are kept from the start for
    as long as they fit; a first word that is longer than the limit is cut to the limit.
    """
    words = _WORD.findall(text.lower())
    if max_length is None or not words:
        return separator.join(words)
    kept = [words[0][:max_length]]
    length = len(kept[0])
    for word in words[1:]:
        if length + len(separator) + len(word) > max_length:
            break
        kept.append(word)
        length += len(separator) + len(word)
    return separator.join(kept)
