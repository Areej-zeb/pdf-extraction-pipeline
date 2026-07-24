"""Regex-based key-field extraction, per category.

Same philosophy as rules.py: plain regex, no training, human-editable.
Each extractor returns whatever fields it can find; missing fields are
simply omitted (None) rather than guessed.
"""

from __future__ import annotations

import re

_MONEY = r"(?:\$|Rs\.?|USD|PKR|₹)?\s?[\d,]+(?:\.\d{1,2})?"
_DATE = r"(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|[A-Za-z]+\s+\d{1,2},?\s+\d{4})"


def _find(pattern: str, text: str, group: int = 1, flags=re.IGNORECASE) -> str | None:
    m = re.search(pattern, text, flags)
    if not m:
        return None
    return m.group(group).strip()


def _find_first_of(patterns: list[str], text: str, group: int = 1) -> str | None:
    """Try each pattern in priority order, returning the first that matches.

    Used for fields with a preferred label (e.g. "Total Due") that should
    win over a more generic fallback label (e.g. bare "Total") even if the
    generic one happens to appear earlier in the document.
    """
    for pattern in patterns:
        result = _find(pattern, text, group)
        if result is not None:
            return result
    return None


def extract_invoice_fields(text: str) -> dict:
    return {
        "invoice_number": _find(r"invoice\s*(?:no\.?|#|number)\s*[:#]?\s*([A-Za-z0-9-]+)", text),
        "invoice_date": _find_first_of(
            [
                rf"invoice\s*date\s*[:#]?\s*({_DATE})",
                # Bare "Date:" fallback for templates that don't label it
                # "invoice date" explicitly. Excludes "Due date" so it can
                # never steal that field's value.
                rf"(?<!due )\bdate\s*[:#]?\s*({_DATE})",
            ],
            text,
        ),
        "due_date": _find(rf"due\s*date\s*[:#]?\s*({_DATE})", text),
        # Priority order matters: prefer an explicit "total due"/"amount due"
        # label; only fall back to a bare "total" if neither is present, and
        # even then exclude "subtotal" via a negative lookbehind so a
        # subtotal line is never mistaken for the final amount owed.
        "total_amount": _find_first_of(
            [
                rf"total\s*due\s*[:#]?\s*({_MONEY})",
                rf"amount\s*due\s*[:#]?\s*({_MONEY})",
                rf"total\s*amount\s*[:#]?\s*({_MONEY})",
                rf"(?<!sub)(?<!sub-)\btotal\b\s*[:#]?\s*({_MONEY})",
            ],
            text,
        ),
        "bill_to": _find(r"bill\s*to\s*[:\n]\s*([^\n]+)", text),
        "po_number": _find(r"po\s*(?:no\.?|#|number)\s*[:#]?\s*([A-Za-z0-9-]+)", text),
    }


def extract_sales_report_fields(text: str) -> dict:
    return {
        "report_period": _find(r"\b(q[1-4]\s*20\d{2})\b", text),
        "region": _find(r"region\s*[:#]?\s*([^\n,]+)", text),
        "total_sales": _find_first_of(
            [
                rf"total\s*sales\s*[:#]?\s*({_MONEY})",
                rf"net\s*sales[^:\n]*:\s*({_MONEY})",
                rf"revenue\s*[:#]?\s*({_MONEY})",
            ],
            text,
        ),
        "prepared_by": _find(r"prepared\s*by\s*[:#]?\s*([^\n]+)", text),
        "yoy_change": _find(r"(?:yoy|year over year)\s*[:#]?\s*([+-]?\d+(?:\.\d+)?%)", text),
    }


def extract_customer_application_fields(text: str) -> dict:
    return {
        "applicant_name": _find_first_of(
            [
                r"applicant\s*name\s*[:#]?\s*([^\n]+)",
                r"full\s*name\s*[:#]?\s*([^\n]+)",
            ],
            text,
        ),
        "application_id": _find(
            r"application\s*(?:no\.?|#|number|id)\s*[:#]?\s*([A-Za-z0-9-]+)", text
        ),
        "application_date": _find(rf"(?:application\s*)?date\s*[:#]?\s*({_DATE})", text),
        "date_of_birth": _find(rf"date\s*of\s*birth\s*[:#]?\s*({_DATE})", text),
        "mailing_address": _find_first_of(
            [
                r"mailing\s*address\s*[:#]?\s*([^\n]+)",
                r"full\s*address\s*[:#]?\s*([^\n]+)",
            ],
            text,
        ),
    }


FIELD_EXTRACTORS = {
    "Financial Data": extract_invoice_fields,
    "Performance Data": extract_sales_report_fields,
    "Personal Data": extract_customer_application_fields,
}


def extract_fields(category: str, text: str) -> dict:
    extractor = FIELD_EXTRACTORS.get(category)
    if extractor is None:
        return {}
    return extractor(text)
