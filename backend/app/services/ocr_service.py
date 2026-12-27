import os
import io
import re
from typing import Dict, Any, Tuple, Optional
from PIL import Image
from app.core.config import settings

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False

class OcrService:
    """
    Replaceable OCR service for extracting text from images (timetable, scanned notes).
    Provides text extraction and confidence scoring.
    """

    @staticmethod
    def extract_text_from_image(image_path: str) -> Tuple[str, float]:
        """
        Extracts text from an image file and returns (extracted_text, confidence_score).
        Confidence is normalized from 0.0 to 1.0.
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image not found: {image_path}")

        try:
            pil_img = Image.open(image_path)
            # Convert to RGB if needed
            if pil_img.mode in ("RGBA", "P"):
                pil_img = pil_img.convert("RGB")
        except Exception as e:
            return "", 0.0

        # Primary: Gemini 2.5 Flash Multimodal OCR
        if settings.GEMINI_API_KEY and GENAI_AVAILABLE:
            try:
                client = genai.Client(api_key=settings.GEMINI_API_KEY)
                img_byte_arr = io.BytesIO()
                pil_img.save(img_byte_arr, format='JPEG', quality=95)
                img_bytes = img_byte_arr.getvalue()

                prompt = (
                    "Extract all written and printed text from this image accurately. "
                    "Preserve table structures, dates, subject names, columns, and headings as clean text. "
                    "Do not hallucinate or add commentary. Return only the extracted text."
                )

                response = client.models.generate_content(
                    model=settings.AI_MODEL,
                    contents=[
                        types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                        prompt
                    ]
                )

                extracted_text = (response.text or "").strip()
                if extracted_text:
                    # High confidence when Gemini extracts content
                    return extracted_text, 0.95
            except Exception as e:
                print(f"[OcrService] Gemini vision OCR error: {e}. Falling back.")

        # Fallback: Basic image analysis (flags low confidence for manual review)
        width, height = pil_img.size
        fallback_msg = (
            f"[Image OCR Notice: {os.path.basename(image_path)} ({width}x{height}px) processed. "
            "Please confirm or edit extracted details in the table below.]"
        )
        return fallback_msg, 0.40

    @staticmethod
    def is_low_confidence(confidence: float, threshold: float = 0.85) -> bool:
        """Determines if an OCR extraction requires explicit student manual confirmation."""
        return confidence < threshold

