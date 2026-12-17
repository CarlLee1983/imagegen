"""provider.py — Provider 介面（ABC）與共用資料類別。

第一版只有 OpenAI Provider；介面設計讓之後可新增其他 Provider
而無需改動 CLI contract。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class GenerateRequest:
    """Generate 操作的通用請求。"""
    prompt: str
    model: str
    size: str
    quality: str
    transparent: bool
    format: str


@dataclass(frozen=True)
class EditRequest:
    """Edit 操作的通用請求（帶 Reference image）。"""
    prompt: str
    refs: tuple[str, ...]  # Reference image 路徑（已驗證存在）
    model: str
    size: str
    quality: str
    transparent: bool
    format: str


@dataclass(frozen=True)
class ProviderResult:
    """Provider 回傳的結果。"""
    data: bytes          # 輸出檔案原始位元組
    model: str           # 實際使用的 Model
    format: str          # 實際使用的輸出格式
    usage: dict | None   # API 回傳的 usage 物件；缺席時為 None


class Provider(ABC):
    """Provider 介面：每個外部生圖服務各自實作。"""

    @abstractmethod
    def generate(self, request: GenerateRequest) -> ProviderResult:
        """無 Reference image 的 Generate 操作。"""
        ...

    @abstractmethod
    def edit(self, request: EditRequest) -> ProviderResult:
        """帶 Reference image 的 Edit 操作。"""
        ...
