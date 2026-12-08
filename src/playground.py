"""Local browser playground for editing and running Ponk programs."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

MAX_SOURCE_BYTES = 64 * 1024
PLAYGROUND_TIMEOUT_SECONDS = 3
MAX_OUTPUT_BYTES = 1024 * 1024

_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Ponk Playground</title>
  <style>
    :root { color-scheme: dark; font: 16px system-ui, sans-serif; background: #10131b; color: #e8eaf0; }
    body { max-width: 1000px; margin: 0 auto; padding: 32px 20px; }
    h1 { margin-bottom: 4px; } p { color: #aab1c2; }
    textarea { box-sizing: border-box; width: 100%; min-height: 390px; padding: 16px; border: 1px solid #394154; border-radius: 8px; background: #171c27; color: #f0f3fa; font: 15px/1.6 ui-monospace, monospace; tab-size: 4; resize: vertical; }
    button { margin: 12px 0; padding: 10px 18px; border: 0; border-radius: 6px; background: #8b7bff; color: #101018; font-weight: 700; cursor: pointer; }
    button:disabled { opacity: .6; cursor: wait; }
    pre { min-height: 60px; padding: 16px; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; border: 1px solid #394154; border-radius: 8px; background: #171c27; }
    .hint { font-size: 14px; } .error { color: #ff9a9a; } .success { color: #88e0ad; }
    .console-heading { display: flex; align-items: center; gap: 12px; }
    .console-heading h2 { margin-right: auto; }
    .console-heading button { background: #30384a; color: #e8eaf0; }
    .console-label { margin-bottom: -8px; font-size: 13px; font-weight: 700; color: #aab1c2; }
  </style>
</head>
<body>
  <h1>Ponk Playground</h1>
  <p>Write Ponk code below and run it with the local compiler.</p>
  <label for="source">Your Ponk program</label>
  <textarea id="source" spellcheck="false" aria-label="Ponk source code"></textarea>
  <div><button id="run" type="button">Run</button> <span class="hint">Shortcut: Ctrl+Enter (or Cmd+Enter)</span></div>
  <div class="console-heading">
    <h2>Console</h2>
    <span id="status" class="hint" role="status">Ready</span>
    <button id="copy" type="button">Copy output</button>
    <button id="clear" type="button">Clear</button>
  </div>
  <p class="console-label">Program output</p>
  <pre id="output" aria-live="polite">Run your program to see its output.</pre>
  <p class="console-label">Compiler and runtime messages</p>
  <pre id="diagnostics" aria-live="polite">Errors and warnings will appear here.</pre>
  <script>
    const source = document.querySelector("#source");
    const output = document.querySelector("#output");
    const diagnostics = document.querySelector("#diagnostics");
    const status = document.querySelector("#status");
    const button = document.querySelector("#run");
    const copyButton = document.querySelector("#copy");
    const clearButton = document.querySelector("#clear");
    source.value = `Let total be 0.
Repeat with number from 1 to 5:
    Add number to total.
Show "The total is {total}".`;

    async function runProgram() {
      button.disabled = true;
      button.textContent = "Running...";
      output.classList.remove("error");
      diagnostics.classList.remove("error");
      status.className = "hint";
      status.textContent = "Compiling and running...";
      output.textContent = "Compiling and running...";
      diagnostics.textContent = "";
      const started = performance.now();
      try {
        const response = await fetch("/api/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ source: source.value })
        });
        const result = await response.json();
        output.textContent = result.output || "(program produced no output)";
        diagnostics.textContent = result.error || "(no errors)";
        diagnostics.classList.toggle("error", Boolean(result.error));
        status.className = result.ok ? "hint success" : "hint error";
        status.textContent = `${result.ok ? "Succeeded" : "Failed"} · ${result.duration_ms} ms`;
      } catch (error) {
        output.textContent = "";
        diagnostics.textContent = `Could not contact the local compiler: ${error}`;
        diagnostics.classList.add("error");
        status.className = "hint error";
        status.textContent = `Request failed · ${Math.round(performance.now() - started)} ms`;
      } finally {
        button.disabled = false;
        button.textContent = "Run";
      }
    }

    clearButton.addEventListener("click", () => {
      output.textContent = "";
      diagnostics.textContent = "";
      status.className = "hint";
      status.textContent = "Console cleared";
    });
    copyButton.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(output.textContent);
        status.className = "hint success";
        status.textContent = "Output copied";
      } catch {
        status.className = "hint error";
        status.textContent = "Clipboard access is unavailable";
      }
    });
    button.addEventListener("click", runProgram);
    source.addEventListener("keydown", event => {
      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") runProgram();
    });
  </script>
</body>
</html>
"""


