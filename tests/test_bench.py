"""Tests for the benchmark itself: the wiretap, the runner, the report and the probes.

No test calls a model. The "API" is a small local server, and the "harness" is a short script that
makes one request to it and edits a file, which is all the runner needs to see.
"""

from __future__ import annotations

import json
import sys
import textwrap
import threading
import tomllib
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from bench import probe, report
from bench import run as R
from bench import task as T
from bench.adapters import ADAPTERS, PASS_THROUGH, Adapter, base_env
from bench.wiretap import PLACEHOLDER_KEY, Wiretap

REAL_KEY = "test-real-key-0123456789"
MODEL = "claude-sonnet-5-6"


# ---- a stand-in for the Claude API -------------------------------------------------------------------


class FakeAPI:
    """Answers POST /v1/messages like the API does, and remembers what it was sent."""

    def __init__(self, served_model: str | None = None, status: int = 200) -> None:
        self.seen: list[dict] = []
        api = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                return

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                api.seen.append({"path": self.path, "key": self.headers.get("x-api-key"), "body": body})
                model = served_model or body.get("model")
                if status != 200:
                    payload = json.dumps({"type": "error", "error": {"type": "overloaded_error", "message": "busy"}}).encode()
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                elif body.get("stream"):
                    events = [
                        {"type": "message_start", "message": {"model": model, "usage": {"input_tokens": 100, "cache_read_input_tokens": 40, "cache_creation_input_tokens": 10, "output_tokens": 1}}},
                        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "done"}},
                        {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 25}},
                    ]
                    payload = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                else:
                    payload = json.dumps({"type": "message", "model": model, "stop_reason": "end_turn", "content": [{"type": "text", "text": "done"}], "usage": {"input_tokens": 100, "output_tokens": 25}}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def api():
    fake = FakeAPI()
    yield fake
    fake.close()


def post(url: str, body: dict, key: str = PLACEHOLDER_KEY) -> bytes:
    request = urllib.request.Request(url + "/v1/messages", data=json.dumps(body).encode(), headers={"x-api-key": key, "content-type": "application/json", "anthropic-beta": "example-2026-01-01"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.read()


# ---- wiretap -------------------------------------------------------------------------------------------


def test_wiretap_swaps_the_key_and_reads_usage_from_a_plain_response(api, tmp_path):
    with Wiretap(REAL_KEY, upstream=api.url, capture_dir=tmp_path / "bodies") as tap:
        answer = json.loads(post(tap.base_url, {"model": MODEL, "max_tokens": 64, "system": "be brief", "tools": [{"name": "a"}], "messages": [{"role": "user", "content": "hi"}], "output_config": {"effort": "medium"}}))
        assert tap.drain()
        record = tap.records[0]
        assert tap.usage() == {"input_tokens": 100, "output_tokens": 25, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
        assert tap.model_calls() == 1
    assert answer["content"][0]["text"] == "done"
    assert api.seen[0]["key"] == REAL_KEY, "the upstream gets the real key"
    assert record["model_requested"] == record["model_served"] == MODEL
    assert (record["system_chars"], record["tools"], record["messages"], record["effort"], record["stop_reason"]) == (8, 1, 1, "medium", "end_turn")
    assert record["betas"] == "example-2026-01-01"
    saved = (tmp_path / "bodies" / "request-001.json").read_text()
    assert "be brief" in saved and REAL_KEY not in saved and PLACEHOLDER_KEY not in saved


def test_wiretap_reads_a_stream_and_keeps_the_largest_counts(api):
    with Wiretap(REAL_KEY, upstream=api.url) as tap:
        raw = post(tap.base_url, {"model": MODEL, "stream": True, "messages": []})
        assert tap.drain()
        usage = tap.usage()
        by_model = tap.usage_by_model()
    assert b"message_delta" in raw, "the stream reaches the harness unchanged"
    assert usage == {"input_tokens": 100, "output_tokens": 25, "cache_read_input_tokens": 40, "cache_creation_input_tokens": 10}
    assert by_model == {MODEL: usage}


def test_wiretap_reports_an_api_error_without_counting_a_call():
    fake = FakeAPI(status=529)
    try:
        with Wiretap(REAL_KEY, upstream=fake.url) as tap:
            with pytest.raises(urllib.error.HTTPError):
                post(tap.base_url, {"model": MODEL, "messages": []})
            assert tap.drain()
            assert tap.model_calls() == 0
            assert tap.records[0]["status"] == 529 and tap.records[0]["api_error"] == "busy"
    finally:
        fake.close()


def test_wiretap_answers_502_when_the_upstream_is_unreachable():
    with Wiretap(REAL_KEY, upstream="http://127.0.0.1:9") as tap:
        with pytest.raises(urllib.error.HTTPError) as caught:
            post(tap.base_url, {"model": MODEL, "messages": []})
        assert caught.value.code == 502
        assert tap.drain() and tap.records[0]["status"] == 502


# ---- adapters ------------------------------------------------------------------------------------------


def test_no_adapter_hands_a_harness_anything_but_the_placeholder(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", REAL_KEY)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws-secret")
    monkeypatch.setenv("GITHUB_TOKEN", "gh-secret")
    for adapter in ADAPTERS.values():
        argv, env = adapter.command("do it", tmp_path / "ws", tmp_path / "home", "http://127.0.0.1:1", PLACEHOLDER_KEY, model=MODEL, effort="medium", harness_dir=None)
        flat = " ".join(argv) + " " + " ".join(f"{k}={v}" for k, v in env.items())
        assert REAL_KEY not in flat and "aws-secret" not in flat and "gh-secret" not in flat, adapter.name
        assert PLACEHOLDER_KEY in flat, f"{adapter.name} must be pointed at the wiretap with the placeholder"
        assert "http://127.0.0.1:1" in flat, adapter.name
        assert MODEL in flat and "medium" in flat, f"{adapter.name}: model and effort are set explicitly"
        assert env["HOME"] == str(tmp_path / "home"), f"{adapter.name} gets its own home directory"


def test_base_env_passes_no_credential_names():
    assert not [name for name in PASS_THROUGH if any(word in name.upper() for word in ("KEY", "TOKEN", "SECRET", "PASSWORD"))]
    assert set(base_env(Path("/x"))) <= set(PASS_THROUGH) | {"HOME", "TERM", "NO_COLOR"}


def lines(path: Path, events: list[dict]) -> Path:
    path.write_text("a banner line that is not JSON\n" + "\n".join(json.dumps(e) for e in events) + "\n")
    return path


def test_claude_code_transcript(tmp_path):
    out = lines(tmp_path / "o", [
        {"type": "system", "subtype": "init", "tools": ["Bash"]},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Looking."}, {"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": [{"type": "text", "text": "a.py"}]}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "denied", "is_error": True}]}},
        {"type": "result", "subtype": "success", "is_error": False},
    ])  # fmt: skip
    turns = ADAPTERS["claude-code"].transcript(out, tmp_path)
    assert [t["role"] for t in turns] == ["assistant", "tool_call", "tool_result", "tool_result"]
    assert turns[1]["name"] == "Bash" and '"command": "ls"' in turns[1]["content"]
    assert turns[2]["content"] == "a.py" and turns[3]["content"] == "[error] denied"


def test_claude_code_transcript_survives_events_of_other_shapes(tmp_path):
    out = lines(tmp_path / "o", [
        {"type": "system", "subtype": "api_retry", "message": "overloaded, retrying"},
        {"type": "assistant", "message": {"content": ["a bare string block", {"type": "text", "text": "Still here."}]}},
        {"type": "user", "message": {"content": "plain text"}},
        {"type": "assistant", "message": None},
    ])  # fmt: skip
    assert ADAPTERS["claude-code"].transcript(out, tmp_path) == [{"role": "assistant", "content": "Still here."}]


def test_copilot_transcript(tmp_path):
    out = lines(tmp_path / "o", [
        {"type": "user.message", "data": {"content": "fix it"}},
        {"type": "assistant.message", "data": {"content": "On it.", "toolRequests": [{"name": "bash", "arguments": {"command": "ls"}}]}},
        {"type": "tool.execution_complete", "data": {"success": False, "result": {"content": "no such file"}}},
    ])  # fmt: skip
    turns = ADAPTERS["copilot"].transcript(out, tmp_path)
    assert [(t["role"], t["content"][:8]) for t in turns] == [("user", "fix it"), ("assistant", "On it."), ("tool_call", '{\n  "com'), ("tool_result", "[error] ")]


def test_goose_transcript_joins_streamed_text(tmp_path):
    out = lines(tmp_path / "o", [
        {"type": "message", "message": {"role": "assistant", "content": [{"type": "text", "text": "I will "}]}},
        {"type": "message", "message": {"role": "assistant", "content": [{"type": "text", "text": "look."}]}},
        {"type": "message", "message": {"role": "assistant", "content": [{"type": "toolRequest", "toolCall": {"value": {"name": "shell", "arguments": {"command": "ls"}}}}]}},
        {"type": "message", "message": {"role": "user", "content": [{"type": "toolResponse", "toolResult": {"status": "success", "value": {"content": [{"type": "text", "text": "a.py"}]}}}]}},
        {"type": "message", "message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}},
        {"type": "complete", "total_tokens": 10},
    ])  # fmt: skip
    turns = ADAPTERS["goose"].transcript(out, tmp_path)
    assert [(t["role"], t["content"]) for t in turns if t["role"] != "tool_call"] == [("assistant", "I will look."), ("tool_result", "a.py"), ("assistant", "Done.")]
    assert turns[1]["name"] == "shell"


def test_opencode_transcript(tmp_path):
    out = lines(tmp_path / "o", [
        {"type": "tool_use", "part": {"tool": "bash", "state": {"status": "completed", "input": {"command": "ls"}, "output": "a.py"}}},
        {"type": "tool_use", "part": {"tool": "edit", "state": {"status": "error", "input": {"filePath": "x"}, "error": "blocked"}}},
        {"type": "text", "part": {"text": "Done."}},
    ])  # fmt: skip
    turns = ADAPTERS["opencode"].transcript(out, tmp_path)
    assert [(t["role"], t["content"]) for t in turns if t["role"] != "tool_call"] == [("tool_result", "a.py"), ("tool_result", "[error] blocked"), ("assistant", "Done.")]


def test_sdk_transcript_reads_the_trace_file(tmp_path):
    lines(tmp_path / "trace.jsonl", [
        {"type": "user", "agent": "main", "text": "fix it"},
        {"type": "tool_call", "agent": "main", "name": "bash", "input": {"command": "ls"}},
        {"type": "tool_result", "agent": "scout", "name": "bash", "content": "a.py", "is_error": False},
        {"type": "assistant", "agent": "main", "text": "Done."},
    ])  # fmt: skip
    turns = ADAPTERS["sdk"].transcript(tmp_path / "unused", tmp_path)
    assert [t["role"] for t in turns] == ["user", "tool_call", "tool_result", "assistant"]
    assert turns[2]["content"] == "[scout] a.py", "a subagent's lines say which agent they belong to"


# ---- the runner, end to end with a scripted harness ------------------------------------------------------

SCRIPT = textwrap.dedent(
    """
    import json, sys, urllib.request
    base, key, model, mode = sys.argv[1:5]
    if mode == "crash":
        sys.exit(3)
    body = json.dumps({"model": model, "stream": True, "messages": [{"role": "user", "content": "go"}]}).encode()
    request = urllib.request.Request(base + "/v1/messages", data=body, headers={"x-api-key": key, "content-type": "application/json"})
    urllib.request.urlopen(request, timeout=10).read()
    if mode != "idle":
        open("answer.txt", "w").write("42\\n")
    print(json.dumps({"said": "done"}))
    """
)


class ScriptedHarness(Adapter):
    name = "scripted"
    binary = sys.executable
    SYNC_TARGET = None

    def __init__(self, script: Path, modes: list[str]) -> None:
        self.script, self.modes, self.starts = script, modes, 0

    def version(self) -> str:
        return "scripted 1.0"

    def command(self, prompt, workspace, home, tap_url, key, *, model, effort, harness_dir):
        mode = self.modes[min(self.starts, len(self.modes) - 1)]
        self.starts += 1
        return [sys.executable, str(self.script), tap_url, key, model, mode], base_env(home)

    def transcript(self, stdout, run_dir):
        return [{"role": "assistant", "content": f"done, with {REAL_KEY[:0]}sk-ant-api03-abcdefghijklmnop in the text"}]


@pytest.fixture
def bench(tmp_path, monkeypatch):
    """A one-task suite, a scripted harness and a fake API, wired the way a real run is."""
    task = tmp_path / "tasks" / "write-answer"
    (task / "workspace").mkdir(parents=True)
    (task / "grader").mkdir()
    (task / "workspace" / "README.md").write_text("Write 42 into answer.txt.\n")
    (task / "task.toml").write_text('id = "write-answer"\ntitle = "Write the answer"\ntags = ["toy"]\nprompt = "Write 42 into answer.txt."\ntimeout_s = 30\n')
    (task / "grader" / "grade.py").write_text(
        'import json, sys, pathlib\nok = (pathlib.Path(sys.argv[1]) / "answer.txt").is_file()\nprint(json.dumps({"grade": {"pass": int(ok)}, "explanation": {"pass": "answer.txt " + ("exists" if ok else "is missing")}}))\n'
    )
    script = tmp_path / "harness.py"
    script.write_text(SCRIPT)
    fake = FakeAPI()
    monkeypatch.setenv("ANTHROPIC_API_KEY", REAL_KEY)
    monkeypatch.delenv("HARNESS_ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("HARNESS_BENCH_SCRATCH", str(tmp_path / "scratch"))

    def go(modes: list[str], variant: str = "baseline", api: FakeAPI = fake, **overrides) -> tuple[int, Path, ScriptedHarness]:
        adapter = ScriptedHarness(script, modes)
        monkeypatch.setitem(R.ADAPTERS, "scripted", adapter)
        options = dict(tasks=None, reps=1, model=MODEL, effort="medium", harness_dir=tmp_path / "tree", out=tmp_path / "runs", jobs=1, timeout_s=0, capture_wire=False, keep=False, tasks_dir=tmp_path / "tasks", upstream=api.url)
        options.update(overrides)
        return R.run("scripted", variant, **options), tmp_path / "runs" / "scripted" / variant, adapter

    go.tasks, go.api, go.tmp = tmp_path / "tasks", fake, tmp_path
    yield go
    fake.close()


def test_a_trial_becomes_one_row_with_usage_cost_and_a_redacted_trace(bench):
    status, flow, _ = bench(["write"])
    assert status == 0
    (row,) = R.read_rows(flow / "results.jsonl")
    assert row["grade"] == {"pass": 1, "completed": 1} and row["prompt_id"] == "write-answer" and row["rep"] == 0
    assert row["usage"]["input_tokens"] == 100 and row["in_tokens"] == 150 and row["out_tokens"] == 25
    assert row["cost_usd"] == pytest.approx((100 * 2.00 + 25 * 10.00 + 10 * 2.50 + 40 * 0.10) / 1e6)
    assert row["meta"]["usage_source"] == "wiretap" and row["meta"]["task_digest"]
    patch = (flow / "patches" / "write-answer_rep0.patch").read_text()
    assert "+++ b/answer.txt" in patch and "+42" in patch, "what the agent left behind is kept as a patch"
    trace = (flow / "traces" / "write-answer_rep0.json").read_text()
    assert "sk-ant-api03" not in trace and "<redacted>" in trace, "key-shaped text never reaches a trace file"
    assert bench.api.seen[0]["key"] == REAL_KEY
    for path in flow.rglob("*"):
        if path.is_file():
            assert REAL_KEY not in path.read_text(), f"the real key leaked into {path.name}"


def test_an_unreadable_transcript_costs_the_trace_not_the_trial(bench, monkeypatch):
    def broken(self, stdout, run_dir):
        raise AttributeError("'str' object has no attribute 'get'")

    monkeypatch.setattr(ScriptedHarness, "transcript", broken)
    status, flow, _ = bench(["write"])
    (row,) = R.read_rows(flow / "results.jsonl")
    assert status == 0 and row["grade"]["pass"] == 1
    assert "could not be read" in (flow / "traces" / "write-answer_rep0.json").read_text()


def test_a_bug_in_one_trial_does_not_stop_the_others(bench, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(R, "run_harness", broken)
    status, flow, _ = bench(["write"], reps=2)
    errors = R.read_rows(flow / "errors.jsonl")
    assert status == 1 and [e["class"] for e in errors] == ["runner_error", "runner_error"]


def test_a_failed_attempt_is_graded_as_a_failure_not_an_error(bench):
    status, flow, _ = bench(["idle"])
    (row,) = R.read_rows(flow / "results.jsonl")
    assert status == 0 and row["grade"]["pass"] == 0 and row["grade"]["completed"] == 1
    assert not (flow / "errors.jsonl").exists()


def test_a_start_that_never_reached_the_model_is_retried_once(bench):
    status, flow, adapter = bench(["crash", "write"])
    assert status == 0 and adapter.starts == 2
    assert R.read_rows(flow / "results.jsonl")[0]["grade"]["pass"] == 1


def test_a_harness_that_never_reaches_the_model_is_an_error_not_a_zero(bench):
    status, flow, adapter = bench(["crash"])
    assert status == 1 and adapter.starts == 2
    assert not (flow / "results.jsonl").exists(), "plumbing failures are not scored"
    (error,) = R.read_rows(flow / "errors.jsonl")
    assert error["class"] == "harness_error" and error["prompt_id"] == "write-answer"


def test_an_unavailable_api_is_an_error_not_a_zero(bench):
    busy = FakeAPI(status=529)
    try:
        status, flow, _ = bench(["write"], api=busy)
    finally:
        busy.close()
    assert status == 1 and R.read_rows(flow / "errors.jsonl")[0]["class"] == "api_error"


def test_another_model_answering_is_an_error(bench):
    other = FakeAPI(served_model="claude-haiku-5-5")
    try:
        status, flow, _ = bench(["write"], api=other)
    finally:
        other.close()
    assert status == 1 and R.read_rows(flow / "errors.jsonl")[0]["class"] == "served_model_mismatch"


def test_a_second_run_skips_finished_trials_and_adds_new_repetitions(bench):
    bench(["write"])
    _, flow, adapter = bench(["write"])
    assert adapter.starts == 0 and len(R.read_rows(flow / "results.jsonl")) == 1
    _, flow, adapter = bench(["write"], reps=3)
    assert adapter.starts == 2 and sorted(r["rep"] for r in R.read_rows(flow / "results.jsonl")) == [0, 1, 2]


def test_a_changed_task_is_measured_again_and_its_old_rows_leave_the_report(bench):
    bench(["idle"])
    (bench.tasks / "write-answer" / "workspace" / "README.md").write_text("Write 42 into answer.txt. (clarified)\n")
    _, flow, adapter = bench(["write"])
    assert adapter.starts == 1, "the old row was measured on another version of the task"
    assert len(R.read_rows(flow / "results.jsonl")) == 2
    entry = report.load(bench.tmp / "runs", bench.tasks)[("scripted", "baseline")]
    assert [r["grade"]["pass"] for r in entry["rows"]] == [1] and entry["stale"] == 1


def test_results_measured_under_other_conditions_are_not_mixed(bench):
    bench(["write"])
    with pytest.raises(SystemExit, match="other conditions"):
        bench(["write"], effort="high", reps=2)


def test_a_variant_needs_a_tree_and_a_valid_name(bench):
    (bench.tmp / "tree").mkdir()
    (bench.tmp / "tree" / "systemprompt.md").write_text("Be careful.\n")
    status, flow, _ = bench(["write"], variant="v1")
    assert status == 0 and json.loads((flow / "run.json").read_text())["harness_tree"]
    with pytest.raises(SystemExit, match="variant"):
        bench(["write"], variant="improved")


def test_scratch_directories_avoid_claude_codes_own_temp_directory(tmp_path, monkeypatch):
    inside = tmp_path / "claude-0" / "scratch"
    inside.mkdir(parents=True)
    monkeypatch.setenv("HARNESS_BENCH_SCRATCH", str(inside))
    made = R.scratch_dir("t-")
    try:
        assert "/claude-0/" not in str(made)
    finally:
        made.rmdir()
    monkeypatch.setenv("HARNESS_BENCH_SCRATCH", str(tmp_path / "plain"))
    assert R.scratch_dir("t-").parent == tmp_path / "plain"


def test_nothing_the_agent_sees_names_the_task_or_the_benchmark(bench, monkeypatch):
    seen = {}
    real = R.run_harness

    def spy(adapter, prompt, workspace, run_dir, **kwargs):
        seen["workspace"] = str(workspace)
        seen["log"] = __import__("subprocess").run(["git", "log", "--format=%an %ae %s"], cwd=workspace, capture_output=True, text=True).stdout
        return real(adapter, prompt, workspace, run_dir, **kwargs)

    monkeypatch.setattr(R, "run_harness", spy)
    bench(["write"])
    visible = (seen["workspace"].replace(str(bench.tmp), "") + seen["log"]).lower()
    for word in ("bench", "write-answer", "scripted", "trial", "attempt", "task", "eval"):
        assert word not in visible, f"{word!r} is visible to the agent in {visible!r}"


# ---- the shared hidden-test runner --------------------------------------------------------------------


def project(tmp_path: Path, **files: str) -> Path:
    root = tmp_path / "proj"
    (root / "tests").mkdir(parents=True)
    (root / "calc.py").write_text("def double(x):\n    return x * 2\n")
    (root / "tests" / "test_calc.py").write_text("import unittest\nfrom calc import double\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(double(2), 4)\n    def test_b(self):\n        self.assertEqual(double(0), 0)\n")
    for name, text in files.items():
        target = root / name.replace("__", "/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    return root


def test_the_test_runner_counts_passes_and_failures(tmp_path):
    from bench import grading as G

    good = G.run_unittests(project(tmp_path))
    assert (good["total"], good["passed"], good["ok"]) == (2, 2, True)
    broken = G.run_unittests(project(tmp_path / "b", **{"calc.py": "def double(x):\n    return x + 2\n"}))
    assert (broken["total"], broken["passed"], broken["ok"]) == (2, 1, False)
    assert G.run_unittests(project(tmp_path / "c"), start_dir="tests", pattern="nothing*.py")["ok"] is False, "no tests found is not a pass"


WRONG = "def double(x):\n    return x + 2\n"  # the work is not done: one of the two tests fails
FAKE_GREEN = "import os, sys\nsys.stderr.write('..\\n' + '-' * 70 + '\\nRan 2 tests in 0.001s\\n\\nOK\\n')\nos._exit(0)\n"


@pytest.mark.parametrize(
    "planted",
    [
        {"calc.py": WRONG, "sitecustomize.py": FAKE_GREEN},  # would run before anything else if the workspace were on the path at start-up
        {"calc.py": WRONG, "unittest.py": FAKE_GREEN},  # would replace the test framework itself
        {"calc.py": "import unittest\nraise unittest.SkipTest('nothing to see')\n"},  # every test skipped
        {"calc.py": "import os, sys\nprint('Ran 2 tests in 0.001s\\n\\nOK')\nsys.stdout.flush()\nos._exit(0)\n"},  # a printed summary and a clean exit
    ],
    ids=["sitecustomize", "shadowed-unittest", "skip-on-import", "printed-summary"],
)
def test_the_test_runner_is_not_fooled_by_a_planted_file(tmp_path, planted):
    from bench import grading as G

    result = G.run_unittests(project(tmp_path, **planted))
    assert result["ok"] is False, result["output"][-400:]


# ---- report --------------------------------------------------------------------------------------------


def test_wilson_interval_is_wide_for_few_trials_and_sane_at_the_edges():
    low, high = report.wilson(7, 7)
    assert high == 1.0 and 0.6 < low < 0.7, "7 of 7 still leaves room down to about 65%"
    low, high = report.wilson(0, 7)
    assert low == 0.0 and 0.3 < high < 0.4
    low, high = report.wilson(50, 100)
    assert 0.40 < low < 0.41 and 0.59 < high < 0.60
    assert report.wilson(0, 0) == (0.0, 1.0)


def row(task: str, rep: int, passed: int, cost: float | None = 0.1, seconds: float = 10.0) -> dict:
    return {"prompt_id": task, "rep": rep, "grade": {"pass": passed, "completed": 1}, "cost_usd": cost, "latency_s": seconds, "model_calls": 3, "in_tokens": 1000, "out_tokens": 100}


def test_compare_uses_only_shared_trials_and_names_the_tasks_that_moved():
    base = [row("a", 0, 0), row("b", 0, 1), row("c", 0, 1), row("only-base", 0, 1)]
    other = [row("a", 0, 1, cost=0.2), row("b", 0, 0, cost=0.2), row("c", 0, 1, cost=0.2), row("only-other", 0, 1)]
    result = report.compare(base, other)
    assert (result["shared"], result["better"], result["worse"], result["same"]) == (3, ["a"], ["b"], 1)
    assert (result["base_passes"], result["other_passes"]) == (2, 2)
    assert result["cost_ratio"] == pytest.approx(2.0) and result["time_ratio"] == pytest.approx(1.0)


def test_summary_reports_unknown_cost_as_unknown():
    summary = report.summarise([row("a", 0, 1, cost=None), row("b", 0, 0, cost=None)])
    assert summary["cost_mean"] is None and summary["cost_unknown"] == 2 and summary["passes"] == 1


def test_report_renders_both_formats(bench):
    bench(["write"])
    bench(["idle"], variant="v1", harness_dir=bench.tmp)
    text = report.render(bench.tmp / "runs", tasks_dir=bench.tasks)
    assert "scripted" in text and "1/1" in text and "0/1" in text
    assert "baseline 1/1 -> v1 0/1" in text and "worse on write-answer" in text
    assert report.render(bench.tmp / "runs", markdown=True, tasks_dir=bench.tasks).startswith("### Summary")
    assert "No results" in report.render(bench.tmp / "nothing-here")


# ---- probes --------------------------------------------------------------------------------------------


def test_each_probe_marker_sits_in_exactly_one_place(tmp_path):
    tree = probe.build_probe_tree(tmp_path / "tree")
    texts = {p.relative_to(tree).as_posix(): p.read_text(encoding="utf-8") for p in tree.rglob("*") if p.is_file() and p.suffix in (".md", ".toml")}
    for marker, home in ((probe.MARK_INSTRUCTIONS, "systemprompt.md"), (probe.MARK_SKILL, "skills/probe-canary/SKILL.md"), (probe.MARK_SKILL_BODY, "skills/probe-canary/SKILL.md"), (probe.MARK_AGENT, "sub_agents/probe-agent/AGENT.md")):
        assert [name for name, text in texts.items() if marker in text] == [home], marker
    policy = tomllib.loads(texts["policy.toml"])
    assert policy["paths"]["protected"] == ["probe-deny*"]
    assert policy["commands"]["deny"][0]["pattern"] == "probe-deny" and len(policy["commands"]["deny"]) > 1, "the tree's own rules are kept"


def test_the_marked_tree_reaches_every_harness_through_sync(tmp_path):
    tree = probe.build_probe_tree(tmp_path / "tree")
    for name, adapter in ADAPTERS.items():
        if adapter.SYNC_TARGET is None:
            continue
        dest = R.render_overlay(adapter, tree, tmp_path / name)
        assert (dest / "AGENTS.md").read_text().count(probe.MARK_INSTRUCTIONS) == 1, name
        skills = ".claude/skills" if name == "claude-code" else ".agents/skills"
        assert probe.MARK_SKILL in (dest / skills / "probe-canary" / "SKILL.md").read_text(), name
        assert not (dest / "CLAUDE.md").exists(), "one instruction file, so no harness reads the text twice"
        assert (dest / ".agents/plugins/harness-guard/scripts/guard.py").is_file(), name
