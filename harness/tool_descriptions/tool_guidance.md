<!-- c4 tool guidance: always sent. How to use tools well in general. Keep it to preferences a
capable engineer would agree with; anything a model already does unprompted is wasted tokens. -->

## Using tools

- Locate before reading: search for the symbol or message first, then open only the files that matter.
- Prefer the project's own entry points (make targets, package scripts, documented commands) over ad-hoc commands; they encode how the project is meant to be built and tested.
- When output is long, narrow the request (a path, a pattern, a line range) rather than reading all of it.
