"""Rule-based document classifier.

Pure keyword/regex scoring against src/pdf_pipeline/rules.py -- no model
training, no ML dependency. This is the "AI" logic requested: fully
deterministic and human-auditable (you can always explain *why* a
document was classified a certain way by pointing at which signals hit).

A documented, disabled-by-default hook (see `llm_fallback.py`) exists for
plugging in a free local LLM (e.g. Ollama) as a *fallback* for documents
the rules can't confidently place -- it is intentionally NOT wired in by
default so the shipped pipeline has zero LLM dependency.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .rules import CATEGORY_RULES, CONFIDENCE_THRESHOLD, TIE_MARGIN, Signal, SignalType

NEEDS_REVIEW = "needs_review"


@dataclass
class ClassificationResult:
    category: str
    confidence: float
    scores: dict[str, float]
    matched_signals: dict[str, list[str]] = field(default_factory=dict)
    reason: str = ""


def _score_category(text_lower: str, signals: list[Signal]) -> tuple[float, list[str]]:
    total = 0.0
    hits: list[str] = []
    for sig in signals:
        if sig.type == SignalType.KEYWORD:
            if sig.pattern in text_lower:
                total += sig.weight
                hits.append(sig.pattern)
        else:  # REGEX
            if re.search(sig.pattern, text_lower, re.IGNORECASE):
                total += sig.weight
                hits.append(sig.pattern)
    return total, hits


def classify_text(text: str) -> ClassificationResult:
    """Score `text` against every category's rule set and pick a winner.

    Returns category=NEEDS_REVIEW when the top score doesn't clear
    CONFIDENCE_THRESHOLD, or when the top two categories are too close
    to call (see TIE_MARGIN in rules.py) -- ambiguous documents are
    routed for human review rather than guessed at.
    """
    text_lower = text.lower()

    scores: dict[str, float] = {}
    matched: dict[str, list[str]] = {}
    for category, signals in CATEGORY_RULES.items():
        score, hits = _score_category(text_lower, signals)
        scores[category] = score
        matched[category] = hits

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    top_category, top_score = ranked[0]
    runner_up_score = ranked[1][1] if len(ranked) > 1 else 0.0

    if top_score < CONFIDENCE_THRESHOLD:
        return ClassificationResult(
            category=NEEDS_REVIEW,
            confidence=0.0,
            scores=scores,
            matched_signals=matched,
            reason=f"top score {top_score:.1f} below threshold {CONFIDENCE_THRESHOLD}",
        )

    if top_score > 0 and (top_score - runner_up_score) / top_score < TIE_MARGIN:
        return ClassificationResult(
            category=NEEDS_REVIEW,
            confidence=0.0,
            scores=scores,
            matched_signals=matched,
            reason=(
                f"ambiguous: top={top_category} ({top_score:.1f}) vs "
                f"runner-up ({runner_up_score:.1f}) too close"
            ),
        )

    # Normalize confidence as top score's share of total signal weight hit
    # across all categories (simple, explainable 0-1 measure).
    total_all = sum(scores.values()) or 1.0
    confidence = round(top_score / total_all, 3)

    return ClassificationResult(
        category=top_category,
        confidence=confidence,
        scores=scores,
        matched_signals=matched,
        reason=f"top category by rule score ({top_score:.1f})",
    )
