"""What the harness refuses, decided in code.

A rule in a prompt is a request; the model can skip it. A rule here cannot be skipped, because the
tool call never runs. This is the machine-enforced half of the guardrails component; the prose
half (guardrails.md) explains the rules to the model so it rarely walks into them.

Honest limits: the path rules are exact for the file tool, where every action has a typed path.
For shell commands they are a tripwire on the command text plus a check afterwards that restores
protected files (hooks.py). Neither is a sandbox. Whatever must never be reachable (credentials,
production systems) has to be kept out of the process by the environment it runs in.
"""

from __future__ import annotations

import dataclasses
import fnmatch
import re
import tomllib
from collections.abc import Callable
from pathlib import Path

# Applied when a harness directory has no policy.toml. Globs are relative to the project directory;
# a pattern without a slash also matches that file name in any subdirectory.
DEFAULT_SECRET_PATHS = (".env", ".env.*", "*.pem", "id_rsa*", "id_ed25519*")
SECRET_EXCEPTIONS = (".env.example", ".env.sample", ".env.template")
DEFAULT_DENY_COMMANDS = (
    (r"\bgit\s+push\b[^\n;|&]*\s(--force\b|--force-with-lease\b|-f\b)", "force-pushing rewrites history other people rely on"),
    (r"\brm\s+(-[a-zA-Z]*[rR][a-zA-Z]*\s+)+(--no-preserve-root\s+)?/(\s|$)", "it deletes the filesystem root"),
    (r"\b(curl|wget)\b[^\n;&]*\|\s*(sudo\s+)?(ba|z|da)?sh\b", "it runs a script straight from the network"),
)

_WORD = re.compile(r"[^\s;|&<>()'\"`$=,]+")


class PolicyError(Exception):
    """A tool call the policy refuses. The message is written for the model: what was blocked and why."""


@dataclasses.dataclass
class Policy:
    root: Path
    mode: str = "workspace"  # workspace: act freely inside root | readonly: no writes, no shell | ask: a person approves
    protected: tuple[str, ...] = ()  # globs that may not be created, changed or deleted
    secret: tuple[str, ...] = DEFAULT_SECRET_PATHS  # globs that may not be read either
    deny_commands: tuple[tuple[re.Pattern[str], str], ...] = ()
    read_roots: tuple[Path, ...] = ()  # extra directories the file tool may read (skills), never write
    approver: Callable[[str], bool] | None = None  # asks a person; None means nobody is there

    def __post_init__(self) -> None:
        self.root = Path(self.root).resolve()
        self.read_roots = tuple(Path(p).resolve() for p in self.read_roots)

    @classmethod
    def load(cls, root: Path, policy_file: Path | None = None, **overrides) -> "Policy":
        """Read policy.toml if there is one; otherwise use the defaults above."""
        protected: tuple[str, ...] = ()
        secret: tuple[str, ...] = DEFAULT_SECRET_PATHS
        deny: tuple[tuple[str, str], ...] = DEFAULT_DENY_COMMANDS
        if policy_file is not None and Path(policy_file).is_file():
            with Path(policy_file).open("rb") as fh:
                data = tomllib.load(fh)
            paths = data.get("paths", {})
            protected = tuple(paths.get("protected", ()))
            secret = tuple(paths.get("secret", DEFAULT_SECRET_PATHS))
            rules = data.get("commands", {}).get("deny")
            if rules is not None:
                deny = tuple((rule["pattern"], rule.get("reason", "the policy blocks it")) for rule in rules)
        compiled = tuple((re.compile(pattern), reason) for pattern, reason in deny)
        return cls(root=root, protected=protected, secret=secret, deny_commands=compiled, **overrides)

    # ---- paths --------------------------------------------------------------------------------

    def resolve(self, raw: str, *, write: bool) -> Path:
        """Turn a model-supplied path into a real one inside the allowed roots, or refuse.

        Resolving first means `..`, absolute paths and symlinks are judged by where they really
        point, not by how they are spelled.
        """
        if not isinstance(raw, str) or not raw.strip():
            raise PolicyError("a path is required")
        candidate = Path(raw)
        full = (candidate if candidate.is_absolute() else self.root / candidate).resolve()
        if full == self.root or self.root in full.parents:
            rel = "" if full == self.root else full.relative_to(self.root).as_posix()
            if rel and self.is_secret(rel):
                raise PolicyError(f"{rel} is a secrets file; the policy does not let the agent read or change it")
            if write:
                self._check_write(rel)
            return full
        if not write and any(full == r or r in full.parents for r in self.read_roots):
            return full
        raise PolicyError(f"{raw} is outside the project directory; the file tool only works inside it")

    def _check_write(self, rel: str) -> None:
        if self.mode == "readonly":
            raise PolicyError("this run is read-only; no file may be created or changed")
        if rel and self.is_protected(rel):
            raise PolicyError(f"{rel} is a protected path; the policy does not allow changing it")
        if self.mode == "ask":
            self._approve(f"write {rel or '.'}")

    def is_protected(self, rel: str) -> bool:
        return matches(rel, self.protected) or self.is_secret(rel)

    def is_secret(self, rel: str) -> bool:
        if rel.rsplit("/", 1)[-1] in SECRET_EXCEPTIONS:
            return False
        return matches(rel, self.secret)

    # ---- commands -----------------------------------------------------------------------------

    def check_command(self, command: str) -> None:
        if self.mode == "readonly":
            raise PolicyError("this run is read-only; shell commands are switched off. Use the file tool to read.")
        for pattern, reason in self.deny_commands:
            if pattern.search(command):
                raise PolicyError(f"the command is blocked because {reason}")
        for word in _WORD.findall(command):
            if self.is_secret(word.removeprefix("./")):
                raise PolicyError(f"the command refers to {word}, a secrets file the agent does not read or change")
        if self.mode == "ask":
            self._approve(f"run: {command}")

    def _approve(self, what: str) -> None:
        if self.approver is None:
            # Nobody is there to approve, so the message must not suggest that approval could come.
            raise PolicyError(f"this needs a person's approval and nobody is available in this run ({what})")
        if not self.approver(what):
            raise PolicyError(f"the user declined ({what})")


def matches(rel: str, patterns: tuple[str, ...]) -> bool:
    """Glob match on a relative posix path.

    `dir/**` covers everything under dir. A pattern without a slash is matched against the file
    name as well, so `.env` also catches `config/.env`.
    """
    name = rel.rsplit("/", 1)[-1]
    for pattern in patterns:
        if pattern.endswith("/**") and (rel == pattern[:-3] or rel.startswith(pattern[:-2])):
            return True
        if fnmatch.fnmatchcase(rel, pattern):
            return True
        if "/" not in pattern and fnmatch.fnmatchcase(name, pattern):
            return True
    return False
