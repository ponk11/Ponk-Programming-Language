from __future__ import annotations

import http.client
import json
import threading
import unittest
from http.server import HTTPServer

from src.playground import PlaygroundHandler


class PlaygroundHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = HTTPServer(("127.0.0.1", 0), PlaygroundHandler)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.port = self.server.server_port

    def tearDown(self) -> None:
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def _request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, str, str]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        result = response.status, response.getheader("Content-Type", ""), response.read().decode()
        connection.close()
        return result

    def test_serves_browser_editor(self) -> None:
        status, content_type, body = self._request("GET", "/")

        self.assertEqual(status, 200)
        self.assertTrue(content_type.startswith("text/html"))
        self.assertIn("Ponk Studio", body)
        self.assertIn("FILES", body)
        self.assertIn('id="project-select"', body)
        self.assertIn('id="new-project"', body)
        self.assertIn('id="import-files"', body)
        self.assertIn('id="import-project"', body)
        self.assertIn('id="export-project"', body)
        self.assertIn("New file", body)
        self.assertIn("localStorage", body)
        self.assertIn("Run program", body)
        self.assertIn("/api/run", body)
        self.assertIn("/api/check", body)
        self.assertIn("Live code helper", body)
        self.assertIn("Start a comment with <code>***</code>", body)
        self.assertIn("Preview website", body)
        self.assertIn("Quick guide &amp; live helper", body)
        self.assertIn("body: JSON.stringify({ files: { [filename]: files[filename] } })", body)
        self.assertIn("filename !== activeFile", body)
        self.assertIn("function clearPreview()", body)
        self.assertIn("/api/preview", body)
        self.assertIn('id="toggle-preview"', body)
        self.assertIn('id="toggle-debugger"', body)
        self.assertIn('id="toggle-console"', body)
        self.assertIn(".preview-panel[hidden], .debugger[hidden], .console-area[hidden]", body)
        self.assertIn("/api/debug", body)
        self.assertIn("Debugger", body)
        self.assertIn("Copy output", body)
        self.assertIn("Compiler and runtime messages", body)
        self.assertIn("outputLabel.textContent = `Program output · ${activeFile}`", body)
        self.assertIn("outputsByFile[activeFile]", body)

    def test_compiles_and_runs_a_multi_file_project(self) -> None:
        body = json.dumps(
            {
                "files": {
                    "main.ponk": 'Let answer be double from 21\nShow "Answer: {answer}"',
                    "helpers.ponk": (
                        'To double from value:\n'
                        '    Show "Doubling {value}"\n'
                        '    Give back value times 2'
                    ),
                }
            }
        ).encode()
        status, _, response = self._request(
            "POST",
            "/api/run",
            body,
            {"Content-Type": "application/json"},
        )

        self.assertEqual(status, 200)
        result = json.loads(response)
        self.assertTrue(result["ok"])
        self.assertEqual(result["output"], "Doubling 21\nAnswer: 42\n")
        self.assertEqual(
            result["outputs"],
            {"helpers.ponk": "Doubling 21\n", "main.ponk": "Answer: 42\n"},
        )

    def test_live_check_accepts_comments_and_returns_suggestions(self) -> None:
        valid = json.dumps(
            {"files": {"main.ponk": "*** a helpful comment\nShow 42"}}
        ).encode()
        status, _, response = self._request(
            "POST", "/api/check", valid, {"Content-Type": "application/json"}
        )
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(response)["ok"])

        invalid = json.dumps({"source": "Show missing value"}).encode()
        status, _, response = self._request(
            "POST", "/api/check", invalid, {"Content-Type": "application/json"}
        )
        self.assertEqual(status, 400)
        self.assertIn("Suggestion:", json.loads(response)["error"])

    def test_module_import_requires_a_project_file(self) -> None:
        body = json.dumps(
            {"files": {"main.ponk": "Use helpers\nShow 1"}}
        ).encode()
        status, _, response = self._request(
            "POST", "/api/check", body, {"Content-Type": "application/json"}
        )

        self.assertEqual(status, 400)
        self.assertIn("main.ponk:1", json.loads(response)["error"])

    def test_module_import_uses_a_sibling_ponk_file(self) -> None:
        body = json.dumps(
            {
                "files": {
                    "main.ponk": "Use helpers\nLet answer be double from 21\nShow answer",
                    "helpers.ponk": "To double from value:\n    Give back value times 2",
                }
            }
        ).encode()
        status, _, response = self._request(
            "POST", "/api/run", body, {"Content-Type": "application/json"}
        )

        self.assertEqual(status, 200)
        self.assertEqual(json.loads(response)["output"], "42\n")

    def test_preview_returns_a_renderable_web_page(self) -> None:
        body = json.dumps({"source": 'Show "Welcome to my site"'}).encode()
        status, _, response = self._request(
            "POST",
            "/api/preview",
            body,
            {"Content-Type": "application/json"},
        )

        self.assertEqual(status, 200)
        result = json.loads(response)
        self.assertTrue(result["ok"])
        self.assertIn("<main id=\"app\"", result["html"])
        self.assertIn("ponkShow(`Welcome to my site`)", result["html"])
        self.assertIn("main p:first-child", result["html"])

    def test_debug_returns_source_lines_and_variable_snapshots(self) -> None:
        source = (
            "Let score be 0\n"
            "Repeat with index from 1 to 3:\n"
            "    Add index to score\n"
            "Show score\n"
        )
        body = json.dumps({"files": {"main.ponk": source}}).encode()
        status, _, response = self._request(
            "POST",
            "/api/debug",
            body,
            {"Content-Type": "application/json"},
        )

        self.assertEqual(status, 200)
        result = json.loads(response)
        self.assertTrue(result["ok"])
        self.assertEqual(result["output"], "6\n")
        self.assertEqual(result["outputs"], {"main.ponk": "6\n"})
        self.assertTrue(result["steps"])
        self.assertTrue(all(step["filename"] == "main.ponk" for step in result["steps"]))
        self.assertTrue(any(step["line"] == 3 for step in result["steps"]))
        self.assertTrue(any(step["variables"].get("score") == 6 for step in result["steps"]))

    def test_debug_groups_output_by_source_file(self) -> None:
        body = json.dumps(
            {
                "files": {
                    "main.ponk": 'Let answer be helper from 0\nShow "Main: {answer}"',
                    "helper.ponk": (
                        'To helper from value:\n'
                        '    Show "From helper"\n'
                        '    Give back 42'
                    ),
                }
            }
        ).encode()
        status, _, response = self._request(
            "POST",
            "/api/debug",
            body,
            {"Content-Type": "application/json"},
        )

        self.assertEqual(status, 200)
        result = json.loads(response)
        self.assertTrue(result["ok"])
        self.assertEqual(result["output"], "From helper\nMain: 42\n")
        self.assertEqual(
            result["outputs"],
            {"helper.ponk": "From helper\n", "main.ponk": "Main: 42\n"},
        )

    def test_project_diagnostics_name_the_source_file(self) -> None:
        body = json.dumps(
            {
                "files": {
                    "main.ponk": "Show 1",
                    "helpers.ponk": "Show unknown",
                }
            }
        ).encode()
        status, _, response = self._request(
            "POST",
            "/api/run",
            body,
            {"Content-Type": "application/json"},
        )

        self.assertEqual(status, 400)
        self.assertIn("helpers.ponk:1", json.loads(response)["error"])

    def test_project_rejects_non_source_filenames(self) -> None:
        body = json.dumps({"files": {"../main.ponk": "Show 1"}}).encode()
        status, _, response = self._request(
            "POST",
            "/api/run",
            body,
            {"Content-Type": "application/json"},
        )

        self.assertEqual(status, 400)
        self.assertIn("filenames must be simple names", json.loads(response)["error"])

    def test_project_rejects_legacy_plain_extension(self) -> None:
        body = json.dumps({"files": {"main.plain": "Show 1"}}).encode()
        status, _, response = self._request(
            "POST",
            "/api/run",
            body,
            {"Content-Type": "application/json"},
        )

        self.assertEqual(status, 400)
        self.assertIn(".ponk", json.loads(response)["error"])

    def test_compiles_and_runs_submitted_source(self) -> None:
        body = json.dumps({"source": 'Let answer be 6 times 7.\nShow "Answer: {answer}".'}).encode()
        status, content_type, response = self._request(
            "POST",
            "/api/run",
            body,
            {"Content-Type": "application/json"},
        )

        self.assertEqual(status, 200)
        self.assertTrue(content_type.startswith("application/json"))
        result = json.loads(response)
        self.assertTrue(result["ok"])
        self.assertEqual(result["output"], "Answer: 42\n")
        self.assertEqual(result["error"], "")
        self.assertGreaterEqual(result["duration_ms"], 0)

    def test_returns_compiler_diagnostics_for_invalid_source(self) -> None:
        body = json.dumps({"source": "Show unknown value."}).encode()
        status, _, response = self._request(
            "POST",
            "/api/run",
            body,
            {"Content-Type": "application/json"},
        )

        self.assertEqual(status, 400)
        self.assertIn("used before it is defined", json.loads(response)["error"])

    def test_rejects_non_local_host_header(self) -> None:
        status, _, response = self._request(
            "POST",
            "/api/run",
            b'{"source":"Show 1."}',
            {"Content-Type": "application/json", "Host": "example.com"},
        )

        self.assertEqual(status, 403)
        self.assertFalse(json.loads(response)["ok"])

    def test_accepts_loopback_origin_aliases(self) -> None:
        status, _, response = self._request(
            "POST",
            "/api/check",
            b'{"source":"Show 1"}',
            {
                "Content-Type": "application/json",
                "Host": f"localhost:{self.port}",
                "Origin": f"http://127.0.0.1:{self.port}",
            },
        )

        self.assertEqual(status, 200)
        self.assertTrue(json.loads(response)["ok"])

    def test_accepts_codespaces_forwarded_origin(self) -> None:
        status, _, response = self._request(
            "POST",
            "/api/check",
            b'{"source":"Show 1"}',
            {
                "Content-Type": "application/json",
                "Host": "test-8000.app.github.dev",
                "Origin": "https://test-8000.app.github.dev",
            },
        )

        self.assertEqual(status, 200)
        self.assertTrue(json.loads(response)["ok"])

    def test_rejects_untrusted_forwarded_origin(self) -> None:
        status, _, response = self._request(
            "POST",
            "/api/check",
            b'{"source":"Show 1"}',
            {
                "Content-Type": "application/json",
                "Host": "example.com",
                "Origin": "https://example.com",
            },
        )

        self.assertEqual(status, 403)
        self.assertFalse(json.loads(response)["ok"])

    def test_rejects_non_local_origin(self) -> None:
        status, _, response = self._request(
            "POST",
            "/api/check",
            b'{"source":"Show 1"}',
            {
                "Content-Type": "application/json",
                "Origin": f"http://example.com:{self.port}",
            },
        )

        self.assertEqual(status, 403)
        self.assertFalse(json.loads(response)["ok"])


if __name__ == "__main__":
    unittest.main()
