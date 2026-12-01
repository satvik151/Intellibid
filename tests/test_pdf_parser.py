"""Tests for the PyMuPDF PDF parser in core.parsing.pdf_parser."""

from __future__ import annotations

from pathlib import Path

import fitz

from core.parsing.pdf_parser import parse_pdf


def _create_two_page_pdf(path: Path) -> None:
    """Create a synthetic two-page digital PDF for parser testing."""
    doc = fitz.open()
    page1 = doc.new_page()
    page1.insert_text(
        (72, 72),
        "TENDER SPECIFICATION\nSupply and lay M30 RCC pavement - Rs. 4,50,000.00 (18% GST).\n"
        "Traffic diversion signage is excluded by others.",
    )
    page2 = doc.new_page()
    page2.insert_text(
        (72, 72),
        "Page 2 Technical Clause\nDeduction for late completion: -2.5% per week.",
    )
    doc.save(path)
    doc.close()


def _create_blank_scanned_like_pdf(path: Path) -> None:
    """Create a synthetic PDF page containing an image/drawing but no selectable text."""
    doc = fitz.open()
    page = doc.new_page()
    page.draw_rect(fitz.Rect(50, 50, 200, 120), color=(0, 0, 0), fill=(0.9, 0.9, 0.9))
    doc.save(path)
    doc.close()


def test_parse_two_page_pdf_preserves_text_and_one_based_pages(tmp_path: Path) -> None:
    """Verify known text extraction, currency/negative/exclusion preservation, and 1-based pages."""
    pdf_path = tmp_path / "tender_sample.pdf"
    _create_two_page_pdf(pdf_path)

    result = parse_pdf(
        file_path=pdf_path,
        document_id="doc_pdf_1",
        filename="tender_sample.pdf",
        content_hash="hash_1",
    )

    assert result.parsed_document.processing_status == "completed"
    assert result.page_count == 2
    segments = result.parsed_document.text_segments
    assert len(segments) >= 2

    page_numbers = {seg.source.page_no for seg in segments}
    assert page_numbers == {1, 2}
    assert all(seg.source.document_id == "doc_pdf_1" for seg in segments)
    assert all(seg.source.filename == "tender_sample.pdf" for seg in segments)
    assert all(seg.source.sheet_name is None for seg in segments)

    combined = "\n".join(seg.text for seg in segments)
    assert "4,50,000.00" in combined
    assert "18%" in combined
    assert "excluded" in combined.lower()
    assert "-2.5%" in combined


def test_parse_invalid_pdf_returns_failed_status(tmp_path: Path) -> None:
    """Verify corrupted PDFs fail gracefully with clear warning rather than crashing."""
    bad_pdf = tmp_path / "corrupt.pdf"
    bad_pdf.write_bytes(b"NOT_A_VALID_PDF_BINARY_STREAM")

    result = parse_pdf(
        file_path=bad_pdf,
        document_id="doc_bad",
        filename="corrupt.pdf",
        content_hash="hash_bad",
    )

    assert result.parsed_document.processing_status == "failed"
    assert result.parsed_document.text_segments == []
    assert result.parsed_document.warnings


def test_parse_unreadable_scanned_pdf_flags_needs_ocr_when_ocr_unavailable(tmp_path: Path) -> None:
    """Verify image-only/blank pages without OCR return needs_ocr and install instructions."""
    scanned_pdf = tmp_path / "scanned.pdf"
    _create_blank_scanned_like_pdf(scanned_pdf)

    result = parse_pdf(
        file_path=scanned_pdf,
        document_id="doc_scan",
        filename="scanned.pdf",
        content_hash="hash_scan",
        ocr_available=False,
    )

    assert result.parsed_document.processing_status == "needs_ocr"
    assert any(
        "tesseract" in w.lower() or "ocr" in w.lower() for w in result.parsed_document.warnings
    )


def test_parse_password_protected_pdf_returns_failed_status(tmp_path: Path) -> None:
    """Verify encrypted PDFs fail cleanly with a descriptive warning."""
    enc_pdf = tmp_path / "encrypted.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Confidential tender text")
    doc.save(enc_pdf, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="secret123", owner_pw="owner123")
    doc.close()

    result = parse_pdf(
        file_path=enc_pdf,
        document_id="doc_enc",
        filename="encrypted.pdf",
        content_hash="hash_enc",
    )

    assert result.parsed_document.processing_status == "failed"
    assert any("password" in w.lower() for w in result.parsed_document.warnings)


def test_parse_scanned_pdf_uses_tesseract_when_ocr_available(tmp_path: Path) -> None:
    """Verify OCR extracts text from an image-only PDF when Tesseract is installed."""
    from PIL import Image, ImageDraw

    from core.config import get_settings

    settings = get_settings()
    if not settings.ocr_available:
        import pytest

        pytest.skip("Tesseract OCR binary not installed on host")

    img = Image.new("RGB", (900, 200), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((40, 60), "TENDER CLAUSE 42: M30 CONCRETE INCLUDED", fill="black")
    img_path = tmp_path / "scan_page.png"
    img.save(img_path)

    pdf_path = tmp_path / "image_only.pdf"
    doc = fitz.open()
    page = doc.new_page(width=900, height=200)
    page.insert_image(fitz.Rect(0, 0, 900, 200), filename=str(img_path))
    doc.save(pdf_path)
    doc.close()

    result = parse_pdf(
        file_path=pdf_path,
        document_id="doc_ocr_live",
        filename="image_only.pdf",
        content_hash="hash_ocr_live",
        ocr_available=settings.ocr_available,
        tesseract_cmd=settings.tesseract_cmd,
    )

    assert result.parsed_document.processing_status == "completed"
    assert any("ocr applied" in w.lower() for w in result.parsed_document.warnings)
    combined = "\n".join(seg.text for seg in result.parsed_document.text_segments).upper()
    assert "CONCRETE" in combined or "TENDER" in combined
