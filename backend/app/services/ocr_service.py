import json
from pathlib import Path
from typing import Any

from PIL import Image
import fitz
import numpy as np

OCR_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
OCR_PDF_EXTENSIONS = {".pdf"}

_ocr_instance = None


def _load_ocr() -> Any:
    global _ocr_instance
    if _ocr_instance is not None:
        return _ocr_instance

    try:
        from paddleocr import PaddleOCR
    except ImportError as exc:
        raise RuntimeError(
            "PaddleOCR is not installed. Install paddleocr/paddlepaddle in requirements."
        ) from exc

    try:
        _ocr_instance = PaddleOCR(lang="en", device="cpu", enable_mkldnn=False)
    except Exception as exc:
        raise RuntimeError(
            "Failed to initialize PaddleOCR. Please ensure the installed paddleocr package is compatible with this version."
        ) from exc
    return _ocr_instance


def _normalize_text(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)


def _extract_lines_from_results(results: list[Any]) -> list[str]:
    lines: list[str] = []
    if not results:
        return lines
    for page in results:
        if isinstance(page, dict):
            # Direct key check for PaddleOCR 3.6.0 schema
            rec_texts = page.get("rec_texts", [])
            if not rec_texts:
                rec_result = page.get("text_rec_result", {})
                if isinstance(rec_result, dict):
                    rec_texts = rec_result.get("rec_texts", [])
            for text in rec_texts:
                cleaned = str(text).strip()
                if cleaned:
                    lines.append(cleaned)
        elif isinstance(page, list):
            # Fallback to old format just in case
            for line in page:
                if len(line) >= 2:
                    text = line[1][0] if isinstance(line[1], (list, tuple)) else line[1]
                    cleaned = str(text).strip()
                    if cleaned:
                        lines.append(cleaned)
    return lines


def extract_text_from_image(path: Path) -> dict[str, Any]:
    """Extract text from an image using PaddleOCR."""
    ocr = _load_ocr()
    results = ocr.predict(str(path))
    lines = _extract_lines_from_results(results)
    raw_text = _normalize_text("\n".join(lines))
    return {"raw_text": raw_text, "lines": lines}


def extract_text_from_pdf(path: Path) -> dict[str, Any]:
    """Extract text from a PDF, falling back to OCR on image-only pages."""
    ocr = _load_ocr()
    doc = fitz.open(str(path))
    pages: list[str] = []
    lines: list[str] = []

    for page in doc:
        page_text = page.get_text("text")
        if page_text and page_text.strip():
            page_lines = [line.strip() for line in page_text.splitlines() if line.strip()]
            pages.extend(page_lines)
            lines.extend(page_lines)
            continue

        # Fallback to page rendering + OCR
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
        image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        results = ocr.predict(np.array(image))
        page_lines = _extract_lines_from_results(results)
        pages.extend(page_lines)
        lines.extend(page_lines)

    raw_text = _normalize_text("\n".join(pages))
    return {"raw_text": raw_text, "lines": lines}


def extract_text(path: Path) -> dict[str, Any]:
    """Extract raw text and line-level OCR output from a supported file."""
    ext = path.suffix.lower()
    if ext in OCR_IMAGE_EXTENSIONS:
        return extract_text_from_image(path)
    if ext in OCR_PDF_EXTENSIONS:
        return extract_text_from_pdf(path)
    raise ValueError(f"Unsupported OCR file type: {ext}")

