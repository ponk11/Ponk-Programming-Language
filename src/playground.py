"""Local browser playground for editing and running Ponk programs."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

MAX_SOURCE_BYTES = 64 * 1024
MAX_REQUEST_BYTES = 256 * 1024
MAX_PROJECT_FILES = 50
PLAYGROUND_TIMEOUT_SECONDS = 3
MAX_OUTPUT_BYTES = 1024 * 1024

_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Ponk Studio</title>
  <style>
    :root { color-scheme: dark; font: 15px system-ui, sans-serif; background: #0c1018; color: #e8eaf0; }
    * { box-sizing: border-box; }
    body { margin: 0; min-height: 100vh; }
    button { border: 1px solid #384256; border-radius: 6px; background: #202737; color: #e8eaf0; padding: 8px 12px; font: inherit; cursor: pointer; }
    button:hover { background: #2a3448; }
    button:disabled { opacity: .55; cursor: not-allowed; }
    .topbar { display: flex; align-items: center; gap: 14px; padding: 12px 20px; border-bottom: 1px solid #293143; background: #121824; }
    .brand { margin: 0; font-size: 20px; }
    .local-badge { border: 1px solid #275c48; border-radius: 99px; padding: 3px 9px; color: #88e0ad; font-size: 12px; }
    .top-hint { margin-left: auto; color: #aab1c2; font-size: 13px; }
    .workspace { display: grid; grid-template-columns: 220px minmax(0, 1fr); min-height: calc(100vh - 57px); }
    .sidebar { padding: 16px 10px; border-right: 1px solid #293143; background: #111722; }
    .project-heading { display: flex; align-items: center; justify-content: space-between; padding: 0 7px 10px; color: #aab1c2; font-size: 12px; font-weight: 700; letter-spacing: .08em; }
    .project-heading button { padding: 4px 9px; font-size: 18px; line-height: 1; }
    #file-list { display: grid; gap: 3px; }
    .file-item { width: 100%; border-color: transparent; background: transparent; text-align: left; }
    .file-item.active { border-color: #434a72; background: #25283e; color: #c9c4ff; }
    .sidebar-hint { margin: 18px 7px; color: #8f99ad; font-size: 12px; line-height: 1.6; }
    .main { min-width: 0; display: flex; flex-direction: column; padding: 16px 20px 24px; gap: 12px; }
    .filebar, .runbar, .console-heading { display: flex; align-items: center; gap: 8px; }
    .filename { overflow: hidden; margin-right: auto; font: 14px ui-monospace, monospace; text-overflow: ellipsis; white-space: nowrap; }
    #source { width: 100%; min-height: 43vh; flex: 1 1 400px; padding: 16px; border: 1px solid #394154; border-radius: 8px; outline: none; background: #141a25; color: #f0f3fa; font: 15px/1.65 ui-monospace, monospace; tab-size: 4; resize: vertical; }
    #source:focus { border-color: #8b7bff; }
    .run-button { border-color: #8b7bff; background: #8b7bff; color: #101018; font-weight: 700; }
    .run-button:hover { background: #a095ff; }
    .hint { color: #aab1c2; font-size: 13px; }
    .error { color: #ff9a9a; } .success { color: #88e0ad; }
    .console-heading h2 { margin: 0 auto 0 0; font-size: 16px; }
    .console-heading button { padding: 6px 10px; }
    .console-label { margin: 0 0 -7px; color: #aab1c2; font-size: 12px; font-weight: 700; }
    pre { min-height: 54px; max-height: 180px; margin: 0; padding: 13px; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; border: 1px solid #394154; border-radius: 8px; background: #141a25; }
    @media (max-width: 680px) {
      .workspace { grid-template-columns: 1fr; }
      .sidebar { border-right: 0; border-bottom: 1px solid #293143; }
      #file-list { display: flex; overflow-x: auto; }
      .file-item { width: auto; flex: 0 0 auto; }
      .sidebar-hint { display: none; }
      .main { padding: 12px; }
      .top-hint { display: none; }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <h1 class="brand">Ponk Studio</h1>
    <span class="local-badge">Local workspace</span>
    <span id="save-status" class="hint" role="status">Saved in this browser</span>
    <span class="top-hint">Ctrl+Enter / Cmd+Enter to run project</span>
  </header>
  <div class="workspace">
    <aside class="sidebar" aria-label="Project files">
      <div class="project-heading"><span>PROJECT FILES</span><button id="new-file" type="button" aria-label="New file" title="New file">+</button></div>
      <nav id="file-list" aria-label="Files"></nav>
      <p class="sidebar-hint">Files are saved in this browser. Run compiles the whole project, so functions in one file can be used from another.</p>
    </aside>
    <main class="main">
      <div class="filebar">
        <span id="active-name" class="filename"></span>
        <button id="rename-file" type="button">Rename</button>
        <button id="delete-file" type="button">Delete</button>
      </div>
      <label for="source" class="hint">Ponk source</label>
      <textarea id="source" spellcheck="false" aria-label="Ponk source code"></textarea>
      <div class="runbar">
        <button id="run" class="run-button" type="button">Run project</button>
        <span id="status" class="hint" role="status">Ready</span>
      </div>
      <div class="console-heading">
        <h2>Console</h2>
        <button id="copy" type="button">Copy output</button>
        <button id="clear" type="button">Clear</button>
      </div>
      <p class="console-label">Program output</p>
      <pre id="output" aria-live="polite">Run your project to see its output.</pre>
      <p class="console-label">Compiler and runtime messages</p>
      <pre id="diagnostics" aria-live="polite">Errors and warnings will appear here.</pre>
    </main>
  </div>
  <script>
    const source = document.querySelector("#source");
    const output = document.querySelector("#output");
    const diagnostics = document.querySelector("#diagnostics");
    const status = document.querySelector("#status");
    const saveStatus = document.querySelector("#save-status");
    const button = document.querySelector("#run");
    const copyButton = document.querySelector("#copy");
    const clearButton = document.querySelector("#clear");
    const fileList = document.querySelector("#file-list");
    const activeName = document.querySelector("#active-name");
    const renameButton = document.querySelector("#rename-file");
    const deleteButton = document.querySelector("#delete-file");
    const storageKey = "ponk.studio.workspace.v1";
    const defaultFiles = {
      "main.plain": `Let answer be double from 21
Show "Answer: {answer}"`,
      "helpers.plain": `To double from value:
    Give back value times 2`
    };
    const validFilename = name => /^[A-Za-z0-9][A-Za-z0-9 _-]{0,55}\\.plain$/i.test(name);
    let files = JSON.parse(JSON.stringify(defaultFiles));
    let activeFile = "main.plain";

    try {
      const saved = localStorage.getItem(storageKey);
      if (saved !== null) {
        const workspace = JSON.parse(saved);
        if (!workspace || typeof workspace !== "object" || !workspace.files ||
            typeof workspace.files !== "object" || Array.isArray(workspace.files) ||
            Object.keys(workspace.files).length === 0 ||
            Object.keys(workspace.files).some(name => !validFilename(name) || typeof workspace.files[name] !== "string")) {
          throw new Error("Saved workspace has an invalid format.");
        }
        files = workspace.files;
        activeFile = validFilename(workspace.activeFile) && files[workspace.activeFile]
          ? workspace.activeFile : Object.keys(files)[0];
      }
    } catch (error) {
      saveStatus.textContent = `Could not restore saved files: ${error.message}`;
      saveStatus.className = "hint error";
    }

    function saveWorkspace() {
      try {
        localStorage.setItem(storageKey, JSON.stringify({ files, activeFile }));
        saveStatus.textContent = "Saved in this browser";
        saveStatus.className = "hint success";
      } catch (error) {
        saveStatus.textContent = `Could not save workspace: ${error.message}`;
        saveStatus.className = "hint error";
      }
    }

    function renderFiles() {
      fileList.replaceChildren();
      const names = Object.keys(files).sort((left, right) => {
        if (left === "main.plain") return -1;
        if (right === "main.plain") return 1;
        return left.localeCompare(right);
      });
      for (const name of names) {
        const item = document.createElement("button");
        item.type = "button";
        item.className = `file-item${name === activeFile ? " active" : ""}`;
        item.textContent = name;
        item.setAttribute("aria-current", name === activeFile ? "page" : "false");
        item.addEventListener("click", () => openFile(name));
        fileList.append(item);
      }
      activeName.textContent = activeFile;
      source.value = files[activeFile];
      deleteButton.disabled = names.length <= 1;
    }

    function openFile(name) {
      activeFile = name;
      renderFiles();
      saveWorkspace();
    }

    document.querySelector("#new-file").addEventListener("click", () => {
      const name = prompt("New file name (end it with .plain):", "new-file.plain");
      if (name === null) return;
      if (!validFilename(name)) {
        status.className = "hint error";
        status.textContent = "Use a simple filename ending in .plain.";
        return;
      }
      if (Object.hasOwn(files, name)) {
        status.className = "hint error";
        status.textContent = "A file with that name already exists.";
        return;
      }
      files[name] = "";
      activeFile = name;
      renderFiles();
      saveWorkspace();
      source.focus();
    });

    renameButton.addEventListener("click", () => {
      const name = prompt("Rename file:", activeFile);
      if (name === null || name === activeFile) return;
      if (!validFilename(name)) {
        status.className = "hint error";
        status.textContent = "Use a simple filename ending in .plain.";
        return;
      }
      if (Object.hasOwn(files, name)) {
        status.className = "hint error";
        status.textContent = "A file with that name already exists.";
        return;
      }
      files[name] = files[activeFile];
      delete files[activeFile];
      activeFile = name;
      renderFiles();
      saveWorkspace();
    });

    deleteButton.addEventListener("click", () => {
      if (Object.keys(files).length <= 1 || !confirm(`Delete ${activeFile}?`)) return;
      delete files[activeFile];
      activeFile = Object.keys(files)[0];
      renderFiles();
      saveWorkspace();
    });

    async function runProgram() {
      saveWorkspace();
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
          body: JSON.stringify({ files })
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
    source.addEventListener("input", () => {
      files[activeFile] = source.value;
      saveWorkspace();
    });
    renderFiles();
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


def _run_source(
    source: str,
    source_map: dict[int, tuple[str, int]] | None = None,
) -> tuple[int, dict[str, Any]]:
    from src.cli import _compile_source

    started = time.perf_counter()
    try:
        generated = _compile_source(source, "python", "<playground>")
    except ValueError as error:
        message = str(error)
        if source_map:
            message = re.sub(
                r"(?m)^Line (\d+)(?=[:,])",
                lambda match: _format_source_location(int(match.group(1)), source_map),
                message,
            )
        return 400, {
            "ok": False,
            "output": "",
            "error": message,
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


def _format_source_location(line: int, source_map: dict[int, tuple[str, int]]) -> str:
    location = source_map.get(line)
    if location is None:
        return f"Line {line}"
    filename, local_line = location
    return f"{filename}:{local_line}"


def _merge_project_files(files: dict[str, Any]) -> tuple[str, dict[int, tuple[str, int]]]:
    if not files:
        raise ValueError("Project must contain at least one source file.")
    if len(files) > MAX_PROJECT_FILES:
        raise ValueError(f"Project cannot contain more than {MAX_PROJECT_FILES} files.")

    total_bytes = 0
    for filename, content in files.items():
        if not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9 _-]{0,55}\.plain", filename, re.IGNORECASE
        ):
            raise ValueError("Project filenames must be simple names ending in .plain.")
        if not isinstance(content, str):
            raise ValueError(f"Source for {filename} must be a string.")
        total_bytes += len(content.encode("utf-8"))
    if total_bytes > MAX_SOURCE_BYTES:
        raise ValueError(f"Project source must total no more than {MAX_SOURCE_BYTES} bytes.")

    lines: list[str] = []
    source_map: dict[int, tuple[str, int]] = {}
    ordered_names = sorted(files, key=lambda name: (name != "main.plain", name.lower()))
    for filename in ordered_names:
        for local_line, text in enumerate(files[filename].splitlines(), 1):
            lines.append(text)
            source_map[len(lines)] = (filename, local_line)
    return "\n".join(lines), source_map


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
        if content_length < 0 or content_length > MAX_REQUEST_BYTES:
            self._send_json(413, {"ok": False, "output": "", "error": f"Request must be no larger than {MAX_REQUEST_BYTES} bytes."})
            return
        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"ok": False, "output": "", "error": "Request body must be valid JSON."})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"ok": False, "output": "", "error": "JSON body must be an object."})
            return
        if "files" in payload:
            if not isinstance(payload["files"], dict):
                self._send_json(400, {"ok": False, "output": "", "error": "Project files must be a filename-to-source object."})
                return
            try:
                project_source, source_map = _merge_project_files(payload["files"])
            except ValueError as error:
                self._send_json(400, {"ok": False, "output": "", "error": str(error)})
                return
            status, result = _run_source(project_source, source_map)
        else:
            if not isinstance(payload.get("source"), str):
                self._send_json(400, {"ok": False, "output": "", "error": "JSON body must contain a source string or project files."})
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
