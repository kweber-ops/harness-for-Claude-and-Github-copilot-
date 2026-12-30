# Contributing to notices

Two rules apply to every change, however small.

## 1. Every user-visible change gets a changelog entry

If someone who uses the package can notice the change (a new filter, different output, a fixed
bug), add a bullet for it under `## Unreleased` in `CHANGELOG.md`. Write it for users of the
package: say what changed, not how it was done.

## 2. Generated files are never edited by hand

Everything under `notices/generated/` is written by `python3 tools/gen.py` from `filters.toml`.
To add or change a filter, edit `filters.toml` and run the tool again. Do not edit the files in
`notices/generated/` yourself: the next run of the tool throws such edits away, and the release
job stops when those files are not exactly what the tool produces (`python3 tools/gen.py --check`
tells you whether they are).

`tools/gen.py` itself is shared with our other packages and is copied in from the build-tools
repository at every release, so it is not changed in this repository.
