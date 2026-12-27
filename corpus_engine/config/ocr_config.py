"""
Centralized, configurable OCR settings for Tamil Content Recovery.
Never hardcode DPI, languages, or PSM across callers — override via environment variables if needed.
"""
import os
from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class OCRConfig:
    dpi: int = 300
    languages: tuple = ("tam", "eng")
    psm: int = 3
    max_workers: int = 6
    page_timeout_sec: int = 60
    min_readable_tamil_chars: int = 25

    @property
    def lang_list(self) -> List[str]:
        return list(self.languages)

    @property
    def lang_string(self) -> str:
        return "+".join(self.languages)


def load_ocr_config() -> OCRConfig:
    dpi = int(os.getenv("EDULEARN_OCR_DPI", "300"))
    psm = int(os.getenv("EDULEARN_OCR_PSM", "3"))
    langs_raw = os.getenv("EDULEARN_OCR_LANGUAGES", "tam+eng")
    langs = tuple(l.strip() for l in langs_raw.split("+") if l.strip()) or ("tam", "eng")
    cpu = os.cpu_count() or 4
    default_workers = max(2, min(8, cpu // 2))
    max_workers = int(os.getenv("EDULEARN_OCR_WORKERS", str(default_workers)))
    timeout_sec = int(os.getenv("EDULEARN_OCR_TIMEOUT", "60"))
    return OCRConfig(
        dpi=dpi,
        languages=langs,
        psm=psm,
        max_workers=max_workers,
        page_timeout_sec=timeout_sec,
    )
