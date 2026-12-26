from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Tuple

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class ExtractedSection:
    page_number: int
    section: str
    text: str


@dataclass
class ExtractionResult:
    sections: List[ExtractedSection] = field(default_factory=list)
    page_count: int = 0
    ocr_used: bool = False
    full_text: str = ""
    word_count: int = 0


def clean_text(text: str) -> str:
    """Normalize whitespace and strip null/control chars without destroying paragraphs."""
    if not text:
        return ""
    text = text.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    # Collapse excessive horizontal spaces
    text = re.sub(r"[ \t\f\v]+", " ", text)
    # Collapse >2 blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _try_ocr_image(image) -> str:
    """Attempt OCR with pytesseract if the binary is available."""
    try:
        import pytesseract

        settings = get_settings()
        if settings.TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
        return pytesseract.image_to_string(image) or ""
    except Exception as exc:
        logger.debug("OCR unavailable or failed: %s", exc)
        return ""


def extract_pdf(file_path: Path) -> ExtractionResult:
    sections: List[ExtractedSection] = []
    ocr_used = False
    page_count = 0

    try:
        import fitz  # PyMuPDF

        doc = fitz.open(str(file_path))
        page_count = len(doc)
        for idx, page in enumerate(doc, start=1):
            text = clean_text(page.get_text("text"))
            if len(text) < 25:
                # Scanned page candidate — try OCR if available
                try:
                    pix = page.get_pixmap(dpi=200)
                    from PIL import Image
                    import io

                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    ocr_text = clean_text(_try_ocr_image(img))
                    if len(ocr_text) > len(text):
                        text = ocr_text
                        ocr_used = True
                except Exception as exc:
                    logger.debug("PDF OCR render skipped on page %s: %s", idx, exc)
            if text:
                sections.append(
                    ExtractedSection(page_number=idx, section=f"Page {idx}", text=text)
                )
        doc.close()
    except ImportError:
        logger.warning("PyMuPDF not installed; falling back to pypdf.")
        from pypdf import PdfReader

        reader = PdfReader(str(file_path))
        page_count = len(reader.pages)
        for idx, page in enumerate(reader.pages, start=1):
            text = clean_text(page.extract_text() or "")
            if text:
                sections.append(
                    ExtractedSection(page_number=idx, section=f"Page {idx}", text=text)
                )

    full_text = "\n\n".join(s.text for s in sections)
    return ExtractionResult(
        sections=sections,
        page_count=max(page_count, len(sections), 1 if full_text else 0),
        ocr_used=ocr_used,
        full_text=full_text,
        word_count=len(full_text.split()),
    )


def extract_docx(file_path: Path) -> ExtractionResult:
    from docx import Document

    doc = Document(str(file_path))
    sections: List[ExtractedSection] = []
    current_heading = "Section 1"
    current_lines: List[str] = []
    sec_num = 1

    for para in doc.paragraphs:
        txt = clean_text(para.text)
        if not txt:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if "heading" in style_name or "title" in style_name:
            if current_lines:
                sections.append(
                    ExtractedSection(
                        page_number=sec_num,
                        section=current_heading,
                        text="\n".join(current_lines),
                    )
                )
                sec_num += 1
                current_lines = []
            current_heading = txt[:120]
        else:
            current_lines.append(txt)

    # Extract tables too
    for t_idx, table in enumerate(doc.tables, start=1):
        rows_text = []
        for row in table.rows:
            cells = [clean_text(c.text) for c in row.cells if clean_text(c.text)]
            if cells:
                rows_text.append(" | ".join(cells))
        if rows_text:
            current_lines.append(f"[Table {t_idx}]\n" + "\n".join(rows_text))

    if current_lines:
        sections.append(
            ExtractedSection(
                page_number=sec_num,
                section=current_heading,
                text="\n".join(current_lines),
            )
        )

    full_text = "\n\n".join(s.text for s in sections)
    return ExtractionResult(
        sections=sections,
        page_count=max(len(sections), 1 if full_text else 0),
        full_text=full_text,
        word_count=len(full_text.split()),
    )


