"""A local pass-through for the Claude API that records what a harness really sends.

    harness  --->  http://127.0.0.1:<port>  --->  https://api.anthropic.com
                   (this file)

Point a harness's base URL at the tap and three things become possible that no harness offers by
itself:

* The same accounting for every harness. Token counts are read from the API's own `usage` field on
  every response, including calls a harness makes on the side (session titles, summaries) and never
  reports. Costs become comparable because they are counted the same way.
* The key stays out of the harness. The harness is given a placeholder; the tap swaps in the real
  key on the way out. An agent that prints its environment prints the placeholder.
* A view of the wire. For each request the tap notes the model asked for and the model that
  answered, the size of the system prompt, the number of tools and messages, and the effort
  setting. With a capture directory it also saves each request body, which is the most direct way
  to learn what a harness is: read what it sends.

It is deliberately small: HTTP/1 only, one upstream, streaming passed through chunk by chunk.
Standard library only.

It also runs on its own, around any command that honours ANTHROPIC_BASE_URL:

    python -m bench.wiretap -- claude -p "explain this repository"
    python -m bench.wiretap -- python -m harness2_bridge.driver --runs-dir ... --k 1

The command gets the placeholder key and the tap's address; when it ends, the tap prints how many
requests it saw, the tokens per model and what they cost. That is a spend meter for tools that
have none, and it keeps the key out of tools that hand their environment to model-written code.
"""

from __future__ import annotations

