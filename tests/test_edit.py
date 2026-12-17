"""
test_edit.py — Ticket 02 驗收測試

全部走 CLI process boundary（python3 imagegen.py ...）。
需要 Provider 呼叫的測試把 HTTP 指向 127.0.0.1 上的 _MultipartFakeServer。
不 import imagegen_lib 任何模組。
"""
import base64
import email.parser
import hashlib
import json
import os
import re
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

# 各格式最小假位元組
_PNG  = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 20
_WEBP = b"RIFF\x20\x00\x00\x00WEBP" + b"\x00" * 20
_GIF  = b"GIF89a" + b"\x00" * 20
_SVG  = b'<svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>'

FORMAT_BYTES: dict[str, bytes] = {
    "png": _PNG, "jpeg": _JPEG, "webp": _WEBP, "gif": _GIF, "svg": _SVG,
}
FORMAT_EXT: dict[str, str] = {
    "png": ".png", "jpeg": ".jpg", "webp": ".webp", "gif": ".gif", "svg": ".svg",
}


def _success_resp(fmt: str = "png", include_usage: bool = True) -> str:
    b64 = base64.b64encode(FORMAT_BYTES[fmt]).decode()
    body: dict = {"data": [{"b64_json": b64}]}
    if include_usage:
        body["usage"] = {"input_tokens": 10, "output_tokens": 20}
    return json.dumps(body)


# ---------------------------------------------------------------------------
# Multipart 解析 helper（供 fake server 使用）
# ---------------------------------------------------------------------------

def _parse_multipart(content_type: str, body: bytes) -> tuple[dict[str, str], list[bytes]]:
    """Parse multipart/form-data body。
    回傳 (fields_dict, image_bytes_list)。
    image_bytes_list 對應每一個 image[] 欄位的位元組內容。
    """
    raw = b"Content-Type: " + content_type.encode() + b"\r\n\r\n" + body
    msg = email.parser.BytesParser().parsebytes(raw)
    fields: dict[str, str] = {}
    images: list[bytes] = []
    for part in msg.walk():
        if part.get_content_maintype() == "multipart":
            continue
        cd = part.get("Content-Disposition", "")
        m = re.search(r'name="([^"]+)"', cd)
        if not m:
            continue
        name = m.group(1)
        payload: bytes = part.get_payload(decode=True) or b""
        if name == "image[]":
            images.append(payload)
        else:
            fields[name] = payload.decode("utf-8", errors="replace")
    return fields, images


# ---------------------------------------------------------------------------
# Fake HTTP server（只綁 127.0.0.1）— 支援 multipart
# ---------------------------------------------------------------------------

