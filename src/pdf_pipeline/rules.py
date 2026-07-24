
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

CONFIDENCE_THRESHOLD = 10.0

TIE_MARGIN = 0.15
