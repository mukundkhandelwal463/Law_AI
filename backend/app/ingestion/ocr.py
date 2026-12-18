"""OCR abstraction and Tesseract implementation with confidence scoring."""

import shutil
from abc import ABC, abstractmethod
from dataclasses import dataclass

import pytesseract
from PIL import Image


@dataclass(frozen=True)
class OCRPageResult:
    """Extracted OCR output and confidence metadata for a single page image."""

    text: str
    confidence: float | None
    available: bool
    warning: str | None = None


class OCREngine(ABC):
    """Pluggable OCR interface for scanned legal documents."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the OCR runtime is ready to process images."""

    @abstractmethod
    def ocr_image(self, image: Image.Image, language: str = "eng") -> OCRPageResult:
        """Extract text and mean confidence score (0-100) from an image."""


class TesseractOCREngine(OCREngine):
    """Local Tesseract OCR adapter; degrades cleanly when tesseract binary is absent."""

    def is_available(self) -> bool:
        return shutil.which("tesseract") is not None

    def ocr_image(self, image: Image.Image, language: str = "eng") -> OCRPageResult:
        if not self.is_available():
            return OCRPageResult(
                text="",
                confidence=None,
                available=False,
                warning="ocr_engine_unavailable",
            )

        lang_code = "hin+eng" if language.lower().startswith("hi") else "eng"
        data = pytesseract.image_to_data(
            image,
            lang=lang_code,
            output_type=pytesseract.Output.DICT,
        )
        words: list[str] = []
        confidences: list[float] = []
        raw_texts = data.get("text", [])
        raw_confs = data.get("conf", [])

        for word, conf in zip(raw_texts, raw_confs, strict=False):
            word_str = str(word).strip()
            if not word_str:
                continue
            words.append(word_str)
            try:
                conf_val = float(conf)
                if conf_val >= 0:
                    confidences.append(conf_val)
            except (TypeError, ValueError):
                continue

        mean_conf = round(sum(confidences) / len(confidences), 2) if confidences else 0.0
        return OCRPageResult(
            text=" ".join(words),
            confidence=mean_conf,
            available=True,
        )