import gzip
import http.client
import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PLACEHOLDER_KEY = "sk-ant-placeholder-held-by-the-wiretap"  # secret-scan: allow
HOP_BY_HOP = frozenset({"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "transfer-encoding", "upgrade", "host", "content-length", "accept-encoding"})
USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
MAX_TEE_BYTES = 32_000_000


class Wiretap:
    def __init__(self, real_key: str, *, upstream: str = "https://api.anthropic.com", capture_dir: Path | None = None) -> None:
        self._real_key = real_key
        self._upstream = urllib.parse.urlsplit(upstream)
        self._capture_dir = capture_dir
        self._lock = threading.Lock()
        self._idle = threading.Condition(self._lock)
        self._in_flight = 0
        self.records: list[dict] = []
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    # ---- lifecycle ----------------------------------------------------------------------------

    def start(self) -> str:
        tap = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"  # body ends when the connection closes: simple and valid for streams

            def log_message(self, *args) -> None:  # keep the runner's output clean
                return

            def do_GET(self) -> None:
                tap._relay(self)

            do_POST = do_DELETE = do_PUT = do_PATCH = do_GET

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        if self._capture_dir is not None:
            self._capture_dir.mkdir(parents=True, exist_ok=True)
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def __enter__(self) -> "Wiretap":
        self.base_url = self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    def drain(self, timeout: float = 10.0) -> bool:
        """Wait until every request that reached the tap has been recorded.

        A harness can exit the moment it has read the last byte of the last response, a moment
        before the tap notes that response down. Reading the totals without this wait can miss the
        final call. Returns False if requests were still open when the time ran out.
        """
        with self._idle:
            return self._idle.wait_for(lambda: self._in_flight == 0, timeout)

    # ---- totals -------------------------------------------------------------------------------

    def usage(self) -> dict[str, int]:
        with self._lock:
            return {field: sum(r["usage"].get(field, 0) for r in self.records if r.get("usage")) for field in USAGE_FIELDS}

    def usage_by_model(self) -> dict[str, dict[str, int]]:
        totals: dict[str, dict[str, int]] = {}
        with self._lock:
            for record in self.records:
                if not record.get("usage"):
                    continue
                bucket = totals.setdefault(record.get("model_served") or record.get("model_requested") or "unknown", dict.fromkeys(USAGE_FIELDS, 0))
                for field in USAGE_FIELDS:
                    bucket[field] += record["usage"].get(field, 0)
        return totals

    def model_calls(self) -> int:
        with self._lock:
            return sum(1 for r in self.records if r["path"].endswith("/messages") and r["status"] == 200)

    # ---- the relay ----------------------------------------------------------------------------

    def _relay(self, handler: BaseHTTPRequestHandler) -> None:
        with self._lock:
            self._in_flight += 1
        try:
            self._relay_one(handler)
        finally:
            with self._idle:
                self._in_flight -= 1
                self._idle.notify_all()

    def _relay_one(self, handler: BaseHTTPRequestHandler) -> None:
        started = time.monotonic()
        length = int(handler.headers.get("Content-Length") or 0)
        body = handler.rfile.read(length) if length else b""

        headers = {}
        for name, value in handler.headers.items():
            if name.lower() in HOP_BY_HOP:
                continue
            headers[name] = value.replace(PLACEHOLDER_KEY, self._real_key)
        headers["Host"] = self._upstream.netloc
        headers["Accept-Encoding"] = "identity"  # uncompressed responses, so usage can be read as they pass

        prefix = self._upstream.path.rstrip("/")
        path = prefix + handler.path
        connection_class = http.client.HTTPSConnection if self._upstream.scheme == "https" else http.client.HTTPConnection
        record: dict = {"t": round(time.time(), 3), "method": handler.command, "path": handler.path.split("?")[0], **self._describe_request(handler.headers, body)}
        tee = bytearray()
        try:
            upstream = connection_class(self._upstream.netloc, timeout=900)
            upstream.request(handler.command, path, body=body or None, headers=headers)
            response = upstream.getresponse()
            handler.send_response(response.status, response.reason)
            for name, value in response.getheaders():
                if name.lower() not in HOP_BY_HOP:
                    handler.send_header(name, value)
            handler.send_header("Connection", "close")
            handler.end_headers()
            while True:
                chunk = response.read1(65536)
                if not chunk:
                    break
                if len(tee) < MAX_TEE_BYTES:
                    tee.extend(chunk)
                handler.wfile.write(chunk)
                handler.wfile.flush()
            record["status"] = response.status
            record.update(self._describe_response(response.getheader("Content-Type", ""), bytes(tee)))
            upstream.close()
        except (BrokenPipeError, ConnectionResetError):
            record.setdefault("status", 0)
            record["error"] = "the harness closed the connection early"
        except Exception as exc:  # the upstream failed: tell the harness instead of hanging it
            record["status"] = 502
            record["error"] = f"{type(exc).__name__}: {exc}"
            try:
                handler.send_error(502, "wiretap could not reach the upstream API")
            except Exception:
                pass
        record["duration_s"] = round(time.monotonic() - started, 3)
        with self._lock:
            self.records.append(record)
            index = len(self.records)
        if self._capture_dir is not None and body:
            self._capture(index, record, handler.headers, body)

    def _describe_request(self, headers, body: bytes) -> dict:
        info: dict = {"request_bytes": len(body)}
        payload = _decode_json(body, headers.get("Content-Encoding", ""))
        if isinstance(payload, dict):
            system = payload.get("system")
            system_text = system if isinstance(system, str) else "".join(b.get("text", "") for b in system or [] if isinstance(b, dict))
            info.update(
                model_requested=payload.get("model"),
                stream=bool(payload.get("stream")),
                max_tokens=payload.get("max_tokens"),
                system_chars=len(system_text),
                tools=len(payload.get("tools") or []),
                messages=len(payload.get("messages") or []),
                effort=(payload.get("output_config") or {}).get("effort"),
                thinking=(payload.get("thinking") or {}).get("type"),
                sampling=sorted(k for k in ("temperature", "top_p", "top_k") if k in payload),
            )
        betas = headers.get("anthropic-beta")
        if betas:
            info["betas"] = betas
        return info

    def _describe_response(self, content_type: str, data: bytes) -> dict:
        usage: dict[str, int] = {}
        model = None
        stop_reason = None
        if "text/event-stream" in content_type:
            for line in data.split(b"\n"):
                if not line.startswith(b"data:"):
                    continue
                try:
                    event = json.loads(line[5:].strip())
                except ValueError:
                    continue
                message = event.get("message") if event.get("type") == "message_start" else None
                if message:
                    model = message.get("model")
                    _merge_usage(usage, message.get("usage"))
                if event.get("type") == "message_delta":
                    _merge_usage(usage, event.get("usage"))
                    stop_reason = (event.get("delta") or {}).get("stop_reason") or stop_reason
        else:
            payload = _decode_json(data, "")
            if isinstance(payload, dict):
                model = payload.get("model")
                stop_reason = payload.get("stop_reason")
                _merge_usage(usage, payload.get("usage"))
                if payload.get("type") == "error":
                    return {"api_error": (payload.get("error") or {}).get("message", "")[:500]}
        out: dict = {}
        if usage:
            out["usage"] = usage
        if model:
            out["model_served"] = model
        if stop_reason:
            out["stop_reason"] = stop_reason
        return out

    def _capture(self, index: int, record: dict, headers, body: bytes) -> None:
        payload = _decode_json(body, headers.get("Content-Encoding", ""))
        if payload is None:
            return
        target = self._capture_dir / f"request-{index:03d}.json"
        target.write_text(json.dumps({"path": record["path"], "request": payload}, indent=1, ensure_ascii=False), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    import argparse
    import os
    import subprocess
    import sys

    parser = argparse.ArgumentParser(prog="python -m bench.wiretap", description="Run a command with its Claude API traffic metered and the real key kept out of it.")
    parser.add_argument("--upstream", default="https://api.anthropic.com", help="the Claude API, or a gateway that speaks it")
    parser.add_argument("--capture", type=Path, help="save every request body to this directory (they hold prompts and file contents; keep them local)")
    parser.add_argument("--report", type=Path, help="also write the totals to this JSON file")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="the command to run, after --")
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("give the command to run after --")
    key = os.environ.get("HARNESS_ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        parser.error("set ANTHROPIC_API_KEY in the environment; it is passed on by the tap and never written to disk")

    with Wiretap(key, upstream=args.upstream, capture_dir=args.capture) as tap:
        env = {name: value for name, value in os.environ.items() if name != "HARNESS_ANTHROPIC_API_KEY"}
        env.update(ANTHROPIC_API_KEY=PLACEHOLDER_KEY, ANTHROPIC_BASE_URL=tap.base_url)
        try:
            status = subprocess.run(command, env=env).returncode
        except KeyboardInterrupt:
            status = 130
        tap.drain()
        by_model, calls, failed = tap.usage_by_model(), tap.model_calls(), sum(1 for r in tap.records if r.get("status") != 200)

    from sdk_harness.config import Usage  # the price table; needs no SDK

    total: float | None = 0.0
    print(f"\n[wiretap] {calls} model call(s), {failed} request(s) that did not return 200", file=sys.stderr)
    for model, counts in sorted(by_model.items()):
        usage = Usage()
        usage.add(counts)
        cost = usage.cost_usd(model)
        total = None if cost is None or total is None else total + cost
        print(f"[wiretap] {model}: {usage.total_input_tokens:,} input tokens ({usage.cache_read_input_tokens:,} read from cache), {usage.output_tokens:,} output tokens, {'no price known' if cost is None else f'${cost:.4f}'}", file=sys.stderr)
    print(f"[wiretap] total: {'unknown (a model without a price entry was used)' if total is None else f'${total:.4f}'}", file=sys.stderr)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps({"model_calls": calls, "failed_requests": failed, "usage_by_model": by_model, "cost_usd": None if total is None else round(total, 6)}, indent=1) + "\n", encoding="utf-8")
    return status


def _decode_json(data: bytes, encoding: str):
    if not data:
        return None
    try:
        if "gzip" in encoding.lower():
            data = gzip.decompress(data)
        return json.loads(data)
    except (ValueError, OSError):
        return None


def _merge_usage(total: dict[str, int], usage) -> None:
    """Later events repeat or extend earlier counts (output_tokens grows), so keep the largest seen."""
    if not isinstance(usage, dict):
        return
    for field in USAGE_FIELDS:
        value = usage.get(field)
        if isinstance(value, int):
            total[field] = max(total.get(field, 0), value)


if __name__ == "__main__":
    raise SystemExit(main())
