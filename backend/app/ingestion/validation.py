"""Upload validation, magic-byte verification, SHA-256 hashing, and malware scanner hook."""

import hashlib
import io
import re
import zipfile
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.core.errors import AppError

ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}

ALLOWED_IMAGE_EXTENSIONS: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

EICAR_TEST_SIGNATURE = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(frozen=True)
class ValidatedUpload:
    """Validated upload metadata and cryptographic hash."""

    safe_filename: str
    mime_type: str
    size_bytes: int
    sha256: str


class MalwareScanner(ABC):
    """Pluggable upload malware scanning interface."""

    @abstractmethod
    def scan_bytes(self, data: bytes, filename: str) -> None:
        """Raise AppError if suspicious or malicious payload is detected."""


class BasicSignatureScanner(MalwareScanner):
    """Lightweight signature scanner detecting test malware markers when ClamAV is absent."""

    def scan_bytes(self, data: bytes, filename: str) -> None:
        _ = filename
        if EICAR_TEST_SIGNATURE in data:
            raise AppError(
                code="malware_detected",
                message="Upload rejected by security scan.",
                status_code=400,
            )


def sanitize_filename(raw_filename: str) -> str:
    """Strip directory traversal components and normalize filename safely."""
    base_name = Path(raw_filename or "document").name.strip()
    cleaned = _SAFE_FILENAME_RE.sub("_", base_name).strip("._")
    if not cleaned:
        return "document"
    return cleaned[:200]


def validate_upload_bytes(
    *,
    filename: str,
    data: bytes,
    max_bytes: int,
    allow_images: bool = False,
    scanner: MalwareScanner | None = None,
) -> ValidatedUpload:
    """Validate upload extension, size, magic bytes, and malware scan."""
    if not data:
        raise AppError(
            code="empty_file",
            message="Uploaded file cannot be empty.",
            status_code=400,
        )
    if len(data) > max_bytes:
        raise AppError(
            code="file_too_large",
            message=f"File exceeds maximum allowed size ({max_bytes} bytes).",
            status_code=413,
        )

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    allowed_map = (
        {**ALLOWED_EXTENSIONS, **ALLOWED_IMAGE_EXTENSIONS} if allow_images else ALLOWED_EXTENSIONS
    )
    if ext not in allowed_map:
        allowed_desc = "PDF, DOCX, TXT, PNG, or JPG" if allow_images else "PDF, DOCX, and TXT"
        raise AppError(
            code="unsupported_file_type",
            message=f"Only {allowed_desc} files are supported.",
            status_code=400,
        )

    mime_type = allowed_map[ext]
    if ext == ".pdf":
        if not data.lstrip().startswith(b"%PDF-"):
            raise AppError(
                code="invalid_pdf_header",
                message="File extension is .pdf but content lacks a valid PDF header.",
                status_code=400,
            )
    elif ext == ".docx":
        if not data.startswith(b"PK\x03\x04"):
            raise AppError(
                code="invalid_docx_header",
                message="File extension is .docx but content is not a valid ZIP/DOCX container.",
                status_code=400,
            )
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise AppError(
                        code="invalid_docx_structure",
                        message="DOCX archive is missing word/document.xml.",
                        status_code=400,
                    )
        except zipfile.BadZipFile as exc:
            raise AppError(
                code="invalid_docx_archive",
                message="Corrupt DOCX archive.",
                status_code=400,
            ) from exc
    elif ext == ".txt":
        if b"\x00" in data:
            raise AppError(
                code="invalid_text_file",
                message="Binary null bytes are not allowed in plain text uploads.",
                status_code=400,
            )
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise AppError(
                code="invalid_text_encoding",
                message="Text file must be valid UTF-8 encoded text.",
                status_code=400,
            ) from exc
    elif ext in ALLOWED_IMAGE_EXTENSIONS:
        if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise AppError(
                code="invalid_image_header",
                message="File extension is .png but content lacks a valid PNG signature.",
                status_code=400,
            )
        if ext in (".jpg", ".jpeg") and not data.startswith(b"\xff\xd8\xff"):
            raise AppError(
                code="invalid_image_header",
                message="File extension is JPG but content lacks a valid JPEG signature.",
                status_code=400,
            )
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
        except (UnidentifiedImageError, OSError) as exc:
            raise AppError(
                code="corrupt_image_file",
                message="Uploaded image could not be verified.",
                status_code=400,
            ) from exc

    active_scanner = scanner or BasicSignatureScanner()
    active_scanner.scan_bytes(data, safe_name)

    digest = hashlib.sha256(data).hexdigest()
    return ValidatedUpload(
        safe_filename=safe_name,
        mime_type=mime_type,
        size_bytes=len(data),
        sha256=digest,
    )