def _process_limits() -> None:
    if os.name != "posix":
        return
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (PLAYGROUND_TIMEOUT_SECONDS, PLAYGROUND_TIMEOUT_SECONDS))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_OUTPUT_BYTES, MAX_OUTPUT_BYTES))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _run_source(source: str) -> tuple[int, dict[str, Any]]:
    from src.cli import _compile_source

    started = time.perf_counter()
    try:
        generated = _compile_source(source, "python", "<playground>")
    except ValueError as error:
        return 400, {
            "ok": False,
            "output": "",
            "error": str(error),
            "duration_ms": round((time.perf_counter() - started) * 1000),
        }

    with tempfile.TemporaryDirectory(prefix="ponk-playground-") as directory:
        program = Path(directory) / "program.py"
        program.write_text(generated, encoding="utf-8")
        with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
            try:
                result = subprocess.run(
                    [sys.executable, "-I", str(program)],
                    cwd=directory,
                    stdout=stdout_file,
                    stderr=stderr_file,
                    check=False,
                    timeout=PLAYGROUND_TIMEOUT_SECONDS,
                    preexec_fn=_process_limits if os.name == "posix" else None,
                )
            except subprocess.TimeoutExpired:
                return 408, {
                    "ok": False,
                    "output": _read_output(stdout_file),
                    "error": f"Program exceeded the {PLAYGROUND_TIMEOUT_SECONDS}-second time limit.",
                    "duration_ms": round((time.perf_counter() - started) * 1000),
                }
            stdout = _read_output(stdout_file)
            stderr = _read_output(stderr_file)
    if result.returncode:
        return 200, {
            "ok": False,
            "output": stdout,
            "error": stderr or f"Program exited with status {result.returncode}.",
            "duration_ms": round((time.perf_counter() - started) * 1000),
        }
    return 200, {
        "ok": True,
        "output": stdout,
        "error": "",
        "duration_ms": round((time.perf_counter() - started) * 1000),
    }


def _read_output(stream: Any) -> str:
    stream.seek(0)
    return stream.read(MAX_OUTPUT_BYTES).decode("utf-8", errors="replace")


class PlaygroundHandler(BaseHTTPRequestHandler):
    server_version = "PonkPlayground"

    def do_GET(self) -> None:
        if not self._valid_local_request() or self.path != "/":
            self.send_error(404)
            return
        body = _PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if not self._valid_local_request():
            self._send_json(403, {"ok": False, "output": "", "error": "Requests must come from this local playground."})
            return
        if self.path != "/api/run":
            self._send_json(404, {"ok": False, "output": "", "error": "Unknown endpoint."})
            return
        if self.headers.get_content_type() != "application/json":
            self._send_json(415, {"ok": False, "output": "", "error": "Send the source as application/json."})
            return
        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(400, {"ok": False, "output": "", "error": "A valid Content-Length header is required."})
            return
        if content_length < 0 or content_length > MAX_SOURCE_BYTES:
            self._send_json(413, {"ok": False, "output": "", "error": f"Source must be no larger than {MAX_SOURCE_BYTES} bytes."})
            return
        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"ok": False, "output": "", "error": "Request body must be valid JSON."})
            return
        if not isinstance(payload, dict) or not isinstance(payload.get("source"), str):
            self._send_json(400, {"ok": False, "output": "", "error": "JSON body must contain a source string."})
            return
        if len(payload["source"].encode("utf-8")) > MAX_SOURCE_BYTES:
            self._send_json(413, {"ok": False, "output": "", "error": f"Source must be no larger than {MAX_SOURCE_BYTES} bytes."})
            return
        status, result = _run_source(payload["source"])
        self._send_json(status, result)

    def _valid_local_request(self) -> bool:
        port = self.server.server_port
        allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host", "").lower() not in allowed_hosts:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin in {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        print(f"playground: {format % args}", file=sys.stderr)


def serve(port: int = 8000) -> None:
    if not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535.")
    server = HTTPServer(("127.0.0.1", port), PlaygroundHandler)
    print(f"Ponk Playground running at http://127.0.0.1:{port} (press Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Ponk Playground.")
    finally:
        server.server_close()
