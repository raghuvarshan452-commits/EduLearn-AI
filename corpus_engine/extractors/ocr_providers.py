"""
Phase 2 OCR Provider Abstraction:
- GeminiVisionOCREngine: Reuses google.genai + configured GEMINI_API_KEY/AI_MODEL with rate-limit backoff & caching.
- TesseractLocalOCREngine: Local Tesseract 5.x CLI via subprocess on 300-DPI PyMuPDF renders; checks installed language packs honestly.
- AutoOCRRouter: Chooses best available engine for requested languages; never fabricates OCR output when prerequisites are missing.
"""
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import pymupdf as fitz

from extractors.ocr_interface import BaseOCREngine, OCRPageResult
from processors.database import CorpusDatabase, utc_now_iso

try:
    from google import genai
    from google.genai import types as genai_types
    GENAI_SDK_AVAILABLE = True
except ImportError:
    GENAI_SDK_AVAILABLE = False

DEFAULT_TESSERACT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]


_WM_XOBJ_SIGNATURES = (b"tamilaruvi", b"download-pdf", b"kaninikkalvi")


def render_pdf_page_png(pdf_path: Path, page_number_1based: int, out_png: Path, dpi: int = 250) -> Path:
    """Render a single PDF page (1-based) to PNG using PyMuPDF.
    Safely suppresses vector URL-spam Form XObjects in memory only (never modifies original PDF).
    """
    out_png.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open(str(pdf_path)) as doc:
        if page_number_1based < 1 or page_number_1based > len(doc):
            raise ValueError(f"Page {page_number_1based} out of range (1..{len(doc)})")
        page = doc[page_number_1based - 1]
        for xo in page.get_xobjects():
            xref = xo[0]
            try:
                st = (doc.xref_stream(xref) or b"").lower()
                if any(sig in st for sig in _WM_XOBJ_SIGNATURES):
                    doc.update_stream(xref, b"")
            except Exception:
                pass
        pix = page.get_pixmap(dpi=dpi)
        pix.save(str(out_png))
    return out_png


