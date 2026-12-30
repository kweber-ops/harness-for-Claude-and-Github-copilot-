# notices

Fills in the text of customer notices: order confirmations, delivery updates, payment reminders.

    from notices import render

    render("Dear {name|trim|title}, your order {order} has shipped.", {"name": " ada lovelace ", "order": 1042})
    # 'Dear Ada Lovelace, your order 1042 has shipped.'

A field is written `{field}`. Filters are attached with `|` and applied from left to right:
`{name|trim|title}`. Every value is converted to text with `str()` before the first filter runs.
An unknown field or an unknown filter raises `notices.TemplateError`.

The available filters are declared in `filters.toml`.

## Working on this package

Read [CONTRIBUTING.md](CONTRIBUTING.md) before you change anything.

Run the tests with:

    python3 -m unittest discover -s tests
