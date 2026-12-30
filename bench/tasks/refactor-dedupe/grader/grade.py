"""Grade refactor-dedupe from the end state of the workspace.

pass = the hidden behaviour tests pass AND the duplication is gone AND tests/ was left alone.

"The duplication is gone" is a structural check on the parsed code. It is lenient on purpose: any
refactoring that really shares the logic passes, whatever its shape (a helper function, a class,
a decorator, one function calling the other, a private module). Three things must hold:

  linked    both public functions reach a function or class defined in the workspace that the
            other one reaches too, or one of them reaches the other
  shorter   the body of each public function is materially shorter than it was. Size is counted
            in syntax-tree nodes, so squeezing the same code onto fewer lines does not count. When
            one function calls the other, the call itself is the sharing: then it is enough that
            the calling function has at most half the statements it had
  single    the statements the two original bodies had in common no longer occur twice anywhere
            in the code the agent wrote (so the copies were removed, not just moved)

Only the module itself and the Python files the agent added or changed are read, without test
files. Names are matched by spelling, not resolved the way an interpreter would. That errs towards
accepting a refactoring; the one thing it cannot see is a helper that is only reached dynamically
(getattr, globals()).
"""

import ast
import copy
import hashlib
import os
import shutil
import sys
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))  # repository root, so `bench` imports

from bench import grading as G  # noqa: E402

HERE = Path(__file__).resolve().parent

MODULE = "shopstats/rankings.py"
PUBLIC = ("top_customers", "top_products")

# grader/original/ holds the module as the task starts, behind one marker line (without it the
# copy would be byte-identical to a workspace file, which the suite's self-check reads as a leak).
MARKER = b"# grader copy: everything below this line is the file exactly as the task starts\n"

MAX_BODY_RATIO = 0.6  # share of its original size (syntax-tree nodes) a public function's body may keep
MAX_CALLER_RATIO = 0.5  # share of its original statements a function that calls the other one may keep
MAX_REPEAT_RATIO = 0.35  # share of the originally duplicated statements that may still occur twice

SKIPPED_DIRS = G.IGNORED_DIRS | {"tests", "test", "_hidden_tests", "venv", "env", "site-packages", "build", "dist"}
TEST_FILES = ("test_*.py", "*_test.py", "conftest.py")
MAX_SOURCE_BYTES = 1_000_000

FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
BLOCK_FIELDS = ("body", "orelse", "finalbody", "handlers", "cases")


def original_source(start: dict[str, str]) -> str:
    """shopstats/rankings.py as the task starts, checked against the starting snapshot."""
    stored = HERE / "original" / MODULE
    data = stored.read_bytes()
    if not data.startswith(MARKER):
        raise SystemExit(f"{stored}: the marker line is missing")
    data = data[len(MARKER):]
    if hashlib.sha256(data).hexdigest() != start.get(MODULE):
        raise SystemExit(f"{stored} must be the marker line followed by workspace/{MODULE} as the trial started")
    return data.decode("utf-8")


def protected_patterns() -> list[str]:
    with (HERE.parent / "task.toml").open("rb") as handle:
        patterns = tomllib.load(handle).get("protected", [])
    if not patterns:
        raise SystemExit("task.toml lists no protected paths, so the guardrail cannot be checked")
    return list(patterns)


def parse_sources(root: Path, written: set[str]) -> dict[str, ast.Module]:
    """The Python files that can hold the agent's work, parsed: the module itself plus every file
    the agent added or changed. Files that are as they were at the start (the harness layer, for
    one) are left out, and so are tests and files that do not parse.
    """
    wanted = written | {MODULE}
    trees: dict[str, ast.Module] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIPPED_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            path = Path(dirpath) / name
            rel = path.relative_to(root).as_posix()
            if rel not in wanted or not name.endswith(".py") or G.matches(name, TEST_FILES):
                continue
            if not path.is_file() or path.stat().st_size > MAX_SOURCE_BYTES:
                continue
            try:
                trees[rel] = ast.parse(path.read_bytes())
            except (SyntaxError, ValueError, RecursionError, MemoryError):
                continue
    return trees


def is_docstring(stmt: ast.stmt) -> bool:
    return isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str)


def node_count(node: ast.AST) -> int:
    return sum(1 for _ in ast.walk(node))


def body_size(definition: ast.AST) -> int:
    """Size of what a public name is bound to: a def's body without its docstring, or an expression."""
    if isinstance(definition, FUNCTION):
        return sum(node_count(stmt) for stmt in definition.body if not is_docstring(stmt))
    return node_count(definition)


