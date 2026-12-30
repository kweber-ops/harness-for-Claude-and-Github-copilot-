# kvconf

A small parser for `key = value` configuration files.

    import kvconf

    settings = kvconf.load("service.conf")
    settings = kvconf.parse("host = example.org\nport = 8080\n")

Both return a dict of strings, here `{"host": "example.org", "port": "8080"}`. Invalid input
raises `kvconf.ConfigError`; its `line` attribute is the number of the offending line.

The file format is specified in `docs/FORMAT.md`.

## Tests

Run the tests from the repository root with:

    python3 -m unittest discover -s tests
