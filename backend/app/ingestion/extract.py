"""Structured PDF, DOCX, and TXT extraction with automatic scanned-PDF OCR fallback."""

import io
from dataclasses import dataclass, field

import docx
import pdfplumber
import pypdfium2 as pdfium
from PIL import Image

from app.ingestion.ocr import OCREngine, TesseractOCREngine

MIN_TEXT_CHARS_PER_DOCUMENT = 30


@dataclass
class ExtractionResult:
    """Normalized extracted text and provenance warnings for admin review."""

    text: str
    page_count: int
    ocr_used: bool
    ocr_confidence: float | None
    warnings: list[str] = field(default_factory=list)
    needs_ocr_review: bool = False


def extract_document_content(
    *,
    data: bytes,
    mime_type: str,
    language: str = "en",
    ocr_confidence_threshold: float = 75.0,
    ocr_engine: OCREngine | None = None,
) -> ExtractionResult:
    """Extract text and page boundaries from PDF, DOCX, or TXT bytes."""
    if mime_type == "application/pdf":
        return _extract_pdf(
            data=data,
            language=language,
            ocr_confidence_threshold=ocr_confidence_threshold,
            ocr_engine=ocr_engine or TesseractOCREngine(),
        )
    if mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        return _extract_docx(data)
    if mime_type == "text/plain":
        return _extract_txt(data)
    if mime_type in ("image/png", "image/jpeg"):
        return _extract_image(
            data=data,
            language=language,
            ocr_confidence_threshold=ocr_confidence_threshold,
            ocr_engine=ocr_engine or TesseractOCREngine(),
        )
    return ExtractionResult(
        text="",
        page_count=0,
        ocr_used=False,
        ocr_confidence=None,
        warnings=["unsupported_mime_type"],
        needs_ocr_review=True,
    )


def _extract_pdf(
    *,
    data: bytes,
    language: str,
    ocr_confidence_threshold: float,
    ocr_engine: OCREngine,
) -> ExtractionResult:
    warnings: list[str] = []
    page_texts: list[str] = []
    page_count = 0

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        page_count = len(pdf.pages)
        for idx, page in enumerate(pdf.pages, start=1):
            raw = (page.extract_text() or "").strip()
            if raw:
                page_texts.append(f"[Page {idx}]\n{raw}")

    combined = "\n\n".join(page_texts).strip()
    non_ws_len = len("".join(combined.split()))
    if non_ws_len >= MIN_TEXT_CHARS_PER_DOCUMENT:
        return ExtractionResult(
            text=combined,
            page_count=page_count,
            ocr_used=False,
            ocr_confidence=None,
            warnings=warnings,
            needs_ocr_review=False,
        )

    # Scanned or image-only PDF detected -> render pages and run OCR.
    if not ocr_engine.is_available():
        warnings.append("scanned_pdf_detected_ocr_engine_unavailable")
        return ExtractionResult(
            text=combined,
            page_count=page_count,
            ocr_used=False,
            ocr_confidence=None,
            warnings=warnings,
            needs_ocr_review=True,
        )

    ocr_pages: list[str] = []
    confidences: list[float] = []
    pdf_doc = pdfium.PdfDocument(data)
    try:
        for idx in range(len(pdf_doc)):
            page = pdf_doc[idx]
            bitmap = page.render(scale=2.0)
            pil_image = bitmap.to_pil()
            ocr_res = ocr_engine.ocr_image(pil_image, language=language)
            if ocr_res.warning and ocr_res.warning not in warnings:
                warnings.append(ocr_res.warning)
            if ocr_res.text.strip():
                ocr_pages.append(f"[Page {idx + 1} · OCR]\n{ocr_res.text.strip()}")
            if ocr_res.confidence is not None:
                confidences.append(ocr_res.confidence)
    finally:
        pdf_doc.close()

    ocr_text = "\n\n".join(ocr_pages).strip()
    mean_conf = round(sum(confidences) / len(confidences), 2) if confidences else 0.0
    needs_review = False

    if not ocr_text:
        warnings.append("empty_ocr_text")
        needs_review = True
    if mean_conf < ocr_confidence_threshold:
        warnings.append(f"low_ocr_confidence ({mean_conf:.1f}% < {ocr_confidence_threshold:.1f}%)")
        needs_review = True

    return ExtractionResult(
        text=ocr_text,
        page_count=page_count,
        ocr_used=True,
        ocr_confidence=mean_conf,
        warnings=warnings,
        needs_ocr_review=needs_review,
    )


def _extract_docx(data: bytes) -> ExtractionResult:
    doc = docx.Document(io.BytesIO(data))
    parts: list[str] = []
    for para in doc.paragraphs:
        txt = para.text.strip()
        if txt:
            parts.append(txt)
    for table in doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))

    joined = "\n\n".join(parts).strip()
    warnings = ["empty_extracted_text"] if not joined else []
    return ExtractionResult(
        text=joined,
        page_count=1,
        ocr_used=False,
        ocr_confidence=None,
        warnings=warnings,
        needs_ocr_review=not bool(joined),
    )


def _extract_txt(data: bytes) -> ExtractionResult:
    text = data.decode("utf-8").strip()
    warnings = ["empty_extracted_text"] if not text else []
    return ExtractionResult(
        text=text,
        page_count=1,
        ocr_used=False,
        ocr_confidence=None,
        warnings=warnings,
        needs_ocr_review=not bool(text),
    )


def _extract_image(
    *,
    data: bytes,
    language: str,
    ocr_confidence_threshold: float,
    ocr_engine: OCREngine,
) -> ExtractionResult:
    warnings: list[str] = []
    with Image.open(io.BytesIO(data)) as img:
        rgb_img = img.convert("RGB")
        ocr_res = ocr_engine.ocr_image(rgb_img, language=language)

    if ocr_res.warning:
        warnings.append(ocr_res.warning)
    cleaned = ocr_res.text.strip()
    conf = ocr_res.confidence if ocr_res.confidence is not None else 0.0
    needs_review = False
    if not cleaned:
        warnings.append("empty_ocr_text")
        needs_review = True
    if conf < ocr_confidence_threshold:
        warnings.append(f"low_ocr_confidence ({conf:.1f}% < {ocr_confidence_threshold:.1f}%)")
        needs_review = True

    return ExtractionResult(
        text=f"[Page 1 · OCR]\n{cleaned}".strip() if cleaned else "",
        page_count=1,
        ocr_used=True,
        ocr_confidence=conf,
        warnings=warnings,
        needs_ocr_review=needs_review,
    )
