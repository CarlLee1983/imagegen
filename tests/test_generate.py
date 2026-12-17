"""
test_generate.py — Ticket 01 驗收測試

全部走 CLI process boundary（python3 imagegen.py ...）。
需要 Provider 呼叫的測試把 HTTP 指向 127.0.0.1 上的 _FakeServer。
不 import imagegen_lib 任何模組。
"""
import base64
import hashlib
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
PYTHON_311 = (
    "/Users/carl/.local/share/uv/python/"
    "cpython-3.11.13-macos-aarch64-none/bin/python3.11"
)

# 各格式最小假位元組（fake server 回傳這些內容）
_PNG  = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 20
_WEBP = b"RIFF\x20\x00\x00\x00WEBP" + b"\x00" * 20
_GIF  = b"GIF89a" + b"\x00" * 20
_SVG  = b'<svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>'

FORMAT_BYTES: dict[str, bytes] = {
    "png": _PNG, "jpeg": _JPEG, "webp": _WEBP, "gif": _GIF, "svg": _SVG,
}
# 各格式對應測試用副檔名
FORMAT_EXT: dict[str, str] = {
    "png": ".png", "jpeg": ".jpg", "webp": ".webp", "gif": ".gif", "svg": ".svg",
}


def _success_resp(fmt: str = "png", include_usage: bool = True) -> str:
    b64 = base64.b64encode(FORMAT_BYTES[fmt]).decode()
    body: dict = {"data": [{"b64_json": b64}]}
    if include_usage:
        body["usage"] = {"input_tokens": 10, "output_tokens": 20}
    return json.dumps(body)


def _error_resp(msg: str = "access denied", code: int = 400) -> tuple[str, int]:
    body = json.dumps({"error": {"message": msg, "type": "invalid_request_error"}})
    return body, code


# ---------------------------------------------------------------------------
# Fake HTTP server（只綁 127.0.0.1）
# ---------------------------------------------------------------------------

class _FakeServer:
    """Fake OpenAI /v1/images/generations endpoint，只綁 loopback。"""

    def __init__(self, response: str | None = None, status: int = 200) -> None:
        self.requests: list[dict] = []
        self._response = response or _success_resp()
        self._status = status
        self._srv: HTTPServer | None = None
        self.port: int = 0

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def start(self) -> "_FakeServer":
        fake = self

        class _H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(n)
                fake.requests.append({
                    "path": self.path,
                    "headers": dict(self.headers),
                    "body": json.loads(raw) if raw else {},
                })
                resp = fake._response.encode()
                self.send_response(fake._status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)

            def log_message(self, *_a):
                pass

        self._srv = HTTPServer(("127.0.0.1", 0), _H)
        self.port = self._srv.server_address[1]
        t = threading.Thread(target=self._srv.serve_forever, daemon=True)
        t.start()
        return self

    def stop(self):
        if self._srv:
            self._srv.shutdown()
            self._srv.server_close()


# ---------------------------------------------------------------------------
# 通用 helper
# ---------------------------------------------------------------------------

def _run(
    *args,
    api_key: str | None = FAKE_API_KEY,
    base_url: str | None = None,
    python: str | None = None,
) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.pop("OPENAI_API_KEY", None)
    env.pop("OPENAI_BASE_URL", None)
    if api_key is not None:
        env["OPENAI_API_KEY"] = api_key
    if base_url is not None:
        env["OPENAI_BASE_URL"] = base_url
    interp = python or sys.executable
    return subprocess.run(
        [interp, IMAGEGEN, *args],
        capture_output=True, text=True, env=env,
    )


# ---------------------------------------------------------------------------
# Base class：每個 test method 有獨立的 tmpdir 與 fake server
# ---------------------------------------------------------------------------

