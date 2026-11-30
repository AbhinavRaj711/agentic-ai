from __future__ import annotations

import hashlib
import io
import re
from datetime import datetime, timezone
from typing import List, Optional, Tuple
from docx import Document as DocxDocument

try:
    import pymupdf  # PyMuPDF
except ImportError:
    pymupdf = None  # type: ignore

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None  # type: ignore

MONTH_MAP = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}


def compute_content_hash(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text.strip())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def extract_text_from_file(filename: str, raw_bytes: bytes) -> Tuple[str, int, List[Tuple[int, str]]]:
    """
    Extract text and page-level chunks from PDF, DOCX, or TXT.
    Returns (full_text, page_count, [(page_number, page_text), ...]).
    """
    lower = filename.lower()
    if lower.endswith(".pdf"):
        pages: List[Tuple[int, str]] = []
        if pymupdf is not None:
            doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
            for i, page in enumerate(doc, start=1):
                pages.append((i, page.get_text("text").strip()))
        elif PdfReader is not None:
            reader = PdfReader(io.BytesIO(raw_bytes))
            for i, page in enumerate(reader.pages, start=1):
                pages.append((i, (page.extract_text() or "").strip()))
        else:
            raise RuntimeError("No PDF extraction library (pymupdf or pypdf) is installed.")
        full_text = "\n\n".join(p[1] for p in pages if p[1])
        return full_text, max(1, len(pages)), pages

    if lower.endswith(".docx"):
        docx_doc = DocxDocument(io.BytesIO(raw_bytes))
        paragraphs = [p.text.strip() for p in docx_doc.paragraphs if p.text.strip()]
        full_text = "\n".join(paragraphs)
        return full_text, 1, [(1, full_text)]

    # Default: TXT / plain text
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    return text, 1, [(1, text)]


def parse_date_string(date_str: str, default_year: Optional[int] = None) -> Optional[datetime]:
    """Parse common date formats into UTC datetime."""
    if not date_str:
        return None
    s = date_str.strip()
    year_fallback = default_year or datetime.now(timezone.utc).year

    # ISO YYYY-MM-DD
    iso_match = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", s)
    if iso_match:
        y, m, d = map(int, iso_match.groups())
        try:
            return datetime(y, m, d, tzinfo=timezone.utc)
        except ValueError:
            return None

    # Month DD, YYYY or Month DD
    m_match = re.match(
        r"^([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?$",
        s,
        re.IGNORECASE,
    )
    if m_match:
        month_name, day_s, year_s = m_match.groups()
        m = MONTH_MAP.get(month_name.lower())
        if m:
            y = int(year_s) if year_s else year_fallback
            try:
                return datetime(y, m, int(day_s), tzinfo=timezone.utc)
            except ValueError:
                return None

    # DD Month YYYY or DD Month
    d_match = re.match(
        r"^(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)(?:,?\s+(\d{4}))?$",
        s,
        re.IGNORECASE,
    )
    if d_match:
        day_s, month_name, year_s = d_match.groups()
        m = MONTH_MAP.get(month_name.lower())
        if m:
            y = int(year_s) if year_s else year_fallback
            try:
                return datetime(y, m, int(day_s), tzinfo=timezone.utc)
            except ValueError:
                return None

    return None


def detect_publication_date(text: str) -> Optional[datetime]:
    """
    Attempt to extract an explicit publication/notice date from document text.
    Never falls back to upload time; returns None if not established.
    """
    patterns = [
        r"(?:published\s+on|date\s+of\s+issue|issued\s+on|notice\s+date|dated|updated\s+on|revised\s+on)\s*[:\-]?\s*([A-Za-z]+\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?|\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]+(?:,?\s+\d{4})?)",
    ]
    for pat in patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            parsed = parse_date_string(match.group(1))
            if parsed:
                return parsed
    return None
