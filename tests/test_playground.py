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
        self.assertIn("PROJECT FILES", body)
        self.assertIn("New file", body)
        self.assertIn("localStorage", body)
        self.assertIn("Run project", body)
        self.assertIn("/api/run", body)
        self.assertIn("Copy output", body)
        self.assertIn("Compiler and runtime messages", body)

    def test_compiles_and_runs_a_multi_file_project(self) -> None:
        body = json.dumps(
            {
                "files": {
                    "main.plain": 'Let answer be double from 21\nShow "Answer: {answer}"',
                    "helpers.plain": "To double from value:\n    Give back value times 2",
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
        self.assertEqual(result["output"], "Answer: 42\n")

    def test_project_diagnostics_name_the_source_file(self) -> None:
        body = json.dumps(
            {
                "files": {
                    "main.plain": "Show 1",
                    "helpers.plain": "Show unknown",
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
        self.assertIn("helpers.plain:1", json.loads(response)["error"])

    def test_project_rejects_non_source_filenames(self) -> None:
        body = json.dumps({"files": {"../main.plain": "Show 1"}}).encode()
        status, _, response = self._request(
            "POST",
            "/api/run",
            body,
            {"Content-Type": "application/json"},
        )

        self.assertEqual(status, 400)
        self.assertIn("filenames must be simple names", json.loads(response)["error"])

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


if __name__ == "__main__":
    unittest.main()
