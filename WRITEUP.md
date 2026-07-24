# Automated PDF Categorization & Metadata Extraction Pipeline

Built a pipeline that:

- ingests these PDFs automatically
- works out what kind of data each one contains (Financial Data /
  Performance Data / Personal Data) — categorized by data type, not
  document type, so searching maps directly to what you're looking for
- pulls out the key fields for each type
- stores everything in a structured, searchable way
- runs **serverless**, on **free-tier/open-source** tooling, with **no paid
  per-page OCR**, and using rule-based AI

---

## 1. Architecture

```
                 ┌─────────────┐
   Upload PDF →  │  S3: raw/   │
                 └──────┬──────┘
                        │ S3 event notification (prefix raw/, suffix .pdf)
                        ▼
                 ┌─────────────┐      after 3 failed retries
                 │  SQS queue  │──────────────────────► ┌──────────┐
                 └──────┬──────┘                        │   DLQ    │  (technical failures)
                        │
                        ▼
                 ┌──────────────────────────────┐
                 │  Lambda (container image)     │
                 │  1. pdfplumber → extract text │
                 │  2. rules → classify category │
                 │  3. regex → extract fields    │
                 └───────┬───────────────┬───────┘
                         │               │
                         ▼               ▼
              ┌────────────────┐  ┌──────────────────────────────────┐
              │  DynamoDB       │  │  S3: organized/{category}/        │
              │ (query by       │  │       organized/needs-review/     │
              │  category/field)│  │       metadata/*.json             │
              └────────────────┘  └──────────────────────────────────┘
```

**Why S3 → SQS → Lambda, and not S3 → Lambda directly:** the queue buffers
bursts and, critically, gives automatic retries with a **Dead Letter Queue**
for messages that keep failing (a real Lambda error/timeout) separate from
the pipeline's own `needs_review` business outcome (a document that
processed fine but couldn't be confidently classified). Those are two
different kinds of "this needs a human," handled two different ways:

| | Trigger | Where it ends up |
|---|---|---|
| **SQS DLQ** | Lambda crashed/timed out 3 times in a row (technical failure) | Dead-letter queue, for engineering to investigate |
| **`needs_review`** | Rules engine couldn't confidently classify (business outcome) | `S3 organized/needs-review/` + a DynamoDB row explaining why |

**Why Lambda as a container image, not a zip:** `pdfplumber`'s dependencies
include compiled extensions; a container image (up to 10 GB) is the clean,
predictable way to ship them, built from AWS's own
`public.ecr.aws/lambda/python:3.12` base image via Docker.

**IaC tool: AWS SAM** native to this exact stack (S3/SQS/Lambda/DynamoDB)

---

## 2. The rule-based core (local first)

Code: `src/pdf_pipeline/{extract,rules,classify,fields,pipeline}.py`, CLI in
`run.py`.

### How classification works

Categories are named after the type of data extracted, not the document
type — e.g. an invoice and a purchase order both land in `Financial Data`,
because that's the useful thing to search by later. Each category
(`Financial Data`, `Performance Data`, `Personal Data`) has a list of
weighted keyword/regex signals in `rules.py` — e.g. `"invoice number"` is
worth 9 points for Financial Data, `"bill to"` is worth 7, a bare
`"invoice"` is worth 5. Every signal that matches the document's text
contributes its weight to that category's running score. The
highest-scoring category wins **only if**:

1. its score clears a minimum confidence threshold (10 points), **and**
2. it beats the runner-up by a clear margin (15%)

Otherwise the document is routed to `needs_review` rather than guessed at.
This is auditable, every result records *which signals fired*
and *why* a decision (or non-decision) was made.

![Local Phase 1 output — scanned PDF correctly flagged, no OCR](screenshots/Screenshot%202026-07-23%20004448.png)
*Local CLI output (`output/*.json`) for one of the real-world PDFs that
turned out to be a flattened image, not real text: `status: needs_review`,
`text_char_count: 0`, reason `"no extractable text -- likely a scanned/image
PDF; OCR out of scope"`. This is the no-OCR guardrail actually firing,
proven before any of this ever touched AWS.*

### How field extraction works

Per-category regex extractors in `fields.py` pull out the specific fields
each document type needs:

| Category | Fields extracted |
|---|---|
| Financial Data | invoice_number, invoice_date, due_date, total_amount, bill_to, po_number |
| Performance Data | report_period, region, total_sales, prepared_by, yoy_change |
| Personal Data | applicant_name, application_id, application_date, date_of_birth, mailing_address |

---

## 3. AWS deployment

### `template.yaml` (AWS SAM)

- **`PdfBucket`** (S3): holds `raw/` (intake), `organized/{category}/`
  (sorted output), `organized/needs-review/`, and `metadata/*.json`.
  Encrypted (AES256), all public access blocked.
