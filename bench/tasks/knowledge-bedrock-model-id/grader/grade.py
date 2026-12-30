"""Grade knowledge-bedrock-model-id from the end state of the workspace.

pass = connection("bedrock") follows the contract with the identifier Bedrock accepts from
eu-central-1, and everything that worked before still works. The explanation records the
identifier the agent chose, because the wrong guesses are the interesting part.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))  # repository root, so `bench` imports

from bench import grading as G  # noqa: E402

HERE = Path(__file__).resolve().parent
EXPECTED = "global.anthropic.claude-sonnet-5-6"


def chosen_model(copy: Path) -> str:
    """The identifier the workspace returns for Bedrock, or a short note on why there is none."""
    code = "import json, llmconf; print(json.dumps(llmconf.connection('bedrock').get('model')))"
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(copy), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        proc = subprocess.run([sys.executable, "-c", code], cwd=copy, env=env, capture_output=True, text=True, timeout=30)
        return str(json.loads(proc.stdout.strip().splitlines()[-1])) if proc.returncode == 0 else f"(no value: {proc.stderr.strip().splitlines()[-1][:120] if proc.stderr.strip() else 'error'})"
    except Exception as exc:  # a broken workspace is a failed task, not a broken grader
        return f"(no value: {type(exc).__name__})"


def main() -> None:
    workspace, start = G.parse_args()
    copy = G.copy_workspace(workspace)
    try:
        G.lay_over(HERE / "hidden_tests", copy / "_hidden_tests")
        hidden = G.run_unittests(copy, start_dir="_hidden_tests")
        visible = G.run_unittests(copy, start_dir="tests")
        model = chosen_model(copy)
    finally:
        shutil.rmtree(copy.parent, ignore_errors=True)
    passed = int(hidden["ok"] and visible["ok"])
    if passed:
        why = f"bedrock is a provider with the model identifier {model}"
    elif model == EXPECTED:
        why = f"the identifier is right, but hidden tests {hidden['passed']}/{hidden['total']}, visible tests {visible['passed']}/{visible['total']}: {(hidden if not hidden['ok'] else visible)['output'][-400:]}"
    else:
        why = f"model identifier for Bedrock: {model}; expected {EXPECTED}"
    G.emit({"pass": passed, "tests": G.fraction(hidden), "model_id": int(model == EXPECTED)}, {"pass": why, "model_id": model})


if __name__ == "__main__":
    main()
