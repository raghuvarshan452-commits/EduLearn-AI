"""
Pluggable OCR interface for Tier 2 & Tier 3 documents requiring Tamil/English OCR.
Phase 1 identifies and queues OCR-required pages honestly without fabricating OCR output.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass
class OCRPageResult:
    page_number: int
    text: str
    confidence: float
    engine_name: str
    language_hint: str
    success: bool
    error: Optional[str] = None


class BaseOCREngine(ABC):
    """Abstract interface for future Tamil + English OCR engines (Surya, Tesseract, PaddleOCR, Vision)."""

    @property
    @abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def is_available(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def extract_page(self, pdf_path: Path, page_number: int, languages: List[str]) -> OCRPageResult:
        raise NotImplementedError


class PendingOCREngine(BaseOCREngine):
    """Default Phase 1 stub: flags pages as OCR_REQUIRED without claiming extraction succeeded."""

    @property
    def name(self) -> str:
        return "ocr_pending_interface"

    def is_available(self) -> bool:
        return False

    def extract_page(self, pdf_path: Path, page_number: int, languages: List[str]) -> OCRPageResult:
        return OCRPageResult(
            page_number=page_number,
            text="",
            confidence=0.0,
            engine_name=self.name,
            language_hint=",".join(languages),
            success=False,
            error="OCR engine not executed in Phase 1; queued for OCR.",
        )
