# Changelog

What users of `notices` can notice from one release to the next, newest first.

## Unreleased

- The error for an unknown field now names the field.
- Added the `mask` filter: it replaces every character except the last four with `*`.

## 1.2.0 - 2026-09-14

- Added the `squeeze` filter.

## 1.1.0 - 2026-05-04

- Added the `trim` filter.
- Filters can be chained: `{name|trim|title}`.

## 1.0.0 - 2026-02-23

- First release: `render` with the `lower`, `upper` and `title` filters.
