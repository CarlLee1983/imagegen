"""validation.py — 所有本地驗證邏輯。

在聯絡 Provider 之前先做完；任何錯誤回傳說明字串，None 表示合法。
"""
import os
import re

# spec 2026-12-17 快照：目前可用的 OpenAI Image Model 清單
ALLOWED_MODELS: frozenset[str] = frozenset(
    {
        "gpt-image-1-mini",
        "gpt-image-1.5",
        "gpt-image-2",
        "gpt-image-2-2026-04-21",
        "gpt-image-2.5-sunburst",
        "gpt-image-2.5-sunburst-2026-09-08",
        "gpt-image-2.5-flare",
        "gpt-image-2.5-flare-2026-09-08",
        "gpt-image-2.6-sunburst",
        "gpt-image-2.6-flare",
        "chatgpt-image-latest",
    }
)

ALLOWED_FORMATS: frozenset[str] = frozenset({"png", "jpeg", "webp", "gif", "svg"})

# 透明背景只有這三種格式支援
TRANSPARENT_FORMATS: frozenset[str] = frozenset({"png", "webp", "svg"})

ALLOWED_QUALITIES: frozenset[str] = frozenset(
    {"low", "medium", "high", "xhigh", "max", "auto"}
)

# format -> 合法副檔名集合（小寫含點）
FORMAT_EXTENSIONS: dict[str, frozenset[str]] = {
    "png":  frozenset({".png"}),
    "jpeg": frozenset({".jpg", ".jpeg"}),
    "webp": frozenset({".webp"}),
    "gif":  frozenset({".gif"}),
    "svg":  frozenset({".svg"}),
}

DEFAULT_MODEL   = "gpt-image-2.6-sunburst"
DEFAULT_FORMAT  = "png"
DEFAULT_SIZE    = "1024x1024"
DEFAULT_QUALITY = "auto"

# spec §「Allow up to 16 Reference images」
MAX_REFS = 16


def validate_model(model: str) -> str | None:
    if model not in ALLOWED_MODELS:
        return (
            f"不支援的 Model：{model!r}。"
            f"請用 --help 查看支援清單。"
        )
    return None


def validate_format(fmt: str) -> str | None:
    if fmt not in ALLOWED_FORMATS:
        allowed = ", ".join(sorted(ALLOWED_FORMATS))
        return f"不支援的輸出格式：{fmt!r}。允許：{allowed}。"
    return None


def validate_extension(output_path: str, fmt: str) -> str | None:
    ext = os.path.splitext(output_path)[1].lower()
    allowed = FORMAT_EXTENSIONS.get(fmt, frozenset())
    if ext not in allowed:
        return (
            f"輸出路徑副檔名 {ext!r} 與格式 {fmt!r} 不符。"
            f"期望：{', '.join(sorted(allowed))}。"
        )
    return None


def validate_quality(quality: str) -> str | None:
    if quality not in ALLOWED_QUALITIES:
        allowed = ", ".join(sorted(ALLOWED_QUALITIES))
        return f"不支援的品質設定：{quality!r}。允許：{allowed}。"
    return None


def validate_size(size: str) -> str | None:
    if size == "auto":
        return None
    if re.fullmatch(r"[1-9]\d*x[1-9]\d*", size) is None:
        return f"尺寸格式錯誤：{size!r}。請用 WIDTHxHEIGHT（正整數）或 auto。"
    return None


def validate_transparent(fmt: str, transparent: bool) -> str | None:
    if transparent and fmt not in TRANSPARENT_FORMATS:
        return (
            f"格式 {fmt!r} 不支援透明背景。"
            f"請改用 png、webp 或 svg。"
        )
    return None


def validate_refs(refs: list[str]) -> str | None:
    """驗證 Reference image 清單：數量上限與檔案存在。
    任何錯誤回傳說明字串，None 表示合法。
    """
    if len(refs) > MAX_REFS:
        return (
            f"Reference image 數量上限為 {MAX_REFS}"
            f"（提供了 {len(refs)} 張）。"
        )
    for path in refs:
        if not os.path.isfile(path):
            return f"找不到 Reference image 檔案：{path!r}"
    return None
