#!/usr/bin/env python
"""Generate synthetic sample PDFs to exercise every branch of the pipeline.

No real company documents exist yet, so these are templated stand-ins:
  - invoice_1.pdf                 -> clear Invoice
  - invoice_2_sparse.pdf          -> keyword-sparse Invoice (harder case)
  - sales_report_1.pdf            -> clear Sales Report
  - customer_application_1.pdf    -> clear Customer Application
  - ambiguous_mixed.pdf           -> equal invoice+sales-report signals -> needs_review (tie)
  - out_of_scope_recipe.pdf       -> unrelated content -> needs_review (low confidence)
  - scanned_no_text.pdf           -> no text layer at all -> needs_review (no-OCR guardrail)

Run: python scripts/make_samples.py
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

SAMPLES_DIR = Path(__file__).parent.parent / "samples"


def write_text_pdf(filename: str, lines: list[str]) -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    path = SAMPLES_DIR / filename
    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    y = height - 72
    c.setFont("Helvetica", 11)
    for line in lines:
        if y < 72:
            c.showPage()
            c.setFont("Helvetica", 11)
            y = height - 72
        c.drawString(72, y, line)
        y -= 18
    c.save()
    print(f"  wrote {path}")


def write_no_text_pdf(filename: str) -> None:
    """A PDF with only vector shapes, no text at all -- simulates a scanned/image PDF."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    path = SAMPLES_DIR / filename
    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    c.setFillGray(0.85)
    c.rect(50, 50, width - 100, height - 100, fill=1, stroke=0)
    c.setFillGray(0.5)
    c.rect(100, 100, 200, 50, fill=1, stroke=0)
    c.save()
    print(f"  wrote {path}")


def main() -> None:
    print("Generating synthetic sample PDFs...")

    write_text_pdf(
        "invoice_1.pdf",
        [
            "ACME SUPPLY CO.",
            "Invoice Number: INV-20458",
            "Invoice Date: 06/01/2026",
            "Due Date: 06/30/2026",
            "",
            "Bill To: Contoso Manufacturing, 44 Industrial Way, Springfield",
            "PO Number: PO-88213",
            "",
            "Qty   Description                  Unit Price   Amount",
            "10    Steel Brackets (Type A)        $12.50      $125.00",
            "5     Hex Bolts (box of 100)         $8.00       $40.00",
            "",
            "Subtotal: $165.00",
            "Tax: $13.20",
            "Total Due: $178.20",
            "",
            "Payment Terms: Net 30",
            "Remit Payment to: ACME Supply Co, PO Box 1200, Springfield",
        ],
    )

    write_text_pdf(
        "invoice_2_sparse.pdf",
        [
            "Contoso Manufacturing",
            "Document #: 88213-B",
            "Date: 06/15/2026",
            "",
            "To: Acme Supply Co.",
            "",
            "Item                        Amount",
            "Consulting services        $2,400.00",
            "Materials                  $560.00",
            "",
            "Total: $2,960.00",
            "Amount Due: $2,960.00",
            "Please remit within 30 days.",
        ],
    )

    write_text_pdf(
        "sales_report_1.pdf",
        [
            "QUARTERLY SALES REPORT",
            "Period: Q2 2026",
            "Region: North America",
            "",
            "Total Sales: $4,250,000.00",
            "Units Sold: 18,400",
            "YoY: +12.5%",
            "",
            "Top Performing Product: Widget Pro X",
            "Sales by Region:",
            "  Northeast: $1,200,000",
            "  Midwest: $980,000",
            "  West: $2,070,000",
            "",
            "Forecast for Q3 2026: continued growth expected.",
            "Prepared by: Jane Doe, Sales Operations",
        ],
    )

    write_text_pdf(
        "customer_application_1.pdf",
        [
            "CUSTOMER APPLICATION FORM",
            "Application ID: APP-90213",
            "Date: 06/10/2026",
            "",
            "Applicant Name: John Smith",
            "Date of Birth: 01/15/1990",
            "Mailing Address: 12 Oak Street, Riverdale",
            "Employment Status: Full-time",
            "",
            "Please print clearly.",
            "I hereby certify that the information provided is accurate.",
            "",
            "Applicant Signature: ____________________",
            "Terms and Conditions apply.",
        ],
    )

    write_text_pdf(
        "ambiguous_mixed.pdf",
        [
            "Internal Memo",
            "Amount due will be finalized once total sales and revenue for the",
            "region are confirmed. Bill to department TBD, due date TBD.",
            "Subtotal pending until the sales team completes the forecast.",
        ],
    )

    write_text_pdf(
        "out_of_scope_recipe.pdf",
        [
            "Grandma's Chocolate Chip Cookies",
            "",
            "Ingredients:",
            "2 cups flour, 1 cup butter, 1 cup sugar, 2 eggs, chocolate chips",
            "",
            "Instructions:",
            "Preheat oven to 350F. Mix ingredients. Bake for 12 minutes.",
            "Let cool before serving. Enjoy with a glass of milk!",
        ],
    )

    write_no_text_pdf("scanned_no_text.pdf")

    print("\nDone. Sample PDFs are in:", SAMPLES_DIR.resolve())


if __name__ == "__main__":
    main()