class _MultipartFakeServer:
    """Fake OpenAI /v1/images/edits endpoint，只綁 loopback。
    記錄 multipart 解析後的 fields 與 images。
    """

    def __init__(self, response: str | None = None, status: int = 200) -> None:
        self.requests: list[dict] = []
        self._response = response or _success_resp()
        self._status = status
        self._srv: HTTPServer | None = None
        self.port: int = 0

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def start(self) -> "_MultipartFakeServer":
        fake = self

        class _H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                raw_body = self.rfile.read(n)
                ct = self.headers.get("Content-Type", "")
                fields, images = _parse_multipart(ct, raw_body)
                fake.requests.append({
                    "path": self.path,
                    "headers": dict(self.headers),
                    "fields": fields,
                    "images": images,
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
) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.pop("OPENAI_API_KEY", None)
    env.pop("OPENAI_BASE_URL", None)
    if api_key is not None:
        env["OPENAI_API_KEY"] = api_key
    if base_url is not None:
        env["OPENAI_BASE_URL"] = base_url
    return subprocess.run(
        [sys.executable, IMAGEGEN, *args],
        capture_output=True, text=True, env=env,
    )


def _make_ref(tmpdir: str, name: str = "ref.png", content: bytes = _PNG) -> str:
    """在 tmpdir 建立一個 reference image 檔案，回傳絕對路徑。"""
    path = os.path.join(tmpdir, name)
    with open(path, "wb") as fh:
        fh.write(content)
    return path


# ---------------------------------------------------------------------------
# Base class
# ---------------------------------------------------------------------------

class _ME(unittest.TestCase):
    """MultipartEditCase base — setUp 建立 tmpdir 與 multipart fake server。"""

    _fmt: str = "png"
    _include_usage: bool = True
    _srv_status: int = 200
    _srv_response: str | None = None

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        resp = self._srv_response or _success_resp(self._fmt, self._include_usage)
        self.srv = _MultipartFakeServer(response=resp, status=self._srv_status).start()

    def tearDown(self):
        self.srv.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def out(self, name: str | None = None) -> str:
        if name is None:
            name = f"img{FORMAT_EXT[self._fmt]}"
        return os.path.join(self.tmpdir, name)

    def ref(self, name: str = "ref.png", content: bytes = _PNG) -> str:
        return _make_ref(self.tmpdir, name, content)

    def cli(self, *args, api_key: str | None = FAKE_API_KEY) -> subprocess.CompletedProcess:
        return _run(*args, api_key=api_key, base_url=self.srv.base_url)


# ===========================================================================
# 1. 路由：有 --ref → Edit；沒有 --ref → Generate（舊路徑不變）
# ===========================================================================

class TestEditRouting(_ME):
    """Generate endpoint vs Edit endpoint routing。"""

    def test_no_ref_hits_generate_endpoint(self):
        """無 --ref → /v1/images/generations（由 test_generate.py 覆蓋，這裡再確認一次）"""
        # 此 server 也能接 JSON（multipart 解析對 JSON body 安全回傳空）
        self.cli("--prompt", "cat", "--output", self.out())
        self.assertEqual(self.srv.requests[0]["path"], "/v1/images/generations")

    def test_one_ref_hits_edit_endpoint(self):
        r = self.cli("--prompt", "cat", "--output", self.out(),
                     "--ref", self.ref())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.srv.requests[0]["path"], "/v1/images/edits")

    def test_two_refs_hit_edit_endpoint(self):
        r = self.cli("--prompt", "cat", "--output", self.out(),
                     "--ref", self.ref("r1.png"),
                     "--ref", self.ref("r2.png"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.srv.requests[0]["path"], "/v1/images/edits")


# ===========================================================================
# 2. Edit 成功路徑
# ===========================================================================

class TestEditSuccess(_ME):

    def test_exit_code_0(self):
        r = self.cli("--prompt", "cat", "--output", self.out(),
                     "--ref", self.ref())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_output_file_written(self):
        out = self.out()
        self.cli("--prompt", "cat", "--output", out, "--ref", self.ref())
        self.assertTrue(os.path.isfile(out))

    def test_output_bytes_match_provider_response(self):
        out = self.out()
        self.cli("--prompt", "cat", "--output", out, "--ref", self.ref())
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(), _PNG)

    def test_stdout_is_one_json_line(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        lines = [l for l in r.stdout.splitlines() if l.strip()]
        self.assertEqual(len(lines), 1)
        json.loads(lines[0])  # must be valid JSON

    def test_stdout_has_all_required_fields(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        obj = json.loads(r.stdout.strip())
        for field in ("status", "path", "model", "format", "sha256", "usage"):
            self.assertIn(field, obj, f"missing field: {field}")

    def test_status_ok(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        self.assertEqual(json.loads(r.stdout.strip())["status"], "ok")

    def test_path_is_absolute(self):
        rel = os.path.relpath(self.out())
        r = self.cli("--prompt", "cat", "--output", rel, "--ref", self.ref())
        obj = json.loads(r.stdout.strip())
        self.assertTrue(os.path.isabs(obj["path"]))

    def test_sha256_matches_written_file(self):
        out = self.out()
        r = self.cli("--prompt", "cat", "--output", out, "--ref", self.ref())
        obj = json.loads(r.stdout.strip())
        with open(out, "rb") as fh:
            expected = hashlib.sha256(fh.read()).hexdigest()
        self.assertEqual(obj["sha256"], expected)

    def test_usage_present_when_provider_returns_it(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        obj = json.loads(r.stdout.strip())
        self.assertIsNotNone(obj["usage"])

    def test_stderr_empty_on_success(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        self.assertEqual(r.stderr, "")


# ===========================================================================
# 3. Edit usage = null
# ===========================================================================

class TestEditUsageNull(_ME):
    _include_usage = False

    def test_usage_null_when_provider_omits_it(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        self.assertEqual(r.returncode, 0, r.stderr)
        obj = json.loads(r.stdout.strip())
        self.assertIsNone(obj["usage"])


# ===========================================================================
# 4. Edit request 內容：model、output_format、images
# ===========================================================================

class TestEditRequest(_ME):

    def test_request_carries_default_model(self):
        self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        self.assertEqual(self.srv.requests[0]["fields"]["model"], "gpt-image-2.6-sunburst")

    def test_request_carries_explicit_model(self):
        self.cli("--prompt", "cat", "--output", self.out(),
                 "--ref", self.ref(), "--model", "gpt-image-1-mini")
        self.assertEqual(self.srv.requests[0]["fields"]["model"], "gpt-image-1-mini")

    def test_request_carries_default_output_format(self):
        self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        self.assertEqual(self.srv.requests[0]["fields"]["output_format"], "png")

    def test_request_carries_explicit_output_format(self):
        srv = _MultipartFakeServer(response=_success_resp("webp")).start()
        td = tempfile.mkdtemp()
        try:
            ref = _make_ref(td)
            out = os.path.join(td, "img.webp")
            _run("--prompt", "cat", "--output", out, "--format", "webp",
                 "--ref", ref, base_url=srv.base_url)
            self.assertEqual(srv.requests[0]["fields"]["output_format"], "webp")
        finally:
            srv.stop()
            shutil.rmtree(td, ignore_errors=True)

    def test_request_carries_one_reference_image(self):
        self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        self.assertEqual(len(self.srv.requests[0]["images"]), 1)

    def test_request_carries_three_reference_images(self):
        self.cli("--prompt", "cat", "--output", self.out(),
                 "--ref", self.ref("r1.png"),
                 "--ref", self.ref("r2.png"),
                 "--ref", self.ref("r3.png"))
        self.assertEqual(len(self.srv.requests[0]["images"]), 3)

    def test_reference_image_bytes_match_file(self):
        content = b"\x89PNG\r\n\x1a\n" + b"\xAB" * 20
        ref = _make_ref(self.tmpdir, "custom.png", content)
        self.cli("--prompt", "cat", "--output", self.out(), "--ref", ref)
        self.assertEqual(self.srv.requests[0]["images"][0], content)

    def test_request_carries_n_1(self):
        self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        self.assertEqual(self.srv.requests[0]["fields"]["n"], "1")

    def test_request_hits_edits_endpoint(self):
        self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        self.assertEqual(self.srv.requests[0]["path"], "/v1/images/edits")


# ===========================================================================
# 5. Edit 接受所有 Model
# ===========================================================================

class TestEditModels(_ME):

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
            r = self.cli("--prompt", "test", "--output", out,
                         "--ref", self.ref(f"ref{i}.png"), "--model", model)
            self.assertEqual(r.returncode, 0, f"Model {model!r} rejected: {r.stderr}")


# ===========================================================================
# 6. Edit 接受所有輸出格式
# ===========================================================================

class TestEditFormats(unittest.TestCase):

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _run_format(self, fmt: str):
        srv = _MultipartFakeServer(response=_success_resp(fmt)).start()
        try:
            ext = FORMAT_EXT[fmt]
            ref = _make_ref(self.tmpdir, f"ref_{fmt}.png")
            out = os.path.join(self.tmpdir, f"img{ext}")
            r = _run("--prompt", "test", "--output", out, "--format", fmt,
                     "--ref", ref, base_url=srv.base_url)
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

    def test_format_in_request_fields(self):
        for fmt in ("png", "jpeg", "webp", "gif", "svg"):
            srv = _MultipartFakeServer(response=_success_resp(fmt)).start()
            td = tempfile.mkdtemp()
            try:
                ref = _make_ref(td, f"ref.png")
                ext = FORMAT_EXT[fmt]
                out = os.path.join(td, f"req{fmt}{ext}")
                _run("--prompt", "test", "--output", out, "--format", fmt,
                     "--ref", ref, base_url=srv.base_url)
                self.assertEqual(
                    srv.requests[0]["fields"]["output_format"], fmt,
                    f"output_format not sent for {fmt!r}",
                )
            finally:
                srv.stop()
                shutil.rmtree(td, ignore_errors=True)


# ===========================================================================
# 7. Reference image 數量
# ===========================================================================

class TestEditRefCount(_ME):

    def test_one_ref_accepted(self):
        r = self.cli("--prompt", "cat", "--output", self.out(),
                     "--ref", self.ref())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_two_refs_accepted(self):
        r = self.cli("--prompt", "cat", "--output", self.out(),
                     "--ref", self.ref("r1.png"),
                     "--ref", self.ref("r2.png"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_16_refs_accepted(self):
        refs = [self.ref(f"ref{i:02d}.png") for i in range(16)]
        args = ["--prompt", "cat", "--output", self.out()]
        for r in refs:
            args += ["--ref", r]
        result = self.cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.srv.requests[0]["images"]), 16)

    def test_17_refs_fail_before_provider(self):
        refs = [self.ref(f"ref{i:02d}.png") for i in range(17)]
        args = ["--prompt", "cat", "--output", self.out()]
        for r in refs:
            args += ["--ref", r]
        result = self.cli(*args)
        self.assertNotEqual(result.returncode, 0, "should fail with 17 refs")
        self.assertEqual(self.srv.requests, [], "Provider must not be called")
        self.assertTrue(result.stderr.strip(), "stderr must have a message")

    def test_missing_ref_file_fails_before_provider(self):
        result = self.cli("--prompt", "cat", "--output", self.out(),
                          "--ref", "/nonexistent/ref.png")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.srv.requests, [], "Provider must not be called")
        self.assertTrue(result.stderr.strip())

    def test_one_missing_ref_among_valid_refs_fails_before_provider(self):
        result = self.cli("--prompt", "cat", "--output", self.out(),
                          "--ref", self.ref("good.png"),
                          "--ref", "/nonexistent/bad.png")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.srv.requests, [], "Provider must not be called")


# ===========================================================================
# 8. Edit 時的本地驗證（Provider 未被呼叫）
# ===========================================================================

class TestEditValidation(_ME):
    """驗證失敗：exit non-zero、server.requests == []、stderr 有訊息。"""

    def _assert_local_fail(self, *args):
        r = self.cli(*args)
        self.assertNotEqual(r.returncode, 0, "should fail")
        self.assertEqual(self.srv.requests, [], "Provider must not be called")
        self.assertTrue(r.stderr.strip(), "stderr must have a message")
        return r

    # --- Model ---
    def test_unknown_model_fails_with_ref(self):
        self._assert_local_fail("--prompt", "cat", "--output", self.out(),
                                "--ref", self.ref(), "--model", "dall-e-3")

    def test_retired_model_fails_with_ref(self):
        self._assert_local_fail("--prompt", "cat", "--output", self.out(),
                                "--ref", self.ref(), "--model", "gpt-image-1")

    # --- Format ---
    def test_unknown_format_fails_with_ref(self):
        self._assert_local_fail("--prompt", "cat",
                                "--output", self.out("img.bmp"),
                                "--ref", self.ref(), "--format", "bmp")

    # --- Extension mismatch ---
    def test_extension_mismatch_fails_with_ref(self):
        self._assert_local_fail("--prompt", "cat",
                                "--output", self.out("img.png"),
                                "--ref", self.ref(), "--format", "jpeg")

    # --- Transparent incompatibility ---
    def test_transparent_jpeg_fails_with_ref(self):
        self._assert_local_fail("--prompt", "cat",
                                "--output", self.out("img.jpg"),
                                "--ref", self.ref(),
                                "--format", "jpeg", "--transparent")

    def test_transparent_gif_fails_with_ref(self):
        self._assert_local_fail("--prompt", "cat",
                                "--output", self.out("img.gif"),
                                "--ref", self.ref(),
                                "--format", "gif", "--transparent")

    # --- File conflict ---
    def test_existing_output_fails_without_force(self):
        out = self.out()
        with open(out, "w") as fh:
            fh.write("old")
        self._assert_local_fail("--prompt", "cat", "--output", out,
                                "--ref", self.ref())


# ===========================================================================
# 9. Transparent background in Edit
# ===========================================================================

class TestEditTransparent(_ME):

    def test_transparent_png_sets_background_field(self):
        self.cli("--prompt", "cat", "--output", self.out("img.png"),
                 "--ref", self.ref(), "--transparent")
        self.assertEqual(self.srv.requests[0]["fields"]["background"], "transparent")

    def test_no_transparent_no_background_field(self):
        self.cli("--prompt", "cat", "--output", self.out(),
                 "--ref", self.ref())
        self.assertNotIn("background", self.srv.requests[0]["fields"])

    def test_transparent_webp_ok(self):
        srv = _MultipartFakeServer(response=_success_resp("webp")).start()
        td = tempfile.mkdtemp()
        try:
            ref = _make_ref(td)
            out = os.path.join(td, "img.webp")
            r = _run("--prompt", "cat", "--output", out, "--format", "webp",
                     "--transparent", "--ref", ref, base_url=srv.base_url)
            self.assertEqual(r.returncode, 0, r.stderr)
        finally:
            srv.stop()
            shutil.rmtree(td, ignore_errors=True)

    def test_transparent_svg_ok(self):
        srv = _MultipartFakeServer(response=_success_resp("svg")).start()
        td = tempfile.mkdtemp()
        try:
            ref = _make_ref(td)
            out = os.path.join(td, "img.svg")
            r = _run("--prompt", "cat", "--output", out, "--format", "svg",
                     "--transparent", "--ref", ref, base_url=srv.base_url)
            self.assertEqual(r.returncode, 0, r.stderr)
        finally:
            srv.stop()
            shutil.rmtree(td, ignore_errors=True)


# ===========================================================================
# 10. --force 覆寫 in Edit
# ===========================================================================

class TestEditForce(_ME):

    def test_force_overwrites_existing(self):
        out = self.out()
        with open(out, "wb") as fh:
            fh.write(b"old content")
        r = self.cli("--prompt", "cat", "--output", out,
                     "--ref", self.ref(), "--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(), _PNG)

    def test_force_success_json(self):
        out = self.out()
        with open(out, "wb") as fh:
            fh.write(b"old")
        r = self.cli("--prompt", "cat", "--output", out,
                     "--ref", self.ref(), "--force")
        obj = json.loads(r.stdout.strip())
        self.assertEqual(obj["status"], "ok")

    def test_no_force_non_existent_works(self):
        """--force 未設定但檔案不存在 → 應正常成功"""
        out = self.out()
        r = self.cli("--prompt", "cat", "--output", out, "--ref", self.ref())
        self.assertEqual(r.returncode, 0, r.stderr)


# ===========================================================================
# 11. Provider 錯誤 in Edit
# ===========================================================================

class TestEditProviderError(_ME):
    _srv_status = 400
    _srv_response = json.dumps({"error": {"message": "access denied", "type": "err"}})

    def test_provider_error_exit_nonzero(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        self.assertNotEqual(r.returncode, 0)

    def test_provider_error_one_stderr_line(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        lines = [l for l in r.stderr.splitlines() if l.strip()]
        self.assertEqual(len(lines), 1)

    def test_provider_error_no_success_json(self):
        r = self.cli("--prompt", "cat", "--output", self.out(), "--ref", self.ref())
        self.assertNotIn('"status": "ok"', r.stdout)
        self.assertNotIn('"status":"ok"', r.stdout)

    def test_provider_error_no_output_file(self):
        out = self.out()
        self.cli("--prompt", "cat", "--output", out, "--ref", self.ref())
        self.assertFalse(os.path.exists(out))


# ===========================================================================
# 12. --help 包含 --ref
# ===========================================================================

class TestHelpRef(unittest.TestCase):

    @classmethod
    def _help(cls) -> str:
        r = subprocess.run(
            [sys.executable, IMAGEGEN, "--help"],
            capture_output=True, text=True,
            env={**os.environ, "OPENAI_API_KEY": FAKE_API_KEY},
        )
        return r.stdout + r.stderr

    def test_help_lists_ref_flag(self):
        txt = self._help()
        self.assertIn("--ref", txt, "--ref missing from help")


# ===========================================================================
# 13. Fake server 只綁 loopback
# ===========================================================================

class TestFakeServerLoopback(unittest.TestCase):

    def test_fake_server_binds_loopback_only(self):
        srv = _MultipartFakeServer().start()
        try:
            self.assertTrue(
                srv.base_url.startswith("http://127.0.0.1:"),
                f"expected loopback URL, got {srv.base_url!r}",
            )
        finally:
            srv.stop()


if __name__ == "__main__":
    unittest.main()
