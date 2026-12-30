"""The shell tool.

`bash_20250124` is defined by Anthropic: the model already knows its input shape, so the definition
carries no schema, only the type and the name. The handler is ours, and so are its properties:

* Each command runs in a fresh shell. The working directory carries over to the next command;
  environment variables and background processes do not. The system prompt says so, because the
  model can only work with behaviour it has been told about.
* Commands inherit the parent environment minus anything that looks like a credential. The API key
  this process holds is therefore not readable from the shell the model drives.
* A command that runs too long is killed together with its children and reported as stopped.
"""

from __future__ import annotations

import os
import re
import shlex
import signal
import subprocess
from pathlib import Path

from . import ToolOutcome, clip

_CWD_MARK = "__HARNESS_CWD__"
_SECRET_SEGMENTS = frozenset({"KEY", "APIKEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "CREDENTIALS", "AUTH"})
_GIT_CONFIG = re.compile(r"GIT_CONFIG_(COUNT|KEY_\d+|VALUE_\d+)")
_CREDENTIAL_VALUE = re.compile(r"(?i)authorization|bearer|token|password|secret")


def scrubbed_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """The environment for commands: the parent's, without variables whose name marks a credential."""
    source = os.environ if base is None else base
    env = {name: value for name, value in source.items() if not _SECRET_SEGMENTS.intersection(name.upper().split("_"))}
    # git reads GIT_CONFIG_COUNT with GIT_CONFIG_KEY_n / GIT_CONFIG_VALUE_n as one set. Dropping only
    # the *_KEY_n names (they contain "KEY") breaks every git command, so the set stays together:
    # all of it, or none of it when a value carries a credential such as an Authorization header.
    family = {name: value for name, value in source.items() if _GIT_CONFIG.fullmatch(name)}
    if family:
        for name in family:
            env.pop(name, None)
        if not any(_CREDENTIAL_VALUE.search(value) for name, value in family.items() if "_VALUE_" in name):
            env.update(family)
    return env


class BashTool:
    name = "bash"
    definition = {"type": "bash_20250124", "name": "bash"}
    parallel_safe = False  # commands can touch the same files; the harness cannot tell which are safe together

    def __init__(self, root: Path, *, timeout_s: float, output_limit: int, env: dict[str, str] | None = None) -> None:
        self.root = Path(root).resolve()
        self.cwd = self.root
        self.timeout_s = timeout_s
        self.output_limit = output_limit
        self.env = scrubbed_env() if env is None else env

    def run(self, tool_input: dict) -> ToolOutcome:
        if tool_input.get("restart"):
            self.cwd = self.root
            return ToolOutcome("Shell restarted; the working directory is the project directory again.")
        command = tool_input.get("command")
        if not isinstance(command, str) or not command.strip():
            return ToolOutcome("Error: the bash tool needs a non-empty `command` string.", is_error=True)

        # Run the command, then print where the shell ended up so the next command can start there.
        script = (
            f"cd {shlex.quote(str(self.cwd))} 2>/dev/null || cd {shlex.quote(str(self.root))}\n"
            f"{command}\n"
            "__harness_rc=$?\n"
            f"printf '\\n{_CWD_MARK}%s\\n' \"$PWD\"\n"
            "exit $__harness_rc\n"
        )
        try:
            proc = subprocess.Popen(
                ["bash", "-c", script],
                stdin=subprocess.DEVNULL,  # a command that waits for input gets end-of-file instead of hanging
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=self.root,
                env=self.env,
                text=True,
                errors="replace",
                start_new_session=True,  # its own process group, so a timeout can stop the children too
            )
        except OSError as exc:
            return ToolOutcome(f"Error: could not start a shell ({exc}).", is_error=True)

        timed_out = False
        try:
            output, _ = proc.communicate(timeout=self.timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
            output, _ = proc.communicate()

        output, cwd = self._split_cwd(output or "")
        if cwd is not None:
            self.cwd = cwd
        body = clip(output.rstrip("\n"), self.output_limit)
        if timed_out:
            return ToolOutcome(
                f"{body}\n[stopped by the harness after {self.timeout_s:.0f} seconds; the command and its child processes were killed]".lstrip("\n"),
                is_error=True,
            )
        if proc.returncode != 0:
            return ToolOutcome(f"{body}\n[exit code {proc.returncode}]".lstrip("\n"))
        return ToolOutcome(body if body else "[no output; exit code 0]")

    def _split_cwd(self, output: str) -> tuple[str, Path | None]:
        marker = output.rfind(f"\n{_CWD_MARK}")
        if marker == -1:
            return output, None  # the command ended the shell itself (exit, a syntax error): keep the old directory
        reported = output[marker + len(_CWD_MARK) + 1 :].strip()
        path = Path(reported)
        return output[:marker], path if reported and path.is_dir() else None
