"""openai_provider.py — OpenAI Provider 實作。

Generate: POST {base}/images/generations（JSON）
Edit:     POST {base}/images/edits（multipart/form-data）
回應 data[0].b64_json → 寫入輸出檔案。
HTTP timeout 300 秒（HTTP_TIMEOUT 常數）。
"""
import base64
import binascii
import json
import os
import urllib.error
import urllib.request

from .provider import EditRequest, GenerateRequest, Provider, ProviderResult

DEFAULT_BASE_URL = "https://api.openai.com/v1"

# spec §「Use a 300 second HTTP timeout」
HTTP_TIMEOUT = 300


class OpenAIProvider(Provider):
    def __init__(self, api_key: str, base_url: str = DEFAULT_BASE_URL) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    def generate(self, request: GenerateRequest) -> ProviderResult:
        body: dict = {
            "model": request.model,
            "prompt": request.prompt,
            "n": 1,
            "size": request.size,
            "quality": request.quality,
            "output_format": request.format,
        }
        if request.transparent:
            body["background"] = "transparent"

        return self._send(
            "/images/generations",
            json.dumps(body).encode(),
            "application/json",
            request.model,
            request.format,
        )

    def edit(self, request: EditRequest) -> ProviderResult:
        fields: dict[str, str] = {
            "model": request.model,
            "prompt": request.prompt,
            "n": "1",
            "size": request.size,
            "quality": request.quality,
            "output_format": request.format,
        }
        if request.transparent:
            fields["background"] = "transparent"

        file_parts: list[tuple[str, bytes, str, str]] = []
        for ref_path in request.refs:
            try:
                with open(ref_path, "rb") as fh:
                    img_bytes = fh.read()
            except OSError as exc:
                raise ProviderError(f"無法讀取 Reference image：{ref_path!r}") from exc
            file_parts.append(
                ("image[]", img_bytes, _safe_filename(ref_path), _image_content_type(ref_path))
            )

        body, content_type = _build_multipart(fields, file_parts)
        return self._send(
            "/images/edits",
            body,
            content_type,
            request.model,
            request.format,
        )

    def _send(
        self,
        path: str,
        data: bytes,
        content_type: str,
        model: str,
        fmt: str,
    ) -> ProviderResult:
        url = self._base_url + path
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": content_type,
            },
            method="POST",
        )
        try:
            with _OPENER.open(req, timeout=HTTP_TIMEOUT) as resp:
                resp_body = resp.read()
        except urllib.error.HTTPError as exc:
            try:
                err_text = exc.read().decode(errors="replace")
            finally:
                exc.close()
            raise ProviderError(
                f"Provider HTTP 錯誤 {exc.code}: {_one_line(_extract_message(err_text))}"
            ) from exc
        except TimeoutError as exc:
            raise ProviderError("Provider 請求逾時。") from exc
        except urllib.error.URLError as exc:
            raise ProviderError(f"Provider 連線失敗：{_one_line(str(exc.reason))}") from exc

        return _parse_image_response(resp_body, model, fmt)


class _RefuseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ProviderError("Provider 重新導向已被拒絕。")


_OPENER = urllib.request.build_opener(_RefuseRedirect)


class ProviderError(Exception):
    """Provider 呼叫失敗；訊息已適合直接輸出到 stderr。"""


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _extract_message(body: str) -> str:
    """從 OpenAI error JSON 取出 error.message；失敗時回傳原文截斷版。"""
    try:
        obj = json.loads(body)
        message = obj.get("error", {}).get("message", body)
        return str(message)
    except (json.JSONDecodeError, AttributeError, TypeError):
        return body[:200]


def _parse_image_response(resp_body: bytes, model: str, fmt: str) -> ProviderResult:
    """從 Provider JSON 回應取出 b64_json 並解碼。"""
    try:
        resp_data = json.loads(resp_body)
        image_b64 = resp_data["data"][0]["b64_json"]
        if not isinstance(image_b64, str):
            raise TypeError("b64_json")
        image_bytes = base64.b64decode(image_b64, validate=True)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError, binascii.Error, ValueError) as exc:
        raise ProviderError("Provider 回應格式錯誤。") from exc

    used_model = resp_data.get("model")
    used_format = resp_data.get("output_format")
    if isinstance(used_format, str) and used_format and used_format != fmt:
        raise ProviderError(
            f"Provider 回傳的格式是 {used_format!r}，與要求的 {fmt!r} 不符。"
        )
    usage = resp_data.get("usage")
    if usage is not None and not isinstance(usage, dict):
        usage = None
    return ProviderResult(
        data=image_bytes,
        model=used_model if isinstance(used_model, str) and used_model else model,
        format=fmt,
        usage=usage,
    )


def _image_content_type(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(ext, "application/octet-stream")


def _safe_filename(path: str) -> str:
    name = os.path.basename(path).replace('"', "").replace("\r", "").replace("\n", "")
    return name or "reference"


def _build_multipart(
    fields: dict[str, str],
    files: list[tuple[str, bytes, str, str]],
) -> tuple[bytes, str]:
    """用標準庫組 multipart/form-data。回傳 (body_bytes, Content-Type)。"""
    boundary = "----FormBoundary" + os.urandom(8).hex()
    chunks: list[bytes] = []

    for name, value in fields.items():
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n'
                f"\r\n"
                f"{value}\r\n"
            ).encode()
        )

    for field_name, file_bytes, filename, content_type in files:
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{field_name}";'
                f' filename="{filename}"\r\n'
                f"Content-Type: {content_type}\r\n"
                f"\r\n"
            ).encode()
        )
        chunks.append(file_bytes)
        chunks.append(b"\r\n")

    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"
