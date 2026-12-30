"""Fill in notice templates such as "Dear {name|trim|title}, your order has shipped."."""

from __future__ import annotations

import re

from .generated.filters import FILTERS

_FIELD = re.compile(r"\{([^{}]*)\}")


class TemplateError(ValueError):
    """A template names a field or a filter that does not exist."""


def render(template: str, values: dict[str, object]) -> str:
    """Return template with every {field} replaced by its value.

    Filters follow the field name, separated by "|", and are applied from left to right, as in
    "{name|trim|title}". A value is converted with str() before the first filter runs.
    """

    def fill(match: re.Match[str]) -> str:
        field, *filter_names = (part.strip() for part in match.group(1).split("|"))
        if field not in values:
            raise TemplateError(f"unknown field {field!r}")
        text = str(values[field])
        for name in filter_names:
            if name not in FILTERS:
                raise TemplateError(f"unknown filter {name!r}")
            text = FILTERS[name](text)
        return text

    return _FIELD.sub(fill, template)