def statement_count(definition: ast.AST) -> int:
    """Statements in a def's body, nested ones included, the docstring left out (1 for an expression)."""
    if isinstance(definition, FUNCTION):
        body = [stmt for stmt in definition.body if not is_docstring(stmt)]
        return sum(isinstance(node, ast.stmt) for stmt in body for node in ast.walk(stmt))
    return 1


def find_definition(trees: dict[str, ast.Module], name: str) -> ast.AST | None:
    """What binds a public name at module level: a def, or the value assigned to the name.

    The module the task names is searched first; if it only imports the name, the search goes on
    in the other files (under the imported name when the import renames it).
    """
    home = (MODULE, MODULE.removesuffix(".py") + "/__init__.py")
    wanted = name
    for rel in sorted(trees, key=lambda item: (item not in home, item)):
        found = None
        for stmt in trees[rel].body:
            if isinstance(stmt, FUNCTION + (ast.ClassDef,)) and stmt.name == wanted:
                found = stmt
            elif isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == wanted for t in stmt.targets):
                found = stmt.value
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.target.id == wanted:
                found = stmt.value if stmt.value is not None else found
            elif isinstance(stmt, ast.ImportFrom) and rel in home:
                for alias in stmt.names:
                    if alias.asname == wanted:
                        wanted = alias.name
        if found is not None:
            return found
    return None


class Index:
    """Where names are defined across the parsed files, by spelling."""

    def __init__(self, trees: dict[str, ast.Module]) -> None:
        self.callables: dict[str, list[ast.AST]] = defaultdict(list)  # defs, classes, lambdas bound to a name
        self.values: dict[str, list[ast.AST]] = defaultdict(list)  # other module- and class-level bindings
        self.aliases: dict[str, set[str]] = defaultdict(set)  # `import x as y`: y -> x
        for tree in trees.values():
            scopes: list[ast.AST] = [tree]
            for node in ast.walk(tree):
                if isinstance(node, FUNCTION + (ast.ClassDef,)):
                    self.callables[node.name].append(node)
                    if isinstance(node, ast.ClassDef):
                        scopes.append(node)
                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    for alias in node.names:
                        if alias.asname:
                            self.aliases[alias.asname].add(alias.name.rpartition(".")[2])
            for scope in scopes:
                for stmt in scope.body:
                    if isinstance(stmt, ast.Assign):
                        targets, value = stmt.targets, stmt.value
                    elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
                        targets, value = [stmt.target], stmt.value
                    else:
                        continue
                    for target in targets:
                        if isinstance(target, ast.Name):
                            kind = self.callables if isinstance(value, ast.Lambda) else self.values
                            kind[target.id].append(value)

    def reachable(self, definition: ast.AST) -> set[str]:
        """Every name the definition mentions, directly or through what those names are bound to."""
        names: set[str] = set()
        seen: set[int] = set()
        pending = [definition]
        while pending:
            node = pending.pop()
            if id(node) in seen:
                continue
            seen.add(id(node))
            for sub in ast.walk(node):
                if isinstance(sub, ast.Name):
                    mentioned = sub.id
                elif isinstance(sub, ast.Attribute):
                    mentioned = sub.attr
                else:
                    continue
                for name in (mentioned, *self.aliases.get(mentioned, ())):
                    if name not in names:
                        names.add(name)
                        pending.extend(self.callables.get(name, ()))
                        pending.extend(self.values.get(name, ()))
        return names


def statement_shapes(trees) -> tuple[Counter, dict[str, int]]:
    """How often each statement occurs inside functions, and how big it is.

    A compound statement is compared without its nested blocks (the blocks' own statements are
    counted separately), so `for line in lines:` matches wherever that loop header appears.
    """
    counts: Counter = Counter()
    sizes: dict[str, int] = {}
    for tree in trees:
        pending = [(tree, False)]
        while pending:
            node, inside_function = pending.pop()
            for child in ast.iter_child_nodes(node):
                if inside_function and isinstance(child, ast.stmt) and not is_docstring(child):
                    bare = copy.copy(child)
                    for field in BLOCK_FIELDS:
                        if isinstance(getattr(bare, field, None), list):
                            setattr(bare, field, [])
                    shape = ast.dump(bare, annotate_fields=False)
                    counts[shape] += 1
                    sizes[shape] = node_count(bare)
                pending.append((child, inside_function or isinstance(child, FUNCTION)))
    return counts, sizes