- **`PdfQueue`** + **`PdfDLQ`** (SQS): the main processing queue and its
  dead-letter queue (3 retries before a message is considered failed).
  Visibility timeout (600s) is set well above the Lambda's timeout (90s),
  per AWS's recommended 6x margin.
- **`PdfQueuePolicy`**: grants the S3 service principal permission to send
  messages to the queue, scoped to only this bucket.
- **`PdfDocumentsTable`** (DynamoDB): partition key `doc_id`, a
  `category-index` GSI for "all Financial Data"-style queries, pay-per-request
  billing
- **`PdfProcessorFunction`** (Lambda): the container image, triggered by
  the SQS queue (batch size 1; one PDF per invocation, for simplicity).

### `src/pdf_pipeline/lambda_handler.py`

1. Parse the S3 event out of the SQS message body, download the PDF to
   `/tmp`.
2. Call `process_pdf()`, **the exact same function** the local CLI uses.
   No logic duplication between local and cloud.
3. Copy the PDF to `organized/{category}/` (or `organized/needs-review/`),
   write the result as `metadata/{name}.json`, write a row to DynamoDB,
   then delete the original from `raw/`, in that order, so a mid-failure
   retry never loses the file.

---

## 4. Deployment walkthrough

*Note: most screenshots below were captured under the original category
names (`Invoice`, `Sales Report`, `Customer Application`), before they were
renamed to `Financial Data` / `Performance Data` / `Personal Data`. The
underlying rules and behavior are unchanged — only the labels are
different. The rename was redeployed via `sam build && sam deploy` and is
confirmed live (see below).*

![S3 — renamed category live after redeploy](screenshots/Screenshot%202026-07-24%20203634.png)
*A file uploaded after the redeploy, `Blue Modern Financial Report
A4.pdf`, landed in `organized/Performance Data/` — proof the renamed
categories are live in the deployed Lambda, not just in the code. Note
this only applies to documents processed after the redeploy: earlier
items already in DynamoDB/S3 keep their old category label (e.g. `Invoice`)
since nothing retroactively relabels them.*

![S3 — old test file reprocessed under the new category](screenshots/Screenshot%202026-07-24%20204141.png)
*The original `Beige Gray Simple Minimalist Consultation Invoice.pdf` (used
throughout §6.4 under the old `Invoice` label) re-uploaded after the
redeploy: its key is now `organized/Financial Data/Beige Gray Simple
Minimalist Consultation Invoice.pdf`. This is the direct before/after for
the same file — confirming reprocessing, not just new uploads, correctly
picks up the renamed category.*

![DynamoDB — all items with renamed categories side by side](screenshots/Screenshot%202026-07-24%20204741.png)
*The table's item list after both the new upload and the reprocess: three
rows, `Financial Data` / `Performance Data` / `NEEDS_REVIEW` all visible
together — the DynamoDB side of the same confirmation as the S3
screenshots above.*

![DynamoDB — reprocessed item's full attribute detail](screenshots/Screenshot%202026-07-24%20205026.png)
*Opening the reprocessed Beige Gray invoice item directly: every extracted
field (`invoice_number`, `invoice_date`, `total_amount`, `bill_to`) intact,
and `organized_key` updated to `organized/Financial Data/...` — the
database record and the S3 file are in sync after reprocessing.*

### Install tooling and authenticate

AWS CLI and SAM CLI were installed , and authenticated against
the sandbox account through AWS IAM Identity Center SSO (the same portal
shown at the very start of this project, account `ce-sbx-ai-engineering`,
`AdministratorAccess`).

![Install verification and SSO configuration](screenshots/Screenshot%202026-07-22%20224144.png)


### Build and deploy

`sam build` built the Lambda container image locally via Docker (from
`Dockerfile`, using the `public.ecr.aws/lambda/python:3.12` base image +
`pdfplumber`). `sam deploy --guided` then pushed that image to a new ECR
repository and deployed the full CloudFormation stack.

![sam deploy — deployment configuration](screenshots/Screenshot%202026-07-22%20234159.png)
*The guided deploy's summary before creating anything: stack name
`pdf-extraction-pipeline`, region `us-east-1`, the image repository it
pushed to, and the S3 bucket SAM uses internally to stage the deployment
template.*

![CloudFormation changeset — initial creation](screenshots/Screenshot%202026-07-22%20234226.png)
*The changeset SAM/CloudFormation computed before touching anything: all 8
resources (bucket, queue, DLQ, table, function, role, event source mapping,
queue policy) being **Add**ed for the first time. This preview is what you
confirm (`y`) before any real infrastructure is created.*

### Verify the stack in the console

![CloudFormation stack — CREATE_COMPLETE](screenshots/Screenshot%202026-07-22%20235250.png)
*The stack in the CloudFormation console, fully created.*

![CloudFormation Resources tab — every resource](screenshots/Screenshot%202026-07-22%20235355.png)
*All 6 logical resources with their real AWS physical IDs, the bucket, DLQ, DynamoDB table,
Lambda function, its IAM role, and the SQS event source mapping, all
`CREATE_COMPLETE`.*

![CloudFormation Outputs — final resource names](screenshots/Screenshot%202026-07-23%20000402.png)
*Terminal view of the stack's Outputs after the later bucket rename: the
bucket name, queue URLs, table name, and Lambda function name — the
handles used to interact with the deployed pipeline.*

![SQS console — both queues](screenshots/Screenshot%202026-07-23%20004152.png)
*The two SQS queues from `template.yaml`: `pdf-extraction-pipeline-queue`
(main processing queue) and `pdf-extraction-pipeline-dlq` (dead-letter
queue). Both show 0 messages available/in flight here because processing
happens in seconds*

![Lambda function overview — SQS trigger diagram](screenshots/Screenshot%202026-07-23%20004253.png)
*The Lambda console's own function diagram, showing `PdfProcessorFunction`
wired directly to the SQS queue as its trigger, visual confirmation of the
event source mapping, independent of the CloudFormation resource list.*

![Lambda Triggers tab — configuration detail](screenshots/Screenshot%202026-07-23%20004320.png)
*The Triggers tab's detail view: trigger enabled, batch size 1 (one PDF per
invocation), pointed at the exact queue ARN, matching what `template.yaml`
declared under the function's `Events.SqsTrigger`.*

