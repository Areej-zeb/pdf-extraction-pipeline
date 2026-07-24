# PDF Data Extraction Pipeline — Phase 1 (Local Core)

Rule-based, serverless-ready pipeline that ingests **digitally-native**
(text-selectable, not scanned) PDFs, classifies them into business
categories, extracts key fields, and stores the result as structured JSON —
without training a model and without paying for OCR.

This is **Phase 1**: the core logic running locally, validated against
synthetic sample PDFs, before anything touches AWS.

## Constraints this design satisfies

- **Rule-based AI only** — classification is weighted keyword/regex
  scoring (`src/pdf_pipeline/rules.py`). No model training anywhere.
- **Serverless-ready** — no long-running process; `process_pdf()` is a
  single stateless function Phase 2 will drop straight into a Lambda handler.
- **Text-native only** — uses `pdfplumber` to pull the PDF's existing text
  layer. If a document has (near) no extractable text, it's flagged
  `needs_review` instead of being sent to a paid OCR service.
- **Cost-effective** — zero paid dependencies in Phase 1; Phase 2's AWS
  design (S3/SQS/Lambda/DynamoDB) is free-tier-sized for a mid-tier company.

## How classification works

Categories are named after the **type of data extracted**, not the document
type — this makes searching more useful downstream (e.g. "find everything
with financial data" instead of needing to know that means invoices). Each
category (`Financial Data`, `Performance Data`, `Personal Data`) has a list
of weighted keyword/regex signals in `rules.py`. A document's text is scored
against every category's signals; the highest-scoring category wins **only
if**:

1. its score clears `CONFIDENCE_THRESHOLD` (currently 10), **and**
2. it beats the runner-up by more than `TIE_MARGIN` (currently 15%)

Otherwise the document is routed to `needs_review` rather than guessed at.
This is deliberately auditable — every result includes *which signals fired*
and *why* a decision (or non-decision) was made.

A documented, **disabled-by-default** hook for a future free local LLM
fallback (e.g. Ollama) lives in `src/pdf_pipeline/llm_fallback.py`, in case
the rules engine's `needs_review` rate proves too high on real documents
later. It is not wired into the pipeline and implies no training.

## Field extraction

Per-category regex extractors in `src/pdf_pipeline/fields.py`:

| Category | Fields extracted |
|---|---|
| Financial Data | invoice_number, invoice_date, due_date, total_amount, bill_to, po_number |
| Performance Data | report_period, region, total_sales, prepared_by, yoy_change |
| Personal Data | applicant_name, application_id, application_date, date_of_birth, mailing_address |

## Project layout

```
requirements.txt              pdfplumber + reportlab (sample generation only)
src/pdf_pipeline/
  extract.py                  PDF text extraction + scanned-PDF detection
  rules.py                    editable keyword/regex scoring config
  classify.py                 scoring engine, threshold/tie -> needs_review
  fields.py                   per-category regex field extraction
  llm_fallback.py             documented, disabled future LLM hook
  pipeline.py                 orchestrates extract -> classify -> fields -> JSON
run.py                        CLI entry point
scripts/make_samples.py       generates synthetic test PDFs (no real data yet)
samples/                      generated sample PDFs (input)
output/                       JSON results (output)
```

## Running it

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python scripts\make_samples.py     # generate synthetic samples
.venv\Scripts\python run.py samples\ --output output
```

## Validation results (synthetic samples)

7 synthetic PDFs were generated to exercise every branch of the pipeline:

| File | Result | What it proves |
|---|---|---|
| `invoice_1.pdf` | Financial Data, 100% | Clean high-confidence classification + all 6 fields extracted correctly |
| `invoice_2_sparse.pdf` | Financial Data, 100% | Keyword-sparse invoice still classified correctly |
| `sales_report_1.pdf` | Performance Data, 100% | Clean classification + all 5 fields correct |
| `customer_application_1.pdf` | Personal Data, 100% | Clean classification + all 5 fields correct |
| `ambiguous_mixed.pdf` | **needs_review** (27 vs 26, tied) | Tie-detection safety net — won't guess between two close categories |
| `out_of_scope_recipe.pdf` | **needs_review** (score 0) | Out-of-scope document correctly rejected, not force-classified |
| `scanned_no_text.pdf` | **needs_review** (no text layer) | No-OCR guardrail: image-only/scanned PDFs are flagged, never silently mis-processed |

**5/7 confidently auto-classified, 2/7 correctly deferred to human review** —
exactly the intended behavior: confident automation where the signal is
clear, safe fallback where it isn't.

### Bug found & fixed during validation

The first `total_amount` extraction for `invoice_1.pdf` returned the
**subtotal** ($165.00) instead of the actual **total due** ($178.20),
because the fallback regex's bare `"total"` pattern matched inside
"Sub**total**:". Fixed by (a) trying "total due" / "amount due" first, and
(b) adding a negative lookbehind so "total" never matches inside
"subtotal". Re-validated: now correctly extracts `$178.20`.

**Caveat:** the classified/needs_review results above use synthetic
templated text (no real company documents available yet). Before
production use, rules and regex patterns should be tuned against real
de-identified samples.

### Real-world documents added to `samples/`

6 additional, non-synthetic files were dropped into `samples/`:
`1.pdf`, `34636640_..._n.pdf`, `invoice.pdf`, `invoice-luxury.pdf`,
`invoice-stripes.pdf`, `loan_application_form_..._slide01.pdf`.

All 6 were routed to `needs_review` with reason "no extractable text."
This was verified directly (not just trusted): inspecting each PDF's
internal objects shows **0 text characters and exactly 1 embedded raster
image per page** for every one of them — i.e. these particular invoice
templates and the loan form were exported/flattened as pictures, not as
text-native PDFs. The no-OCR guardrail correctly declined to guess at
their content rather than silently mis-processing them.

Takeaway for testing: these files are a good demonstration of the
guardrail catching real-world scanned/flattened documents, but they are
**not useful for testing classification accuracy** (there's no text to
classify). To validate classification against real (non-synthetic) data,
source PDFs that are genuinely text-native — e.g. system-generated
invoices exported from accounting software (QuickBooks/Xero/etc.), not
design-template downloads, which are frequently flattened to images.

### Second batch of real-world documents (text-native this time)

7 more real files were added to `samples/`: a resume, two genuine invoices,
a membership/registration form, a financial report, a business valuation
report, and a pharmacy end-of-day sales report. Unlike the first batch,
these are genuinely text-native, so they exercised classification and field
extraction for real (not just the no-OCR guardrail).

Result: **13/14 correctly handled**, including both out-of-scope documents
(a resume, a recipe) correctly routed to `needs_review` rather than
force-classified. One real gap was found and fixed:

- `EOD-current.pdf` (a pharmacy end-of-day sales report) scored only 6/10
  on the confidence threshold and was flagged `needs_review`, because
  `rules.py`'s Performance Data signals were tuned toward corporate
  quarterly-report vocabulary ("quarterly sales", "region", "forecast") and
  didn't recognize retail/POS phrasing ("Net Sales", "Profit Summary",
  "Revenue by Payment Method", "Transactions"). Added those as new signals
  — a pure config edit, no code or model changes — and it now classifies
  correctly at 100% confidence (score 6 → 71).
- Field regexes in `fields.py` were similarly widened for real-world
  phrasing found across these documents: currency prefixes beyond `$`
  (e.g. `Rs.`), amounts without cents (`$50,000`), "Full Name"/"Full
  Address" as aliases for applicant fields, a bare `Date:` fallback for
  invoice date, and "Total amount" as an alias for total_amount. All
  additions are aliases layered on top of the existing patterns — none of
  the original synthetic-sample results changed.

This is exactly the tuning loop the design intends: a real document arrives,
a gap is found, a business user (or here, us) edits `rules.py`/`fields.py`
— plain config, no retraining — and accuracy improves.

## Phase 2 — AWS Deployment (SAM)

Architecture: `S3 raw/` → S3 event notification → `SQS` (+ DLQ) → `Lambda`
(container image, wraps the same `process_pdf()` from Phase 1) →
`DynamoDB` (queryable by category) + `S3 organized/{category}/` +
`metadata/*.json`.

```
template.yaml            SAM/CloudFormation template — all AWS resources
Dockerfile                Lambda container image (public.ecr.aws/lambda/python:3.12 + pdfplumber)
requirements-lambda.txt   Lambda-only deps (no reportlab)
src/pdf_pipeline/lambda_handler.py   SQS-triggered entry point, wraps process_pdf()
```

**Resources created:**

| Resource | Purpose |
|---|---|
| `PdfBucket` (S3) | `raw/` = intake, `organized/{category}/` = sorted output, `metadata/` = JSON results |
| `PdfQueue` + `PdfDLQ` (SQS) | Buffers S3 events; failed messages (Lambda errors after 3 retries) land in the DLQ for review |
| `PdfProcessorFunction` (Lambda) | Container image; downloads the PDF, runs `process_pdf()`, writes results |
| `PdfDocumentsTable` (DynamoDB) | PK `doc_id`, GSI `category-index` for "all Financial Data" style queries; pay-per-request billing |

Note the two review queues serve different failure modes: SQS **DLQ** =
technical failure (Lambda crashed/timed out repeatedly); S3
`organized/needs-review/` = business outcome (Lambda succeeded, but the
rules engine couldn't confidently classify the document) — same distinction
as Phase 1's `needs_review` status, just routed to S3 instead of a local
JSON file.

### Deploying

Prerequisites: [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html),
[AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html),
and Docker Desktop **running** (SAM builds the Lambda container image locally).

```
aws configure sso                     # one-time; use the ce-sbx-ai-engineering SSO portal
aws sso login --profile <profile>

sam build                             # builds the Docker image via the Dockerfile
sam deploy --guided                   # first deploy: creates the ECR repo, asks config questions
```

Subsequent deploys after code changes: `sam build && sam deploy`.

See the deployment walkthrough (chat) for the full step-by-step console +
CLI guide, including how to test by uploading a PDF and verifying results
in S3/DynamoDB/CloudWatch.

## Roadmap

- **Phase 3 (search/analytics):** Athena table over the metadata JSON for
  ad-hoc SQL queries (e.g. "all invoices over $10k", "sales by region").
