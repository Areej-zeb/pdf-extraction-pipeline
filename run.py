#!/usr/bin/env python
"""CLI for the Phase 1 local PDF pipeline.

Usage:
    python run.py samples/                 # process every PDF in a folder
    python run.py samples/invoice1.pdf     # process a single PDF
    python run.py samples/ --output out/   # choose output folder (default: output/)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from pdf_pipeline.pipeline import process_pdf, process_and_save  # noqa: E402


def iter_pdfs(path: Path):
    if path.is_dir():
        yield from sorted(path.glob("*.pdf"))
    elif path.suffix.lower() == ".pdf":
        yield path
    else:
        raise ValueError(f"{path} is neither a PDF nor a directory of PDFs")


def main() -> None:
    parser = argparse.ArgumentParser(description="Rule-based PDF categorization pipeline")
    parser.add_argument("input", help="PDF file or directory of PDFs")
    parser.add_argument("--output", default="output", help="Directory to write JSON results")
    args = parser.parse_args()

    input_path = Path(args.input)
    output_dir = Path(args.output)

    pdfs = list(iter_pdfs(input_path))
    if not pdfs:
        print(f"No PDFs found at {input_path}")
        return

    print(f"Processing {len(pdfs)} PDF(s) -> {output_dir}/\n")
    print(f"{'FILE':30} {'STATUS':14} {'CATEGORY':22} {'CONF':6} REASON")
    print("-" * 110)

    summary = {"classified": 0, "needs_review": 0}

    for pdf in pdfs:
        json_path = process_and_save(pdf, output_dir)
        result = json.loads(json_path.read_text(encoding="utf-8"))

        summary[result["status"]] = summary.get(result["status"], 0) + 1
        conf = f"{result['confidence']:.2f}" if result["confidence"] is not None else "-"
        print(
            f"{result['source_file']:30} {result['status']:14} "
            f"{str(result['category']):22} {conf:6} {result['reason']}"
        )

    print("\nSummary:", summary)
    print(f"Full results written to: {output_dir.resolve()}")


if __name__ == "__main__":
    main()
