"""cli.py — argparse 設定與 main()。

成功：stdout 一行 JSON，exit 0。
失敗：stderr 一行錯誤，exit non-zero，stdout 無 success JSON。
"""
import argparse
import hashlib
import json
import os
import sys

from .openai_provider import DEFAULT_BASE_URL, OpenAIProvider, ProviderError
from .provider import EditRequest, GenerateRequest
from .validation import (
    ALLOWED_FORMATS,
    ALLOWED_MODELS,
    ALLOWED_QUALITIES,
    DEFAULT_FORMAT,
    DEFAULT_MODEL,
    DEFAULT_QUALITY,
    DEFAULT_SIZE,
    MAX_REFS,
    validate_extension,
    validate_format,
    validate_model,
    validate_quality,
    validate_refs,
    validate_size,
    validate_transparent,
)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        sys.stderr.write(_one_line(message) + "\n")
        raise SystemExit(2)


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="imagegen",
        description=(
            "Generate or Edit an image using the OpenAI Image API.\n"
            "No --ref: Generate. One or more --ref: Edit.\n"
            "Outputs one file and prints one JSON line on stdout."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=_epilog(),
    )

    parser.add_argument("--output", required=True, metavar="PATH",
                        help="Output file path (extension must match --format)")

    # 恰好一個 prompt 來源
    pg = parser.add_mutually_exclusive_group(required=True)
    pg.add_argument("--prompt", metavar="TEXT",
                    help="Prompt text (inline)")
    pg.add_argument("--prompt-file", metavar="PATH",
                    help="File containing prompt text")

    parser.add_argument("--ref", metavar="PATH", action="append", dest="ref",
                        help=(
                            f"Reference image for Edit (repeatable, max {MAX_REFS}). "
                            "One or more --ref selects Edit; no --ref selects Generate."
                        ))
    parser.add_argument("--model", default=DEFAULT_MODEL, metavar="MODEL",
                        help=f"Model to use (default: {DEFAULT_MODEL})")
    parser.add_argument("--format", default=DEFAULT_FORMAT, metavar="FORMAT",
                        help=f"Output format: png jpeg webp gif svg (default: {DEFAULT_FORMAT})")
    parser.add_argument("--size", default=DEFAULT_SIZE, metavar="SIZE",
                        help=f"Output size: auto or WIDTHxHEIGHT (default: {DEFAULT_SIZE})")
    parser.add_argument("--quality", default=DEFAULT_QUALITY, metavar="QUALITY",
                        help=f"Quality: auto low medium high xhigh max (default: {DEFAULT_QUALITY})")
    parser.add_argument("--transparent", action="store_true",
                        help="Request transparent background (png, webp, svg only)")
    parser.add_argument("--force", action="store_true",
                        help="Overwrite an existing output file")

    return parser


def _epilog() -> str:
    models_list = "\n  ".join(sorted(ALLOWED_MODELS))
    formats_list = ", ".join(sorted(ALLOWED_FORMATS))
    qualities_list = ", ".join(sorted(ALLOWED_QUALITIES))
    return (
        f"Supported formats: {formats_list}\n\n"
        f"Supported qualities: {qualities_list}\n\n"
        f"Supported models:\n  {models_list}\n\n"
        "API key: read from OPENAI_API_KEY environment variable only.\n"
    )


def _fail(msg: str) -> None:
    sys.stderr.write(msg + "\n")
    sys.exit(1)


def main() -> None:
    try:
        _run()
    except SystemExit:
        raise
    except KeyboardInterrupt:
        _fail("imagegen 已中斷。")
    except Exception:
        _fail("imagegen 失敗。")


def _run() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    # API key — 缺席立即失敗，不送出任何請求
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        _fail("缺少 OPENAI_API_KEY 環境變數。")

    # Prompt 來源（argparse 已確保恰好一個）
    if args.prompt is not None:
        prompt = args.prompt
    else:
        pf = args.prompt_file
        if not os.path.isfile(pf):
            _fail(f"找不到 prompt 檔案：{pf!r}")
        try:
            with open(pf, encoding="utf-8") as fh:
                prompt = fh.read()
        except OSError:
            _fail(f"無法讀取 prompt 檔案：{pf!r}")
        except UnicodeDecodeError:
            _fail(f"prompt 檔案不是 UTF-8：{pf!r}")

    fmt = args.format.lower()

    # ---- 本地驗證（聯絡 Provider 之前全部完成）----

    if err := validate_model(args.model):
        _fail(err)

    if err := validate_format(fmt):
        _fail(err)

    if err := validate_extension(args.output, fmt):
        _fail(err)

    if err := validate_quality(args.quality):
        _fail(err)

    if err := validate_size(args.size):
        _fail(err)

    if err := validate_transparent(fmt, args.transparent):
        _fail(err)

    # 輸出路徑衝突
    output_path = os.path.abspath(args.output)
    output_dir = os.path.dirname(output_path) or "."
    if not os.path.isdir(output_dir):
        _fail(f"找不到輸出目錄：{output_dir!r}")
    if os.path.exists(output_path) and not args.force:
        _fail(
            f"輸出檔案已存在：{output_path!r}。"
            f"加 --force 可強制覆寫。"
        )

    # ---- Reference image 驗證（聯絡 Provider 之前）----

    refs: list[str] = args.ref or []
    if refs:
        if err := validate_refs(refs):
            _fail(err)

    # ---- Provider ----

    base_url = os.environ.get("OPENAI_BASE_URL", DEFAULT_BASE_URL)
    provider = OpenAIProvider(api_key=api_key, base_url=base_url)

    try:
        if refs:
            edit_request = EditRequest(
                prompt=prompt,
                refs=tuple(refs),
                model=args.model,
                size=args.size,
                quality=args.quality,
                transparent=args.transparent,
                format=fmt,
            )
            result = provider.edit(edit_request)
        else:
            gen_request = GenerateRequest(
                prompt=prompt,
                model=args.model,
                size=args.size,
                quality=args.quality,
                transparent=args.transparent,
                format=fmt,
            )
            result = provider.generate(gen_request)
    except ProviderError as exc:
        _fail(str(exc))

    # ---- 寫出輸出檔案 ----

    sha256 = hashlib.sha256(result.data).hexdigest()
    try:
        mode = "wb" if args.force else "xb"
        with open(output_path, mode) as fh:
            fh.write(result.data)
    except FileExistsError:
        _fail(
            f"輸出檔案已存在：{output_path!r}。"
            f"加 --force 可強制覆寫。"
        )
    except OSError as exc:
        _fail(_one_line(f"無法寫入輸出檔案：{exc}"))

    # ---- 成功 JSON（stdout，恰好一行）----

    out = {
        "status": "ok",
        "path": output_path,
        "model": result.model,
        "format": result.format,
        "sha256": sha256,
        "usage": result.usage,
    }
    sys.stdout.write(json.dumps(out) + "\n")
