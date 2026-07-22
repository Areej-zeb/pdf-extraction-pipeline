"""Text extraction for digitally-native PDFs.

Uses pdfplumber (open-source, local, no per-page cost) to pull selectable
text out of a PDF. If a document yields (near-)no text, it is almost
certainly a scanned image PDF -- since this pipeline is explicitly
text-native-only and must not fall back to paid OCR, such documents are
flagged so the caller can route them to a "needs-review" path instead of
guessing at their content.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pdfplumber

# Below this many non-whitespace characters, we treat the PDF as having no
# usable text layer (i.e. it's scanned / image-only) rather than trying to
# classify near-empty content.
MIN_TEXT_CHARS = 20


@dataclass
class ExtractionResult:
    text: str
    page_count: int
    is_text_native: bool
    per_page_char_counts: list[int]


def extract_text(pdf_path: str | Path) -> ExtractionResult:
    """Extract all text from a PDF, page by page.

    Returns an ExtractionResult with `is_text_native=False` when the total
    extracted text is below MIN_TEXT_CHARS -- the signal used elsewhere in
    the pipeline to route the document to needs-review instead of OCR.
    """
    pdf_path = Path(pdf_path)
    pages_text: list[str] = []
    per_page_char_counts: list[int] = []

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            pages_text.append(page_text)
            per_page_char_counts.append(len(page_text.strip()))

    full_text = "\n".join(pages_text)
    is_text_native = len(full_text.strip()) >= MIN_TEXT_CHARS

    return ExtractionResult(
        text=full_text,
        page_count=len(pages_text),
        is_text_native=is_text_native,
        per_page_char_counts=per_page_char_counts,
    )
