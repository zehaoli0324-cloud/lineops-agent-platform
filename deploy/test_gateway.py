"""Transport regressions for the portable runner, using a local fake endpoint."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest

from deploy.gateway import Gateway


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        owner = self
        self.body = {"output": [], "status": "completed", "model": "test-model",
                     "usage": {"input_tokens": 20, "output_tokens": 5, "total_tokens": 25}}
        self.status = 200
        self.calls = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                owner.calls.append((self.path, self.headers.get("Authorization"),
                                    json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(owner.status)
                self.end_headers()
                self.wfile.write(json.dumps(owner.body).encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.limits = dict(wall_seconds=60, model_requests=2, total_tokens_soft=25,
                           output_tokens_soft=50, response_output_tokens=10)
        self.gateway = Gateway(Path(self.temporary.name),
            f"http://127.0.0.1:{self.server.server_port}/v1/responses", "test-secret", "test-model", self.limits)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temporary.cleanup()

    def call(self):
        return self.gateway.call({"model": "test-model", "instructions": "solve", "tools": [], "input": []})

    def test_metering_auth_budget_and_secret_not_archived(self):
        self.call()
        self.assertEqual(self.calls[0][0:2], ("/v1/responses", "Bearer test-secret"))
        self.assertFalse(self.calls[0][2]["store"])
        self.assertEqual(self.calls[0][2]["max_output_tokens"], 10)
        with self.assertRaisesRegex(RuntimeError, "model_budget_exhausted"):
            self.call()
        self.assertEqual(len(self.calls), 1)
        for path in Path(self.temporary.name).glob("*"):
            self.assertNotIn("test-secret", path.read_text())

    def test_missing_usage_stops_future_calls(self):
        self.body.pop("usage")
        with self.assertRaises(RuntimeError):
            self.call()
        with self.assertRaises(RuntimeError):
            self.call()
        self.assertEqual(len(self.calls), 1)

    def test_http_failure_preserved_without_body(self):
        self.status, self.body = 401, {"error": "sensitive-provider-detail"}
        with self.assertRaisesRegex(RuntimeError, "upstream_http_401"):
            self.call()
        usage = json.loads((Path(self.temporary.name) / "model-usage.json").read_text())
        self.assertEqual(usage["requests"], 1)
        self.assertEqual(usage["error"], "upstream_http_401")
        self.assertNotIn("sensitive-provider-detail", json.dumps(usage))

    def test_bad_usage_sum_rejected(self):
        self.body["usage"]["total_tokens"] = 24
        with self.assertRaises(RuntimeError):
            self.call()

    def test_invalid_url_credentials_rejected(self):
        with self.assertRaises(ValueError):
            Gateway(Path(self.temporary.name), "https://user:secret@example.com/responses", "key", "m", self.limits)


if __name__ == "__main__":
    unittest.main()
