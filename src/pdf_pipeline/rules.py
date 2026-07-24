"""Rule-based classification config.

This is the ONLY file a business user typically needs to touch to add a
new document category or tune accuracy -- no model training, no code
changes to the pipeline logic.

How scoring works (see classify.py):
  - Each category has a list of (pattern, weight) signals.
  - `keyword` signals do a case-insensitive substring search.
  - `regex` signals do a case-insensitive regex search (use for things
    like "Invoice #12345" or "Q[1-4] 20\\d\\d").
  - For a document, every signal that matches contributes its weight to
    that category's score. The category with the highest total score
    wins, provided it clears CONFIDENCE_THRESHOLD and beats the runner-up
    by TIE_MARGIN -- otherwise the document is routed to "needs_review".

Weights are just relative importance, 1-10 is a reasonable range:
  - 8-10: near-unique phrase for that category ("invoice number", "amount due")
  - 4-7:  common but suggestive phrase
  - 1-3:  weak/generic hint, only useful combined with others
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class SignalType(str, Enum):
    KEYWORD = "keyword"
    REGEX = "regex"


@dataclass(frozen=True)
class Signal:
    pattern: str
    weight: float
    type: SignalType = SignalType.KEYWORD


# --- Category definitions ----------------------------------------------

CATEGORY_RULES: dict[str, list[Signal]] = {
    "Financial Data": [
        Signal("invoice number", 9),
        Signal("invoice #", 9),
        Signal(r"invoice\s*(no\.?|#|number)\s*[:#]?\s*[a-z0-9-]+", 9, SignalType.REGEX),
        Signal("invoice", 5),
        Signal("bill to", 7),
        Signal("ship to", 5),
        Signal("amount due", 8),
        Signal("total due", 7),
        Signal("subtotal", 6),
        Signal("payment terms", 6),
        Signal("due date", 5),
        Signal(r"\bpo\s*(number|#)\b", 4, SignalType.REGEX),
        Signal(r"(qty|quantity)\s+(description|item)", 4, SignalType.REGEX),
        Signal("remit payment", 6),
        Signal(r"\$\s?\d+[,.]?\d*\s*(usd)?\s*(due|total)", 5, SignalType.REGEX),
    ],
    "Performance Data": [
        Signal("sales report", 9),
        Signal("quarterly sales", 8),
        Signal("monthly sales", 8),
        Signal(r"\bq[1-4]\s*20\d{2}\b", 7, SignalType.REGEX),
        Signal("revenue", 6),
        Signal("total sales", 8),
        Signal("units sold", 6),
        Signal("year over year", 5),
        Signal("yoy", 4),
        Signal("region", 4),
        Signal("sales by region", 7),
        Signal("top performing", 4),
        Signal("prepared by", 3),
        Signal("sales team", 5),
        Signal("forecast", 4),
        Signal("end-of-day report", 9),
        Signal("end of day report", 9),
        Signal("sales activity", 6),
        Signal("net sales", 7),
        Signal("gross profit", 6),
        Signal("net profit", 6),
        Signal("profit summary", 7),
        Signal("category breakdown", 5),
        Signal("top products", 5),
        Signal(r"\btransactions\s*:?\s*\d+", 4, SignalType.REGEX),
        Signal("items sold", 5),
        Signal("revenue by", 5),
    ],
    "Personal Data": [
        Signal("application form", 9),
        Signal("customer application", 9),
        Signal("applicant name", 8),
        Signal("applicant", 5),
        Signal("date of birth", 6),
        Signal("please print clearly", 4),
        Signal("signature", 5),
        Signal("i hereby certify", 6),
        Signal("terms and conditions", 3),
        Signal("application id", 7),
        Signal(r"application\s*(no\.?|#|number|id)\s*[:#]?\s*[a-z0-9-]+", 8, SignalType.REGEX),
        Signal("employment status", 5),
        Signal("mailing address", 4),
        Signal("applicant signature", 7),
    ],
}

# A document must score at least this much in its top category to be
# classified at all -- otherwise it's ambiguous/out-of-scope -> needs_review.
CONFIDENCE_THRESHOLD = 10.0

# If the top two categories' scores are within this fraction of each other,
# treat it as a tie (ambiguous) -> needs_review, rather than guessing.
TIE_MARGIN = 0.15