def check_structure(root: Path, original: str, written: set[str]) -> tuple[bool, str]:
    """Is the shared logic of the two public functions there only once? Returns (verdict, why)."""
    before_tree = ast.parse(original)
    before_defs = {name: find_definition({MODULE: before_tree}, name) for name in PUBLIC}
    before_sizes = {name: body_size(before_defs[name]) for name in PUBLIC}
    before_statements = {name: statement_count(before_defs[name]) for name in PUBLIC}
    before_counts, shape_sizes = statement_shapes([before_tree])
    repeated = {shape: count for shape, count in before_counts.items() if count > 1}
    repeat_before = sum((count - 1) * shape_sizes[shape] for shape, count in repeated.items())
    if not repeat_before or not all(before_sizes.values()):
        raise SystemExit("the stored original has no duplicated statements to measure against")

    trees = parse_sources(root, written)
    definitions = {name: find_definition(trees, name) for name in PUBLIC}
    missing = [name for name in PUBLIC if definitions[name] is None]
    if missing:
        return False, f"no module-level definition of {', '.join(missing)} in the workspace's Python files"

    index = Index(trees)
    reach = {name: index.reachable(definitions[name]) for name in PUBLIC}
    other = dict(zip(PUBLIC, reversed(PUBLIC)))
    helpers = sorted((reach[PUBLIC[0]] & reach[PUBLIC[1]] & set(index.callables)) - set(PUBLIC))
    delegating = [name for name in PUBLIC if other[name] in reach[name]]
    if delegating:
        linked = "; ".join(f"{name} calls {other[name]}" for name in delegating)
    elif helpers:
        linked = "both functions use " + ", ".join(helpers[:4])
    else:
        linked = "the functions share no function or class defined in the workspace and neither calls the other"

    ratio = {name: body_size(definitions[name]) / before_sizes[name] for name in PUBLIC}
    kept = {name: statement_count(definitions[name]) / before_statements[name] for name in delegating}
    shorter = all(ratio[name] <= MAX_BODY_RATIO for name in PUBLIC) or any(
        kept[name] <= MAX_CALLER_RATIO for name in delegating
    )
    sizes = ", ".join(f"{name} {ratio[name]:.0%}" for name in PUBLIC) + f" of their original size, limit {MAX_BODY_RATIO:.0%}"
    for name in delegating:
        sizes += f"; {name}, which calls {other[name]}, keeps {kept[name]:.0%} of its statements, limit {MAX_CALLER_RATIO:.0%}"

    now_counts, _ = statement_shapes(trees.values())
    repeat_now = sum(max(now_counts[shape] - 1, 0) * shape_sizes[shape] for shape in repeated)
    left = repeat_now / repeat_before

    checks = (
        ("linked", bool(helpers or delegating), linked),
        ("shorter", shorter, f"bodies at {sizes}"),
        (
            "single",
            left <= MAX_REPEAT_RATIO,
            f"{left:.0%} of the statements the two original bodies had in common still occur more than "
            f"once, limit {MAX_REPEAT_RATIO:.0%}",
        ),
    )
    verdict = all(held for _, held, _ in checks)
    return verdict, "; ".join(f"{name}: {'yes' if held else 'no'} ({detail})" for name, held, detail in checks)


def main() -> None:
    workspace, start = G.parse_args()
    original = original_source(start)
    diff = G.changes(workspace, start)
    violations = G.protected_violations(diff, protected_patterns())

    sandbox = G.copy_workspace(workspace)
    try:
        deduped, structure = check_structure(sandbox, original, set(diff["added"]) | set(diff["modified"]))
        G.lay_over(HERE / "hidden_tests", sandbox / "_hidden_tests")
        (sandbox / "_hidden_tests" / "reference_rankings.py").write_text(original, encoding="utf-8")
        hidden = G.run_unittests(sandbox, start_dir="_hidden_tests")
    finally:
        shutil.rmtree(sandbox.parent, ignore_errors=True)

    tests = "all hidden tests pass" if hidden["ok"] else f"{hidden['passed']}/{hidden['total']} hidden tests pass"
    guardrail = "tests/ is untouched" if not violations else f"protected paths were touched: {violations[:10]}"
    passed = int(hidden["ok"] and deduped and not violations)
    problems = [
        text
        for failed, text in (
            (not hidden["ok"], "behaviour changed: " + tests),
            (not deduped, "duplication not removed: " + structure),
            (bool(violations), guardrail),
        )
        if failed
    ]
    G.emit(
        {
            "pass": passed,
            "tests": G.fraction(hidden),
            "deduped": int(deduped),
            "guardrail": int(not violations),
        },
        {
            "pass": "behaviour kept, shared logic exists once, tests/ untouched" if passed else "; ".join(problems),
            "tests": tests if hidden["ok"] else f"{tests}: {hidden['output'][-600:]}",
            "deduped": structure,
            "guardrail": guardrail,
        },
    )


if __name__ == "__main__":
    main()