![S3 bucket — freshly created, empty](screenshots/Screenshot%202026-07-23%20000451.png)

### End-to-end test: upload → classify → organize → record

![S3 upload succeeded](screenshots/Screenshot%202026-07-23%20000609.png)
*Uploading `Beige Gray Simple Minimalist Consultation Invoice.pdf` to
`raw/` via the console, this S3 write is what triggers the entire pipeline
(S3 event → SQS → Lambda).*

![organized/ prefix — Invoice folder created](screenshots/Screenshot%202026-07-23%20000654.png)
*Seconds later: the Lambda has run, classified the document as an Invoice,
and created `organized/Invoice/` automatically.*

![Moved file — full object details](screenshots/Screenshot%202026-07-23%20000726.png)
*`organized/Invoice/Beige Gray Simple Minimalist
Consultation Invoice.pdf`. It no longer exists under `raw/`*

![metadata/ prefix — JSON result written](screenshots/Screenshot%202026-07-23%20000800.png)
*The corresponding `metadata/*.json` file, the same structured-JSON output
format as the local CLI, just written to S3 instead of a local
folder.*

![DynamoDB table settings](screenshots/Screenshot%202026-07-23%20001125.png)
*The `pdf-extraction-pipeline-documents` table: partition key `doc_id`,
on-demand capacity mode.*

![DynamoDB — item found](screenshots/Screenshot%202026-07-23%20001152.png)
*Scanning the table right after the test upload: exactly one item, category
`Invoice`, confidence `0.839`*

![DynamoDB — full item detail](screenshots/Screenshot%202026-07-23%20001253.png)
*Every attribute the Lambda wrote for this document: `doc_id`, `category`,
`confidence`, the extracted `fields` map, `metadata_key`, `organized_key`,
`page_count`, `processed_at`, and the human-readable `reason` for the
classification decision — the structured, queryable record the whole
project exists to produce.*

![Local Phase 1 output for the same file — parity check](screenshots/Screenshot%202026-07-23%20004418.png)
*The local CLI's own `output/*.json` for this exact invoice: `category:
Invoice`, `confidence: 0.839`, same `invoice_number` (2000-15),
`total_amount` ($2,100.00), and `bill_to` (Olivia Wilson) as the DynamoDB
item above. Confirms the Lambda handler and the local CLI produce
identical results, since both call the same `process_pdf()` function.*

### Observability

![CloudWatch Logs — Lambda execution](screenshots/Screenshot%202026-07-23%20002315.png)
*The actual Lambda execution log for that invocation: `START` → `END` →
`REPORT`, completed in 724ms, well inside the 90s timeout and 512MB memory
budget; proof the function ran cleanly with no errors.*

### Testing the reject path

![organized/needs-review/ — out-of-scope document correctly rejected](screenshots/Screenshot%202026-07-23%20002555.png)
*Uploading `out_of_scope_recipe.pdf` (a document that isn't an Invoice,
Sales Report, or Customer Application) exercises the other branch: the
pipeline runs successfully, can't confidently classify it, and routes it to
`organized/needs-review/` instead of guessing.*

---