def extract_pptx(file_path: Path) -> ExtractionResult:
    from pptx import Presentation

    prs = Presentation(str(file_path))
    sections: List[ExtractedSection] = []
    for idx, slide in enumerate(prs.slides, start=1):
        parts: List[str] = []
        title_text = ""
        for shape in slide.shapes:
            if shape.has_text_frame:
                t = clean_text(shape.text_frame.text)
                if t:
                    if not title_text and shape == getattr(slide.shapes, "title", None):
                        title_text = t[:100]
                    parts.append(t)
            if shape.has_table:
                for row in shape.table.rows:
                    cells = [clean_text(c.text) for c in row.cells if clean_text(c.text)]
                    if cells:
                        parts.append(" | ".join(cells))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = clean_text(slide.notes_slide.notes_text_frame.text)
            if notes:
                parts.append(f"[Speaker Notes] {notes}")
        slide_text = "\n".join(parts)
        if slide_text:
            sections.append(
                ExtractedSection(
                    page_number=idx,
                    section=f"Slide {idx}: {title_text}" if title_text else f"Slide {idx}",
                    text=slide_text,
                )
            )

    full_text = "\n\n".join(s.text for s in sections)
    return ExtractionResult(
        sections=sections,
        page_count=max(len(prs.slides), len(sections)),
        full_text=full_text,
        word_count=len(full_text.split()),
    )


def extract_text_or_md(file_path: Path, is_markdown: bool = False) -> ExtractionResult:
    raw = ""
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            raw = file_path.read_text(encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    raw = clean_text(raw)
    sections: List[ExtractedSection] = []

    if is_markdown and raw:
        # Split on markdown headings for true section traceability
        pattern = re.compile(r"^(#{1,4})\s+(.+)$", re.MULTILINE)
        matches = list(pattern.finditer(raw))
        if matches:
            sec_num = 1
            if matches[0].start() > 0:
                intro = raw[: matches[0].start()].strip()
                if intro:
                    sections.append(ExtractedSection(sec_num, "Introduction", intro))
                    sec_num += 1
            for i, m in enumerate(matches):
                end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
                heading = m.group(2).strip()[:120]
                body = raw[m.start() : end].strip()
                if body:
                    sections.append(ExtractedSection(sec_num, heading, body))
                    sec_num += 1
        else:
            sections.append(ExtractedSection(1, "Section 1", raw))
    elif raw:
        # Group plain text into ~400-word logical pages
        paragraphs = [p.strip() for p in raw.split("\n\n") if p.strip()]
        buf: List[str] = []
        words = 0
        page_num = 1
        for p in paragraphs:
            buf.append(p)
            words += len(p.split())
            if words >= 400:
                sections.append(
                    ExtractedSection(page_num, f"Page {page_num}", "\n\n".join(buf))
                )
                buf = []
                words = 0
                page_num += 1
        if buf:
            sections.append(
                ExtractedSection(page_num, f"Page {page_num}", "\n\n".join(buf))
            )

    full_text = "\n\n".join(s.text for s in sections)
    return ExtractionResult(
        sections=sections,
        page_count=max(len(sections), 1 if full_text else 0),
        full_text=full_text,
        word_count=len(full_text.split()),
    )


def extract_document(file_path: Path, file_type: str) -> ExtractionResult:
    ft = file_type.lower().lstrip(".")
    if ft == "pdf":
        return extract_pdf(file_path)
    if ft == "docx":
        return extract_docx(file_path)
    if ft == "pptx":
        return extract_pptx(file_path)
    if ft == "md":
        return extract_text_or_md(file_path, is_markdown=True)
    if ft == "txt":
        return extract_text_or_md(file_path, is_markdown=False)
    raise ValueError(f"Unsupported file type: {file_type}")


def chunk_sections(
    sections: List[ExtractedSection],
    document_id: str,
    user_id: str,
    document_name: str,
    chunk_size_chars: int = 900,
    overlap_chars: int = 160,
) -> List[dict]:
    """Split extracted sections into overlapping chunks preserving exact source traceability."""
    chunks: List[dict] = []
    global_idx = 0

    for sec in sections:
        text = sec.text.strip()
        if not text:
            continue

        start = 0
        text_len = len(text)
        while start < text_len:
            end = min(start + chunk_size_chars, text_len)
            if end < text_len:
                # Prefer snapping to sentence or newline boundary
                window = text[start:end]
                for sep in ("\n\n", "\n", ". ", "? ", "! ", "; "):
                    pos = window.rfind(sep)
                    if pos > chunk_size_chars * 0.45:
                        end = start + pos + len(sep)
                        break

            chunk_text = text[start:end].strip()
            if len(chunk_text) >= 20 or (global_idx == 0 and chunk_text):
                chunks.append(
                    {
                        "id": str(uuid.uuid4()),
                        "user_id": user_id,
                        "document_id": document_id,
                        "document_name": document_name,
                        "chunk_index": global_idx,
                        "page_number": sec.page_number,
                        "section": sec.section,
                        "char_start": start,
                        "char_end": end,
                        "text": chunk_text,
                        "word_count": len(chunk_text.split()),
                    }
                )
                global_idx += 1

            if end >= text_len:
                break
            next_start = max(start + 1, end - overlap_chars)
            start = next_start

    return chunks
