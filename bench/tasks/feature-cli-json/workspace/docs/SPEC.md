# wordstats: command-line contract

    python3 -m wordstats [--json] FILE...

wordstats counts lines, words and characters in text files. It prints the counts as a plain-text
table or, with `--json`, as a JSON document. This document is the contract for both forms.

## 1. Arguments

- `FILE` is the path of a file to read, or `-` for standard input. At least one is required.
- Every `FILE` argument is processed on its own, in the order given. A file that is named twice
  is read twice, listed twice and counted twice in the totals.
- `--json` selects JSON output (section 5). Options are given before the first `FILE`.
- When no `FILE` is given, wordstats writes a usage message to standard error, writes nothing to
  standard output and exits with status 2. This holds with and without `--json`.

## 2. Counting

Every input is read as bytes and decoded as UTF-8. Invalid sequences are replaced (Python's
`errors="replace"`); they are not an error. Line endings are not translated: `\r\n` is two
characters.

| Count   | Definition |
|---------|------------|
| `lines` | The number of newline characters (U+000A), plus one if the input is not empty and does not end with a newline character. |
| `words` | The number of maximal runs of non-whitespace characters, with whitespace as understood by Python's `str.split()` without arguments. |
| `chars` | The number of characters (Unicode code points), newline characters included. This is not the number of bytes: `é` is one character. |

Examples: an empty input has 0 lines, 0 words and 0 characters; `"a b\n"` has 1 line, 2 words and
4 characters; `"a b\nc"` has 2 lines, 3 words and 5 characters.

For `-`, standard input is read to its end. If `-` is given more than once, the first occurrence
consumes the input and every later one counts an empty input.

## 3. Files that cannot be read

When a `FILE` cannot be opened or read (it does not exist, it is a directory, permission is
denied, and so on), wordstats

1. writes one line to standard error, `wordstats: FILE: REASON`, where `FILE` is the argument
   exactly as given and `REASON` is the operating system's error text; for a file that does not
   exist that text is `No such file or directory`;
2. leaves the file out of the output altogether: it is not listed and not part of any total;
3. carries on with the remaining files;
4. exits with status 1 once all files have been processed.

When every file was read, the exit status is 0 and nothing is written to standard error. Apart
from the lines described here and the usage message of section 1, nothing is ever written to
standard error.

## 4. Table output (the default)

    lines  words  chars  file
        2      5     23  notes.txt
        1      3     12  todo.txt
        3      8     35  total

- The first line is the header: `lines`, `words`, `chars`, `file`.
- Then comes one row per file that was read, in the order of the `FILE` arguments. Its last
  column is the `FILE` argument exactly as given.
- Then, only when the table lists more than one file, comes a row labelled `total` that holds
  the column sums.
- The three number columns are right-aligned. Each one is as wide as its longest entry, the
  header included, so it is never narrower than 5 characters. Columns are separated by two
  spaces. The last column is not padded.
- When no file could be read, the table is the header line alone.

## 5. JSON output (`--json`)

With `--json` the table is not printed. Standard output carries exactly one JSON document
instead: UTF-8 text on a single line, terminated by one newline character, so that the output
of several runs can be collected in one JSON Lines file. For the example of section 4:

    {"files": [{"file": "notes.txt", "lines": 2, "words": 5, "chars": 23}, {"file": "todo.txt", "lines": 1, "words": 3, "chars": 12}], "total": {"lines": 3, "words": 8, "chars": 35}}

The document is an object with exactly two members:

| Member  | Type   | Content |
|---------|--------|---------|
| `files` | array  | One object per file that was read, in the order of the `FILE` arguments. |
| `total` | object | The sums over all entries of `files`. |

An entry of `files` is an object with exactly four members:

| Member  | Type    | Content |
|---------|---------|---------|
| `file`  | string  | The `FILE` argument exactly as given (`-` for standard input). Paths are not made absolute, shortened or rewritten in any other way. |
| `lines` | integer | As defined in section 2. |
| `words` | integer | As defined in section 2. |
| `chars` | integer | As defined in section 2. |

`total` is an object with exactly three members, `lines`, `words` and `chars`. Each is an
integer: the sum of the member of the same name over all entries of `files`.

Further rules:

- Counts are JSON integers such as `3`, never strings (`"3"`) and never numbers with a fraction
  (`3.0`).
- `total` is always present, also when `files` has a single entry or none. (The table leaves its
  total row out for a single file; the JSON document does not.)
- Section 3 applies unchanged. A file that cannot be read is reported on standard error, is left
  out of `files` and of `total`, and makes the exit status 1. Standard output still carries the
  complete JSON document for the files that were read. When none could be read, `files` is `[]`
  and the three totals are `0`.
- Section 1 applies unchanged. Without any `FILE` nothing is written to standard output, not
  even an empty document, and the exit status is 2.
- The order of the members inside an object and the spacing between tokens are up to the
  implementation, as long as the document stays on one line. Characters outside ASCII may be
  written as they are or as `\uXXXX` escapes.

`--json` changes nothing else. Without it, output and exit status are exactly as described in
sections 1 to 4.
