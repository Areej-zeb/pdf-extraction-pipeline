"""Orchestrates extract -> classify -> extract-fields -> structured result.

This is the single entry point Phase 2 (AWS Lambda) will wrap -- the
Lambda handler will just call `process_pdf()` and write the result to
DynamoDB / S3 instead of a local JSON file.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from .classify import NEEDS_REVIEW, classify_text
from .extract import extract_text
from .fields import extract_fields


@dataclass
class PipelineResult:
    source_file: str
    processed_at: str
    status: str  # "classified" | "needs_review"
    category: str | None
    confidence: float | None
    fields: dict
    reason: str
    page_count: int
    text_char_count: int

    def to_dict(self) -> dict:
        return asdict(self)


def process_pdf(pdf_path: str | Path) -> PipelineResult:
    pdf_path = Path(pdf_path)
    extraction = extract_text(pdf_path)
    now = datetime.now(timezone.utc).isoformat()

    if not extraction.is_text_native:
        return PipelineResult(
            source_file=pdf_path.name,
            processed_at=now,
            status=NEEDS_REVIEW,
            category=None,
            confidence=None,
            fields={},
            reason="no extractable text -- likely a scanned/image PDF; OCR out of scope",
            page_count=extraction.page_count,
            text_char_count=len(extraction.text.strip()),
        )

    classification = classify_text(extraction.text)

    if classification.category == NEEDS_REVIEW:
        return PipelineResult(
            source_file=pdf_path.name,
            processed_at=now,
            status=NEEDS_REVIEW,
            category=None,
            confidence=classification.confidence,
            fields={},
            reason=classification.reason,
            page_count=extraction.page_count,
            text_char_count=len(extraction.text.strip()),
        )

    fields = extract_fields(classification.category, extraction.text)

    return PipelineResult(
        source_file=pdf_path.name,
        processed_at=now,
        status="classified",
        category=classification.category,
        confidence=classification.confidence,
        fields=fields,
        reason=classification.reason,
        page_count=extraction.page_count,
        text_char_count=len(extraction.text.strip()),
    )


def process_and_save(pdf_path: str | Path, output_dir: str | Path) -> Path:
    """Process a PDF and write its result as JSON to output_dir. Returns the JSON path."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    result = process_pdf(pdf_path)
    out_path = output_dir / f"{Path(pdf_path).stem}.json"
    out_path.write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")
    return out_path
