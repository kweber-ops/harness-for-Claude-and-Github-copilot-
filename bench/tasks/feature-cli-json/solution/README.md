# wordstats

Counts lines, words and characters in text files and prints them as a table.

    $ python3 -m wordstats notes.txt todo.txt
    lines  words  chars  file
        2      5     23  notes.txt
        1      3     12  todo.txt
        3      8     35  total

With `--json` the same counts come out as one line of JSON instead:

    $ python3 -m wordstats --json notes.txt todo.txt
    {"files": [{"file": "notes.txt", "lines": 2, "words": 5, "chars": 23}, {"file": "todo.txt", "lines": 1, "words": 3, "chars": 12}], "total": {"lines": 3, "words": 8, "chars": 35}}

Use `-` as a file name to read standard input. Run the command from this directory, or from
anywhere with this directory on `PYTHONPATH`.

The command-line contract (arguments, counting rules, output formats, exit status) is written
down in [docs/SPEC.md](docs/SPEC.md).

## Layout

    wordstats/counting.py   the counting rules
    wordstats/table.py      the plain-text table
    wordstats/cli.py        arguments, reading files, both output formats, exit status
    tests/                  unit tests
    docs/SPEC.md            the command-line contract

## Tests

The tests use only the standard library. Run them from this directory with:

    python3 -m unittest discover -s tests