class _SC(unittest.TestCase):
    """ServerCase base — 在 setUp 建立 tmpdir 與 fake server。"""

    _fmt: str = "png"
    _include_usage: bool = True
    _srv_status: int = 200
    _srv_response: str | None = None  # None → 由 _fmt/_include_usage 生成

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        resp = self._srv_response or _success_resp(self._fmt, self._include_usage)
        self.srv = _FakeServer(response=resp, status=self._srv_status).start()

    def tearDown(self):
        self.srv.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def out(self, name: str | None = None) -> str:
        if name is None:
            name = f"img{FORMAT_EXT[self._fmt]}"
        return os.path.join(self.tmpdir, name)

    def cli(self, *args, api_key: str | None = FAKE_API_KEY, **kwargs) -> subprocess.CompletedProcess:
        return _run(*args, api_key=api_key, base_url=self.srv.base_url, **kwargs)


# ===========================================================================
# 1. Generate 成功路徑
# ===========================================================================

class TestGenerateSuccess(_SC):

    def test_exit_code_0(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_output_file_written(self):
        out = self.out()
        self.cli("--prompt", "cat", "--output", out)
        self.assertTrue(os.path.isfile(out))

    def test_output_bytes_match_provider_response(self):
        out = self.out()
        self.cli("--prompt", "cat", "--output", out)
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(), _PNG)

    def test_stdout_is_one_json_line(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        lines = [l for l in r.stdout.splitlines() if l.strip()]
        self.assertEqual(len(lines), 1)
        json.loads(lines[0])  # must be valid JSON

    def test_stdout_has_all_required_fields(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        obj = json.loads(r.stdout.strip())
        for field in ("status", "path", "model", "format", "sha256", "usage"):
            self.assertIn(field, obj, f"missing field: {field}")

    def test_status_ok(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(json.loads(r.stdout.strip())["status"], "ok")

    def test_path_is_absolute(self):
        # 即使 --output 是相對路徑，JSON.path 必須是絕對路徑
        rel = os.path.relpath(self.out())
        r = self.cli("--prompt", "cat", "--output", rel)
        obj = json.loads(r.stdout.strip())
        self.assertTrue(os.path.isabs(obj["path"]))

    def test_sha256_matches_written_file(self):
        out = self.out()
        r = self.cli("--prompt", "cat", "--output", out)
        obj = json.loads(r.stdout.strip())
        with open(out, "rb") as fh:
            expected = hashlib.sha256(fh.read()).hexdigest()
        self.assertEqual(obj["sha256"], expected)

    def test_usage_present_when_provider_returns_it(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        obj = json.loads(r.stdout.strip())
        self.assertIsNotNone(obj["usage"])

    def test_stderr_empty_on_success(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(r.stderr, "")


# ===========================================================================
# 2. usage = null
# ===========================================================================

class TestGenerateUsageNull(_SC):
    _include_usage = False

    def test_usage_null_when_provider_omits_it(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(r.returncode, 0, r.stderr)
        obj = json.loads(r.stdout.strip())
        self.assertIsNone(obj["usage"])


# ===========================================================================
# 3. 預設值驗證
# ===========================================================================

class TestGenerateDefaults(_SC):

    def test_default_model_in_request(self):
        self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(self.srv.requests[0]["body"]["model"], "gpt-image-2.6-sunburst")

    def test_default_format_in_request(self):
        self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(self.srv.requests[0]["body"]["output_format"], "png")

    def test_default_size_in_request(self):
        self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(self.srv.requests[0]["body"]["size"], "1024x1024")

    def test_default_quality_in_request(self):
        self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(self.srv.requests[0]["body"]["quality"], "auto")

    def test_default_model_in_json(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(json.loads(r.stdout.strip())["model"], "gpt-image-2.6-sunburst")

    def test_default_format_in_json(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(json.loads(r.stdout.strip())["format"], "png")

    def test_n_is_1_in_request(self):
        self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(self.srv.requests[0]["body"]["n"], 1)

    def test_request_hits_generate_endpoint(self):
        self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(self.srv.requests[0]["path"], "/v1/images/generations")


# ===========================================================================
# 4. Model 選擇
# ===========================================================================

class TestGenerateModel(_SC):

    def test_explicit_model_in_request(self):
        self.cli("--prompt", "cat", "--output", self.out(), "--model", "gpt-image-1-mini")
        self.assertEqual(self.srv.requests[0]["body"]["model"], "gpt-image-1-mini")

    def test_explicit_model_in_json(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), "--model", "gpt-image-1-mini")
        self.assertEqual(json.loads(r.stdout.strip())["model"], "gpt-image-1-mini")

    def test_all_allowed_models_accepted(self):
        models = [
            "gpt-image-1-mini", "gpt-image-1.5", "gpt-image-2",
            "gpt-image-2-2026-04-21", "gpt-image-2.5-sunburst",
            "gpt-image-2.5-sunburst-2026-09-08", "gpt-image-2.5-flare",
            "gpt-image-2.5-flare-2026-09-08", "gpt-image-2.6-sunburst",
            "gpt-image-2.6-flare", "chatgpt-image-latest",
        ]
        for i, model in enumerate(models):
            out = os.path.join(self.tmpdir, f"m{i}.png")
            r = self.cli("--prompt", "test", "--output", out, "--model", model)
            self.assertEqual(r.returncode, 0, f"Model {model!r} rejected: {r.stderr}")


# ===========================================================================
# 5. 輸出格式
# ===========================================================================

class TestGenerateFormats(unittest.TestCase):
    """每種格式用各自的 fake server（回傳對應 bytes）。"""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _run_format(self, fmt: str):
        srv = _FakeServer(response=_success_resp(fmt)).start()
        try:
            ext = FORMAT_EXT[fmt]
            out = os.path.join(self.tmpdir, f"img{ext}")
            r = _run("--prompt", "test", "--output", out, "--format", fmt,
                     base_url=srv.base_url)
            return r, srv, out
        finally:
            srv.stop()

    def test_png_success(self):
        r, _, out = self._run_format("png")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(), _PNG)

    def test_jpeg_success(self):
        r, _, out = self._run_format("jpeg")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(), _JPEG)

    def test_webp_success(self):
        r, _, out = self._run_format("webp")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(), _WEBP)

    def test_gif_success(self):
        r, _, out = self._run_format("gif")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(), _GIF)

    def test_svg_success(self):
        r, _, out = self._run_format("svg")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(), _SVG)

    def test_format_in_json(self):
        for fmt in ("png", "jpeg", "webp", "gif", "svg"):
            r, _, _ = self._run_format(fmt)
            obj = json.loads(r.stdout.strip())
            self.assertEqual(obj["format"], fmt, f"format field mismatch for {fmt!r}")

    def test_format_in_request_body(self):
        for fmt in ("png", "jpeg", "webp", "gif", "svg"):
            srv = _FakeServer(response=_success_resp(fmt)).start()
            try:
                ext = FORMAT_EXT[fmt]
                out = os.path.join(self.tmpdir, f"req{fmt}{ext}")
                _run("--prompt", "test", "--output", out, "--format", fmt,
                     base_url=srv.base_url)
                self.assertEqual(
                    srv.requests[0]["body"]["output_format"], fmt,
                    f"output_format not sent for {fmt!r}",
                )
            finally:
                srv.stop()

    def test_jpeg_ext_jpg_accepted(self):
        """jpeg format は .jpg 副檔名を受け付ける"""
        srv = _FakeServer(response=_success_resp("jpeg")).start()
        try:
            out = os.path.join(self.tmpdir, "img.jpg")
            r = _run("--prompt", "test", "--output", out, "--format", "jpeg",
                     base_url=srv.base_url)
            self.assertEqual(r.returncode, 0, r.stderr)
        finally:
            srv.stop()

    def test_jpeg_ext_jpeg_accepted(self):
        """jpeg format は .jpeg 副檔名も受け付ける"""
        srv = _FakeServer(response=_success_resp("jpeg")).start()
        try:
            out = os.path.join(self.tmpdir, "img.jpeg")
            r = _run("--prompt", "test", "--output", out, "--format", "jpeg",
                     base_url=srv.base_url)
            self.assertEqual(r.returncode, 0, r.stderr)
        finally:
            srv.stop()


# ===========================================================================
# 6. 選項：size、quality、transparent
# ===========================================================================

class TestGenerateOptions(_SC):

    def test_explicit_size_in_request(self):
        self.cli("--prompt", "cat", "--output", self.out(), "--size", "512x512")
        self.assertEqual(self.srv.requests[0]["body"]["size"], "512x512")

    def test_auto_size_in_request(self):
        self.cli("--prompt", "cat", "--output", self.out(), "--size", "auto")
        self.assertEqual(self.srv.requests[0]["body"]["size"], "auto")

    def test_explicit_quality_in_request(self):
        self.cli("--prompt", "cat", "--output", self.out(), "--quality", "high")
        self.assertEqual(self.srv.requests[0]["body"]["quality"], "high")

    def test_transparent_png_sets_background(self):
        self.cli("--prompt", "cat", "--output", self.out("img.png"),
                 "--transparent")
        self.assertEqual(self.srv.requests[0]["body"]["background"], "transparent")

    def test_no_transparent_no_background_key(self):
        self.cli("--prompt", "cat", "--output", self.out())
        self.assertNotIn("background", self.srv.requests[0]["body"])

    def test_transparent_webp_ok(self):
        srv = _FakeServer(response=_success_resp("webp")).start()
        td = tempfile.mkdtemp()
        try:
            out = os.path.join(td, "img.webp")
            r = _run("--prompt", "cat", "--output", out, "--format", "webp",
                     "--transparent", base_url=srv.base_url)
            self.assertEqual(r.returncode, 0, r.stderr)
        finally:
            srv.stop()
            shutil.rmtree(td, ignore_errors=True)

    def test_transparent_svg_ok(self):
        srv = _FakeServer(response=_success_resp("svg")).start()
        td = tempfile.mkdtemp()
        try:
            out = os.path.join(td, "img.svg")
            r = _run("--prompt", "cat", "--output", out, "--format", "svg",
                     "--transparent", base_url=srv.base_url)
            self.assertEqual(r.returncode, 0, r.stderr)
        finally:
            srv.stop()
            shutil.rmtree(td, ignore_errors=True)


# ===========================================================================
# 7. 驗證失敗（Provider 未被呼叫）
# ===========================================================================

class TestValidation(_SC):
    """驗證失敗：exit non-zero、server.requests == []、stderr 有訊息。"""

    def _assert_local_fail(self, *args, **kw):
        r = self.cli(*args, **kw)
        self.assertNotEqual(r.returncode, 0, "should fail")
        self.assertEqual(self.srv.requests, [], "Provider must not be called")
        self.assertTrue(r.stderr.strip(), "stderr must have a message")
        return r

    # --- Model ---
    def test_unknown_model_fails(self):
        self._assert_local_fail("--prompt", "cat", "--output", self.out(),
                                 "--model", "dall-e-3")

    def test_retired_model_dall_e_2_fails(self):
        self._assert_local_fail("--prompt", "cat", "--output", self.out(),
                                 "--model", "dall-e-2")

    def test_retired_model_gpt_image_1_fails(self):
        self._assert_local_fail("--prompt", "cat", "--output", self.out(),
                                 "--model", "gpt-image-1")

    # --- Format ---
    def test_unknown_format_fails(self):
        # 副檔名也要改成 .bmp 才不會被 extension 驗證搶先
        self._assert_local_fail("--prompt", "cat",
                                 "--output", self.out("img.bmp"),
                                 "--format", "bmp")

    # --- Extension mismatch ---
    def test_extension_mismatch_fails(self):
        self._assert_local_fail("--prompt", "cat",
                                 "--output", self.out("img.png"),
                                 "--format", "jpeg")

    def test_extension_mismatch_no_provider_call(self):
        self._assert_local_fail("--prompt", "cat",
                                 "--output", self.out("img.gif"),
                                 "--format", "png")

    # --- Quality ---
    def test_quality_standard_fails(self):
        self._assert_local_fail("--prompt", "cat", "--output", self.out(),
                                 "--quality", "standard")

    def test_quality_hd_fails(self):
        self._assert_local_fail("--prompt", "cat", "--output", self.out(),
                                 "--quality", "hd")

    def test_quality_unknown_fails(self):
        self._assert_local_fail("--prompt", "cat", "--output", self.out(),
                                 "--quality", "ultra")

    # --- Size ---
    def test_invalid_size_fails(self):
        self._assert_local_fail("--prompt", "cat", "--output", self.out(),
                                 "--size", "bigxbig")

    def test_zero_size_fails(self):
        self._assert_local_fail("--prompt", "cat", "--output", self.out(),
                                 "--size", "0x1024")

    # --- Transparent incompatibility ---
    def test_transparent_jpeg_fails(self):
        self._assert_local_fail("--prompt", "cat",
                                 "--output", self.out("img.jpg"),
                                 "--format", "jpeg", "--transparent")

    def test_transparent_gif_fails(self):
        self._assert_local_fail("--prompt", "cat",
                                 "--output", self.out("img.gif"),
                                 "--format", "gif", "--transparent")

    # --- Prompt source ---
    def test_missing_prompt_file_fails(self):
        self._assert_local_fail("--prompt-file", "/nonexistent/prompt.txt",
                                 "--output", self.out())

    # --- File conflict ---
    def test_existing_output_fails_without_force(self):
        out = self.out()
        # 先建一個已存在的檔案
        with open(out, "w") as fh:
            fh.write("old")
        self._assert_local_fail("--prompt", "cat", "--output", out)

    def test_existing_output_not_modified_without_force(self):
        out = self.out()
        with open(out, "w") as fh:
            fh.write("original")
        self.cli("--prompt", "cat", "--output", out)  # fails but doesn't assert
        with open(out) as fh:
            self.assertEqual(fh.read(), "original")


# ===========================================================================
# 8. Prompt source
# ===========================================================================

class TestPromptSources(_SC):

    def test_prompt_text_works(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_prompt_text_sent_to_provider(self):
        self.cli("--prompt", "my cat", "--output", self.out())
        self.assertEqual(self.srv.requests[0]["body"]["prompt"], "my cat")

    def test_prompt_file_works(self):
        pf = os.path.join(self.tmpdir, "p.txt")
        with open(pf, "w") as fh:
            fh.write("cat from file")
        r = self.cli("--prompt-file", pf, "--output", self.out())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_prompt_file_text_sent_to_provider(self):
        pf = os.path.join(self.tmpdir, "p.txt")
        with open(pf, "w") as fh:
            fh.write("cat from file")
        self.cli("--prompt-file", pf, "--output", self.out())
        self.assertEqual(self.srv.requests[0]["body"]["prompt"], "cat from file")

    def test_both_prompt_sources_fails(self):
        pf = os.path.join(self.tmpdir, "p.txt")
        with open(pf, "w") as fh:
            fh.write("cat")
        r = self.cli("--prompt", "cat", "--prompt-file", pf, "--output", self.out())
        self.assertNotEqual(r.returncode, 0)

    def test_no_prompt_source_fails(self):
        r = self.cli("--output", self.out())
        self.assertNotEqual(r.returncode, 0)


# ===========================================================================
# 9. API key
# ===========================================================================

class TestApiKey(_SC):

    def test_missing_key_fails_immediately(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), api_key=None)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.srv.requests, [], "must not send request without key")

    def test_empty_key_fails(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), api_key="")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.srv.requests, [])

    def test_key_not_in_stdout(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        self.assertNotIn(FAKE_API_KEY, r.stdout)

    def test_key_not_in_stderr(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        self.assertNotIn(FAKE_API_KEY, r.stderr)

    def test_key_not_in_output_file(self):
        out = self.out()
        self.cli("--prompt", "cat", "--output", out)
        with open(out, "rb") as fh:
            self.assertNotIn(FAKE_API_KEY.encode(), fh.read())


# ===========================================================================
# 10. --force 覆寫
# ===========================================================================

class TestForce(_SC):

    def test_force_overwrites_existing(self):
        out = self.out()
        with open(out, "wb") as fh:
            fh.write(b"old content")
        r = self.cli("--prompt", "cat", "--output", out, "--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(), _PNG)

    def test_force_success_json(self):
        out = self.out()
        with open(out, "wb") as fh:
            fh.write(b"old")
        r = self.cli("--prompt", "cat", "--output", out, "--force")
        obj = json.loads(r.stdout.strip())
        self.assertEqual(obj["status"], "ok")

    def test_no_force_non_existent_works(self):
        """--force 未設定但檔案不存在 → 應正常成功"""
        out = self.out()
        r = self.cli("--prompt", "cat", "--output", out)
        self.assertEqual(r.returncode, 0, r.stderr)


# ===========================================================================
# 11. Provider 錯誤
# ===========================================================================

class TestProviderError(_SC):
    _srv_status = 400
    _srv_response = json.dumps({"error": {"message": "access denied", "type": "err"}})

    def test_provider_error_exit_nonzero(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        self.assertNotEqual(r.returncode, 0)

    def test_provider_error_one_stderr_line(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        lines = [l for l in r.stderr.splitlines() if l.strip()]
        self.assertEqual(len(lines), 1)

    def test_provider_error_no_success_json_on_stdout(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        # stdout は空か、少なくとも success JSON object を含まない
        self.assertNotIn('"status": "ok"', r.stdout)
        self.assertNotIn('"status":"ok"', r.stdout)

    def test_provider_error_no_output_file(self):
        out = self.out()
        self.assertFalse(os.path.exists(out), "file should not exist before call")
        self.cli("--prompt", "cat", "--output", out)
        self.assertFalse(os.path.exists(out), "partial file must not be left on failure")


class TestProviderError500(_SC):
    _srv_status = 500
    _srv_response = json.dumps({"error": {"message": "internal error"}})

    def test_500_exit_nonzero(self):
        r = self.cli("--prompt", "cat", "--output", self.out())
        self.assertNotEqual(r.returncode, 0)

    def test_500_no_output_file(self):
        out = self.out()
        self.cli("--prompt", "cat", "--output", out)
        self.assertFalse(os.path.exists(out))


# ===========================================================================
# 12. --help
# ===========================================================================

class TestHelp(unittest.TestCase):

    @classmethod
    def _help(cls) -> str:
        r = subprocess.run(
            [sys.executable, IMAGEGEN, "--help"],
            capture_output=True, text=True,
            env={**os.environ, "OPENAI_API_KEY": FAKE_API_KEY},
        )
        return r.stdout + r.stderr

    def test_help_exits_0(self):
        r = subprocess.run(
            [sys.executable, IMAGEGEN, "--help"],
            capture_output=True, text=True,
            env={**os.environ, "OPENAI_API_KEY": FAKE_API_KEY},
        )
        self.assertEqual(r.returncode, 0)

    def test_help_lists_flags(self):
        txt = self._help()
        for flag in ("--output", "--prompt", "--prompt-file", "--model",
                     "--format", "--size", "--quality", "--transparent", "--force"):
            self.assertIn(flag, txt, f"flag {flag!r} missing from help")

    def test_help_lists_formats(self):
        txt = self._help()
        for fmt in ("png", "jpeg", "webp", "gif", "svg"):
            self.assertIn(fmt, txt, f"format {fmt!r} missing from help")

    def test_help_lists_some_models(self):
        txt = self._help()
        for model in ("gpt-image-2.6-sunburst", "chatgpt-image-latest"):
            self.assertIn(model, txt, f"model {model!r} missing from help")


# ===========================================================================
# 13. Python 版本門檻
# ===========================================================================

class TestPythonVersion(unittest.TestCase):

    @unittest.skipUnless(os.path.isfile(PYTHON_311), "Python 3.11 not available")
    def test_python_311_fails_with_clear_error(self):
        env = os.environ.copy()
        env.pop("OPENAI_API_KEY", None)
        r = subprocess.run(
            [PYTHON_311, IMAGEGEN, "--help"],
            capture_output=True, text=True, env=env,
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertTrue(
            "3.12" in r.stderr or "Python" in r.stderr,
            f"expected version message, got: {r.stderr!r}",
        )


if __name__ == "__main__":
    unittest.main()
