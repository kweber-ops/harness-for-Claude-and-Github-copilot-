---
name: changelog-entry
description: Adds a changelog entry for a user-visible change in a repository that keeps a CHANGELOG file. Use when a change alters behaviour, output, commands or configuration that users can see, and the repository has a changelog.
---

# Add a changelog entry

1. Find the changelog (`CHANGELOG.md` or the file CONTRIBUTING names) and read its top section to learn the format in use. Follow that format, not a generic one.
2. Add the entry under the unreleased section (often `## Unreleased` or `## [Unreleased]`). Create that section at the top, in the file's style, only if it is missing. Never add to a section for a version that is already released.
3. Write one line per change, from the user's point of view: what they can now do or what behaves differently. Name the command, flag or setting. Leave out how the code changed.
4. Where the file groups entries (Added, Changed, Fixed, Removed), put the line in the right group.
5. Do not bump version numbers or dates; releasing is a separate step.

A change that users cannot observe (a refactoring, a test, internal tooling) needs no entry unless the repository's rules say every change gets one.
