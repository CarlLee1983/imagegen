"""
test_failures.py — 失敗時仍只輸出一行 stderr，不丟 traceback。
全部走 CLI process boundary。
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGEGEN = os.path.join(REPO_ROOT, "imagegen.py")
FAKE_API_KEY = "test-key-do-not-leak"
_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20


def _run(*args, base_url: str | None = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.pop("OPENAI_API_KEY", None)
    env.pop("OPENAI_BASE_URL", None)
    env["OPENAI_API_KEY"] = FAKE_API_KEY
    if base_url is not None:
        env["OPENAI_BASE_URL"] = base_url
    return subprocess.run(
        [sys.executable, IMAGEGEN, *args],
        capture_output=True, text=True, env=env,
    )


def _one_stderr_line(test: unittest.TestCase, result: subprocess.CompletedProcess) -> None:
    test.assertNotEqual(result.returncode, 0)
    lines = [line for line in result.stderr.splitlines() if line.strip()]
    test.assertEqual(len(lines), 1, result.stderr)
    test.assertNotIn("Traceback", result.stderr)
    test.assertNotIn('"status": "ok"', result.stdout)
    test.assertNotIn('"status":"ok"', result.stdout)


class _JsonServer:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self.body = body
        self.status = status
        self.port = 0
        self.requests = 0
        self._srv: HTTPServer | None = None

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def start(self) -> "_JsonServer":
        fake = self

        class _H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                self.rfile.read(n)
                fake.requests += 1
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(fake.body)))
                self.end_headers()
                self.wfile.write(fake.body)

            def log_message(self, *_a):
                pass

        self._srv = HTTPServer(("127.0.0.1", 0), _H)
        self.port = self._srv.server_address[1]
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()
        return self

    def stop(self) -> None:
        if self._srv:
            self._srv.shutdown()
            self._srv.server_close()


class TestFailureContract(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def out(self) -> str:
        return os.path.join(self.tmpdir, "out.png")

    def test_missing_prompt_is_one_stderr_line(self):
        # spec: On failure, print one error line to stderr and exit non-zero.
        result = _run("--output", self.out())
        _one_stderr_line(self, result)

    def test_non_utf8_prompt_file_is_one_stderr_line(self):
        prompt_file = os.path.join(self.tmpdir, "prompt.txt")
        with open(prompt_file, "wb") as fh:
            fh.write(b"\xff\xfe")
        result = _run("--prompt-file", prompt_file, "--output", self.out())
        _one_stderr_line(self, result)

    def test_invalid_base64_is_one_stderr_line(self):
        body = json.dumps({"data": [{"b64_json": "%%%"}]}).encode()
        server = _JsonServer(body).start()
        try:
            result = _run("--prompt", "cat", "--output", self.out(), base_url=server.base_url)
            _one_stderr_line(self, result)
            self.assertFalse(os.path.exists(self.out()))
        finally:
            server.stop()

    def test_null_image_payload_is_one_stderr_line(self):
        body = json.dumps({"data": [{"b64_json": None}]}).encode()
        server = _JsonServer(body).start()
        try:
            result = _run("--prompt", "cat", "--output", self.out(), base_url=server.base_url)
            _one_stderr_line(self, result)
        finally:
            server.stop()

    def test_missing_output_directory_fails_before_provider(self):
        # spec: invalid ... or missing files fail before any paid request
        server = _JsonServer(json.dumps({"data": [{"b64_json": "AAAA"}]}).encode()).start()
        missing = os.path.join(self.tmpdir, "nope", "out.png")
        try:
            result = _run("--prompt", "cat", "--output", missing, base_url=server.base_url)
            _one_stderr_line(self, result)
            self.assertEqual(server.requests, 0)
        finally:
            server.stop()

    def test_provider_format_mismatch_fails(self):
        # spec: If a Provider cannot honor a requested generic option, fail
        payload = base64.b64encode(_PNG).decode()
        body = json.dumps({
            "data": [{"b64_json": payload}],
            "output_format": "png",
        }).encode()
        server = _JsonServer(body).start()
        out = os.path.join(self.tmpdir, "out.jpg")
        try:
            result = _run(
                "--prompt", "cat",
                "--format", "jpeg",
                "--output", out,
                base_url=server.base_url,
            )
            _one_stderr_line(self, result)
            self.assertFalse(os.path.exists(out))
        finally:
            server.stop()

    def test_success_json_uses_provider_model_and_format(self):
        # spec: model and format are the values actually used.
        payload = base64.b64encode(_PNG).decode()
        body = json.dumps({
            "data": [{"b64_json": payload}],
            "model": "gpt-image-2-2026-04-21",
            "output_format": "png",
        }).encode()
        server = _JsonServer(body).start()
        try:
            result = _run(
                "--prompt", "cat",
                "--output", self.out(),
                "--model", "gpt-image-2",
                base_url=server.base_url,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data["model"], "gpt-image-2-2026-04-21")
            self.assertEqual(data["format"], "png")
        finally:
            server.stop()


class TestEditFileFailures(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_unreadable_reference_image_is_one_stderr_line(self):
        ref = os.path.join(self.tmpdir, "ref.png")
        with open(ref, "wb") as fh:
            fh.write(_PNG)
        os.chmod(ref, 0)
        out = os.path.join(self.tmpdir, "out.png")
        try:
            result = _run("--prompt", "cat", "--ref", ref, "--output", out)
            _one_stderr_line(self, result)
        finally:
            os.chmod(ref, 0o644)