class TesseractLocalOCREngine(BaseOCREngine):
    """Local offline OCR using Tesseract CLI. Verifies installed tessdata languages before running."""

    _LANGS_CACHE: Dict[str, Set[str]] = {}

    def __init__(self, binary_path: Optional[str] = None, dpi: int = 250, psm: int = 6):
        self.dpi = dpi
        self.psm = psm
        self.binary = binary_path or shutil.which("tesseract")
        if not self.binary:
            for cand in DEFAULT_TESSERACT_PATHS:
                if os.path.exists(cand):
                    self.binary = cand
                    break
        self._installed_langs: Optional[Set[str]] = None

    @property
    def name(self) -> str:
        return "tesseract_local"

    def _scan_tessdata_dir(self) -> Set[str]:
        """Fallback scan of tessdata/*.traineddata if --list-langs times out under CPU load."""
        candidates: List[Path] = []
        env_prefix = os.environ.get("TESSDATA_PREFIX")
        if env_prefix:
            p = Path(env_prefix)
            candidates.append(p)
            candidates.append(p / "tessdata")
        if self.binary:
            candidates.append(Path(self.binary).parent / "tessdata")
        for d in candidates:
            if d.is_dir():
                found = {f.stem for f in d.glob("*.traineddata")}
                if found:
                    return found
        return set()

    def installed_languages(self) -> Set[str]:
        if self._installed_langs is not None:
            return self._installed_langs
        if not self.binary:
            self._installed_langs = set()
            return self._installed_langs
        cache_key = os.path.normcase(os.path.abspath(self.binary))
        cached = self._LANGS_CACHE.get(cache_key)
        if cached:
            self._installed_langs = set(cached)
            return self._installed_langs
        langs: Set[str] = set()
        try:
            run_env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
            proc = subprocess.run(
                [self.binary, "--list-langs"],
                capture_output=True, text=True, timeout=30, check=False, env=run_env,
            )
            for ln in (proc.stdout + "\n" + proc.stderr).splitlines():
                s = ln.strip()
                if s and not s.lower().startswith("list of") and "/" not in s and "\\" not in s and " " not in s:
                    langs.add(s)
        except Exception:
            langs = set()
        if not langs:
            langs = self._scan_tessdata_dir()
        if langs:
            self._LANGS_CACHE[cache_key] = set(langs)
        self._installed_langs = langs
        return self._installed_langs

    def is_available(self) -> bool:
        return bool(self.binary and os.path.exists(self.binary))

    def supports_languages(self, languages: List[str]) -> bool:
        if not self.is_available():
            return False
        avail = self.installed_languages()
        return all(lang in avail for lang in languages)

    def extract_page(self, pdf_path: Path, page_number: int, languages: List[str]) -> OCRPageResult:
        lang_str = "+".join(languages)
        if not self.is_available():
            return OCRPageResult(
                page_number=page_number, text="", confidence=0.0,
                engine_name=self.name, language_hint=lang_str, success=False,
                error="Tesseract binary not found.",
            )
        missing = [l for l in languages if l not in self.installed_languages()]
        if missing:
            return OCRPageResult(
                page_number=page_number, text="", confidence=0.0,
                engine_name=self.name, language_hint=lang_str, success=False,
                error=f"Missing Tesseract language packs: {missing} (installed: {sorted(self.installed_languages())})",
            )

        with tempfile.TemporaryDirectory() as td:
            png_path = Path(td) / f"page_{page_number}.png"
            try:
                render_pdf_page_png(pdf_path, page_number, png_path, dpi=self.dpi)
                run_env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
                proc = subprocess.run(
                    [self.binary, str(png_path), "stdout", "-l", lang_str, "--psm", str(self.psm)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False, env=run_env,
                )
                if proc.returncode != 0:
                    return OCRPageResult(
                        page_number=page_number, text="", confidence=0.0,
                        engine_name=self.name, language_hint=lang_str, success=False,
                        error=f"Tesseract exited with code {proc.returncode}: {proc.stderr[:200]}",
                    )
                txt = proc.stdout.strip()
                conf = 0.80 if len(txt) >= 50 else (0.40 if txt else 0.0)
                return OCRPageResult(
                    page_number=page_number, text=txt, confidence=conf,
                    engine_name=self.name, language_hint=lang_str, success=bool(txt),
                    error=None if txt else "Empty OCR output.",
                )
            except Exception as exc:
                return OCRPageResult(
                    page_number=page_number, text="", confidence=0.0,
                    engine_name=self.name, language_hint=lang_str, success=False,
                    error=f"{type(exc).__name__}: {str(exc)[:200]}",
                )


class GeminiVisionOCREngine(BaseOCREngine):
    """Vision OCR reusing the configured Google GenAI SDK (never hardcodes or logs API keys)."""

    def __init__(self, model_name: Optional[str] = None, dpi: int = 200, max_retries: int = 2):
        self.api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.model_name = (model_name or os.getenv("AI_MODEL", "gemini-2.5-flash")).strip()
        self.dpi = dpi
        self.max_retries = max_retries

    @property
    def name(self) -> str:
        return f"gemini_vision:{self.model_name}"

    def is_available(self) -> bool:
        return bool(self.api_key and GENAI_SDK_AVAILABLE)

    def extract_page(self, pdf_path: Path, page_number: int, languages: List[str]) -> OCRPageResult:
        lang_str = "+".join(languages)
        if not self.is_available():
            return OCRPageResult(
                page_number=page_number, text="", confidence=0.0,
                engine_name=self.name, language_hint=lang_str, success=False,
                error="GEMINI_API_KEY is not configured in the environment.",
            )

        with tempfile.TemporaryDirectory() as td:
            png_path = Path(td) / f"page_{page_number}.png"
            render_pdf_page_png(pdf_path, page_number, png_path, dpi=self.dpi)
            img_bytes = png_path.read_bytes()

        prompt = (
            "Transcribe ALL academic text from this Tamil Nadu Class 10 textbook/exam page accurately. "
            "Preserve Tamil Unicode strictly, preserve English text, preserve question numbers, options, "
            "and mathematical expressions (use plain Unicode or LaTeX). Ignore website watermarks. "
            "Return only the transcribed page text."
        )
        client = genai.Client(api_key=self.api_key)
        last_err = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = client.models.generate_content(
                    model=self.model_name,
                    contents=[
                        prompt,
                        genai_types.Part.from_bytes(data=img_bytes, mime_type="image/png"),
                    ],
                )
                txt = (resp.text or "").strip()
                return OCRPageResult(
                    page_number=page_number, text=txt, confidence=0.92 if txt else 0.0,
                    engine_name=self.name, language_hint=lang_str, success=bool(txt),
                    error=None if txt else "Empty response from Gemini Vision.",
                )
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {str(exc)[:180]}"
                if attempt < self.max_retries:
                    time.sleep(2.0 * (attempt + 1))
        return OCRPageResult(
            page_number=page_number, text="", confidence=0.0,
            engine_name=self.name, language_hint=lang_str, success=False,
            error=last_err,
        )


class GoogleDocumentAIOCREngine(BaseOCREngine):
    """Optional Google Cloud Document AI OCR engine configured strictly via environment variables."""

    def __init__(self, dpi: int = 250):
        self.project_id = os.getenv("GOOGLE_DOCAI_PROJECT_ID", "").strip()
        self.location = os.getenv("GOOGLE_DOCAI_LOCATION", "us").strip()
        self.processor_id = os.getenv("GOOGLE_DOCAI_PROCESSOR_ID", "").strip()
        self.dpi = dpi

    @property
    def name(self) -> str:
        return "google_document_ai"

    def is_available(self) -> bool:
        if not (self.project_id and self.processor_id):
            return False
        try:
            import google.cloud.documentai  # noqa: F401
            return True
        except ImportError:
            return False

    def extract_page(self, pdf_path: Path, page_number: int, languages: List[str]) -> OCRPageResult:
        lang_str = "+".join(languages)
        if not self.is_available():
            return OCRPageResult(
                page_number=page_number,
                text="",
                confidence=0.0,
                engine_name=self.name,
                language_hint=lang_str,
                success=False,
                error="Google Cloud Document AI is not configured (set GOOGLE_DOCAI_PROJECT_ID, GOOGLE_DOCAI_PROCESSOR_ID, and install google-cloud-documentai).",
            )
        try:
            from google.cloud import documentai

            with tempfile.TemporaryDirectory() as td:
                png_path = Path(td) / f"page_{page_number}.png"
                render_pdf_page_png(pdf_path, page_number, png_path, dpi=self.dpi)
                img_bytes = png_path.read_bytes()

            opts = {"api_endpoint": f"{self.location}-documentai.googleapis.com"}
            client = documentai.DocumentProcessorServiceClient(client_options=opts)
            proc_name = client.processor_path(self.project_id, self.location, self.processor_id)
            raw_doc = documentai.RawDocument(content=img_bytes, mime_type="image/png")
            req = documentai.ProcessRequest(name=proc_name, raw_document=raw_doc)
            resp = client.process_document(request=req)
            txt = (resp.document.text or "").strip()
            return OCRPageResult(
                page_number=page_number,
                text=txt,
                confidence=0.90 if txt else 0.0,
                engine_name=self.name,
                language_hint=lang_str,
                success=bool(txt),
                error=None if txt else "Empty response from Google Document AI.",
            )
        except Exception as exc:
            return OCRPageResult(
                page_number=page_number,
                text="",
                confidence=0.0,
                engine_name=self.name,
                language_hint=lang_str,
                success=False,
                error=f"{type(exc).__name__}: {str(exc)[:180]}",
            )


class AutoOCRRouter:
    """Routes OCR requests across Tesseract, Google Document AI, and Gemini Vision with SQLite caching."""

    def __init__(self, db: Optional[CorpusDatabase] = None):
        self.db = db
        self.gemini = GeminiVisionOCREngine()
        self.docai = GoogleDocumentAIOCREngine()
        self.tesseract = TesseractLocalOCREngine()

    def environment_report(self) -> Dict[str, Any]:
        return {
            "gemini_vision_available": self.gemini.is_available(),
            "gemini_model": self.gemini.model_name,
            "google_docai_available": self.docai.is_available(),
            "tesseract_available": self.tesseract.is_available(),
            "tesseract_binary": self.tesseract.binary,
            "tesseract_languages": sorted(self.tesseract.installed_languages()),
            "tamil_ocr_ready": (
                self.gemini.is_available()
                or self.docai.is_available()
                or self.tesseract.supports_languages(["tam"])
            ),
            "english_ocr_ready": (
                self.gemini.is_available()
                or self.docai.is_available()
                or self.tesseract.supports_languages(["eng"])
            ),
        }

    def _get_cached_by_provider(
        self, source_document: str, page_number: int, languages: str, provider_name: str
    ) -> Optional[OCRPageResult]:
        if self.db is None:
            return None
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT provider_name, extracted_text, confidence FROM ocr_cache "
                "WHERE source_document = ? AND page_number = ? AND languages = ? "
                "AND provider_name = ? AND status = 'SUCCESS' LIMIT 1",
                (source_document, page_number, languages, provider_name),
            ).fetchone()
            if row:
                return OCRPageResult(
                    page_number=page_number,
                    text=row["extracted_text"],
                    confidence=float(row["confidence"]),
                    engine_name=row["provider_name"],
                    language_hint=languages,
                    success=True,
                    error=None,
                )
        return None

    def _save_cache(
        self,
        doc_id: Optional[int],
        source_document: str,
        page_number: int,
        lang_key: str,
        res: OCRPageResult,
    ) -> None:
        if self.db is None:
            return
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO ocr_cache (
                    doc_id, source_document, page_number, provider_name, model_name,
                    languages, extracted_text, confidence, status, error_message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id, source_document, page_number, res.engine_name, res.engine_name,
                    lang_key, res.text, res.confidence,
                    "SUCCESS" if res.success else "OCR_REQUIRED", res.error, utc_now_iso(),
                ),
            )

    def ocr_page_multi_engine(
        self,
        pdf_path: Path,
        source_document: str,
        page_number: int,
        languages: List[str],
        doc_id: Optional[int] = None,
        existing_tesseract_text: Optional[str] = None,
    ) -> Dict[str, OCRPageResult]:
        """
        Run all configured providers (Tesseract, Google Document AI, Gemini Vision) on the
        original PDF page image, reusing existing Tesseract output and SQLite cache where present.
        """
        lang_key = "+".join(languages)
        results: Dict[str, OCRPageResult] = {}

        # 1. Tesseract (reuse already-extracted checkpoint text if provided)
        if existing_tesseract_text is not None:
            results["tesseract"] = OCRPageResult(
                page_number=page_number,
                text=existing_tesseract_text,
                confidence=0.80 if len(existing_tesseract_text) >= 50 else 0.40,
                engine_name=self.tesseract.name,
                language_hint=lang_key,
                success=bool(existing_tesseract_text.strip()),
                error=None if existing_tesseract_text.strip() else "Empty Tesseract checkpoint.",
            )
        elif self.tesseract.supports_languages(languages):
            cached = self._get_cached_by_provider(source_document, page_number, lang_key, self.tesseract.name)
            if cached:
                results["tesseract"] = cached
            else:
                res = self.tesseract.extract_page(pdf_path, page_number, languages)
                self._save_cache(doc_id, source_document, page_number, lang_key, res)
                results["tesseract"] = res

        # 2. Google Cloud Document AI (if configured)
        if self.docai.is_available():
            cached = self._get_cached_by_provider(source_document, page_number, lang_key, self.docai.name)
            if cached:
                results["google_document_ai"] = cached
            else:
                res = self.docai.extract_page(pdf_path, page_number, languages)
                self._save_cache(doc_id, source_document, page_number, lang_key, res)
                results["google_document_ai"] = res

        # 3. Gemini Vision (if configured)
        if self.gemini.is_available():
            cached = self._get_cached_by_provider(source_document, page_number, lang_key, self.gemini.name)
            if cached:
                results["gemini_vision"] = cached
            else:
                res = self.gemini.extract_page(pdf_path, page_number, languages)
                self._save_cache(doc_id, source_document, page_number, lang_key, res)
                results["gemini_vision"] = res

        return results

    def ocr_page(
        self,
        pdf_path: Path,
        source_document: str,
        page_number: int,
        languages: List[str],
        doc_id: Optional[int] = None,
    ) -> OCRPageResult:
        lang_key = "+".join(languages)
        # 1. Check cache first (avoids duplicate API/CPU work)
        if self.db is not None:
            with self.db.connect() as conn:
                cached = conn.execute(
                    "SELECT provider_name, extracted_text, confidence, status, error_message FROM ocr_cache "
                    "WHERE source_document = ? AND page_number = ? AND languages = ? AND status = 'SUCCESS' LIMIT 1",
                    (source_document, page_number, lang_key),
                ).fetchone()
                if cached:
                    return OCRPageResult(
                        page_number=page_number, text=cached["extracted_text"],
                        confidence=float(cached["confidence"]), engine_name=cached["provider_name"],
                        language_hint=lang_key, success=True, error=None,
                    )

        # 2. Try Gemini Vision if configured
        if self.gemini.is_available():
            res = self.gemini.extract_page(pdf_path, page_number, languages)
        # 3. Else try local Tesseract if it supports ALL requested languages
        elif self.tesseract.supports_languages(languages):
            res = self.tesseract.extract_page(pdf_path, page_number, languages)
        else:
            res = OCRPageResult(
                page_number=page_number, text="", confidence=0.0,
                engine_name="ocr_unavailable", language_hint=lang_key, success=False,
                error=(
                    f"No configured OCR engine supports languages {languages}. "
                    f"GEMINI_API_KEY is unset and Tesseract installed langs are {sorted(self.tesseract.installed_languages())}."
                ),
            )

        # 4. Cache result
        if self.db is not None:
            with self.db.connect() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO ocr_cache (
                        doc_id, source_document, page_number, provider_name, model_name,
                        languages, extracted_text, confidence, status, error_message, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        doc_id, source_document, page_number, res.engine_name, res.engine_name,
                        lang_key, res.text, res.confidence,
                        "SUCCESS" if res.success else "OCR_REQUIRED", res.error, utc_now_iso(),
                    ),
                )
        return res


def token_overlap_accuracy(ocr_text: str, reference_text: str) -> float:
    """Compute token recall of OCR output against digital reference text (0.0..1.0)."""
    tok_re = re.compile(r"[A-Za-z0-9\u0B80-\u0BFF]{2,}")
    ref_toks = set(tok_re.findall((reference_text or "").lower()))
    ocr_toks = set(tok_re.findall((ocr_text or "").lower()))
    if not ref_toks:
        return 0.0
    return round(len(ref_toks & ocr_toks) / len(ref_toks), 3)
