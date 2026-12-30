# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `max_length` argument for `slugify`, to limit the length of a slug. The slug is cut at a word boundary.

## [1.2.0] - 2026-09-14

### Added

- `separator` argument for `slugify`, to join words with a character other than `-`.

## [1.1.0] - 2026-06-02

### Fixed

- Digits at the start of a title are no longer dropped.

## [1.0.0] - 2026-03-20

### Added

- `slugify`.
